"""Runs an approved plan one step at a time, with approvals, verification and a report."""
import threading
import time

from integrations.computer.actions import ActionError
from integrations.computer.assistant import ActionResult
from integrations.computer.documents import DocumentError
from planner.llm_planner import make_plan
from planner.plan import PlanError, substitute
from planner.tools import ToolResult

LEVEL_NAMES = {1: "Level 1 (safe)", 2: "Level 2 (needs approval)"}
STEP_APPROVAL_SECONDS = 120
MARK = {"done": "✓", "failed": "✗", "skipped": "–", "pending": "·", "running": "…", "waiting": "?"}


class PlanEngine:
    def __init__(self, registry, ctx, computer, llm, notify, audit):
        self.registry, self.computer_ctx, self.computer, self.llm = registry, ctx, computer, llm
        self.notify, self.audit = notify, audit          # notify(text, speech=None)
        self.plan = None
        self.draft_pending_id = None
        self._thread = None
        self._cancel = threading.Event()
        self._outputs = {}

    # ---------- creating ----------
    def is_running(self):
        return self._thread is not None and self._thread.is_alive()

    def create(self, goal):
        if self.is_running():
            raise PlanError("a plan is already running; say “stop the plan” first")
        plan = make_plan(goal, self.registry, self.llm)
        self.plan = plan
        self.audit("plan_created", f"{len(plan.steps)} steps: " + ", ".join(s.tool for s in plan.steps))
        return plan

    def describe(self, plan):
        lines = [f"Plan: {plan.goal}"]
        for s in plan.steps:
            lines.append(f" {s.n}. [L{s.level}] {s.tool} - {s.why or 'no reason given'}")
        if any(s.level == 2 for s in plan.steps):
            lines.append("Level 2 steps will ask for your approval again when they are reached.")
        if plan.notices:
            lines.append("Not included: " + "; ".join(plan.notices))
        return "\n".join(lines)

    # ---------- running ----------
    def start(self, plan):
        if self.is_running():
            return ActionResult("A plan is already running.")
        if plan is not self.plan or plan.status != "draft":
            return ActionResult("That plan is no longer current, so I did not run it.")
        plan.status = "approved"
        self._cancel.clear()
        self._outputs = {}
        self.audit("plan_approved", f"plan {plan.id}")
        self._thread = threading.Thread(target=self._run, args=(plan,), daemon=True)
        self._thread.start()
        return ActionResult("Plan approved. I will work through it and report as I go.",
                            "Plan approved. Working on it.")

    def cancel(self):
        """Stop a running plan, or discard a plan that is waiting for approval."""
        plan = self.plan
        if plan is None or plan.status in ("done", "failed", "cancelled"):
            return False
        self._cancel.set()
        if plan.status == "draft":
            plan.status = "cancelled"
            if self.draft_pending_id is not None:
                self.computer.resolve(False, self.draft_pending_id)
        self.audit("plan_cancelled", f"plan {plan.id}")
        return True

    def wait_idle(self, timeout=10):
        t = self._thread
        if t is not None:
            t.join(timeout)
        return not self.is_running()

    def _ask_approval(self, plan, step):
        decision, event = {"ok": False}, threading.Event()

        def approved():
            decision["ok"] = True
            event.set()
            return ActionResult("Approved. Continuing the plan.", "Approved.")

        prompt = self.computer._confirm(
            f"Plan step {step.n} (Level 2): {step.tool}\n{step.why}\nArguments: "
            + ", ".join(f"{k}={str(v)[:60]}" for k, v in step.args.items() if k != "content"),
            approved, f"run step {step.n}, {step.tool}",
            on_deny=event.set, seconds=STEP_APPROVAL_SECONDS)
        info = self.computer.pending_info()
        pid = info["id"] if info else None
        self.notify(prompt.reply, prompt.speech)
        step.status, plan.status = "waiting", "running"
        while not event.is_set():
            if self._cancel.is_set():
                break
            if self.computer.pending_info() is None:          # expired or replaced
                event.wait(1.0)
                if not event.is_set():
                    self.notify("The approval request expired, so I stopped the plan.")
                    break
            event.wait(0.3)
        if not decision["ok"] and pid is not None:
            self.computer.resolve(False, pid)                 # clear it if still showing
        return decision["ok"]

    def _execute(self, step, tool):
        args = substitute(step.args, self._outputs)
        res = None
        for _attempt in range(2):                             # one retry for manageable problems
            try:
                res = tool.handler(args, self.computer_ctx)
            except (ActionError, DocumentError) as e:
                return ToolResult("failed", str(e))
            except Exception as e:
                return ToolResult("failed", f"{type(e).__name__}: {str(e)[:150]}")
            if res.status != "retry":
                return res
            time.sleep(0.3)
        return ToolResult("failed", res.message)

    def _run(self, plan):
        plan.status = "running"
        total = len(plan.steps)
        for step in plan.steps:
            if self._cancel.is_set():
                break
            tool = self.registry[step.tool]
            step.status = "running"
            level = max(step.level, tool.level_of(substitute(step.args, self._outputs)))
            if level >= 2:
                if not self._ask_approval(plan, step):
                    step.status, step.message = "skipped", "Not approved."
                    self._cancel.set()
                    break
                step.status = "running"
            self.audit("plan_step", f"{step.n} {step.tool} start")
            res = self._execute(step, tool)
            step.message = res.message
            step.output = res.output
            self._outputs[step.n] = res.output
            if res.status == "ok":
                step.status = "done"
                self.notify(f"Step {step.n} of {total} ✓ {step.tool}: {res.message}")
            else:
                step.status = "failed"
                self.notify(f"Step {step.n} of {total} ✗ {step.tool}: {res.message}")
            self.audit("plan_step", f"{step.n} {step.tool} {step.status}")
            if step.status == "failed":
                break
        for step in plan.steps:
            if step.status in ("pending", "running", "waiting"):
                step.status = "skipped"
        done = sum(1 for s in plan.steps if s.status == "done")
        if self._cancel.is_set():
            plan.status = "cancelled"
        elif done == total:
            plan.status = "done"
        else:
            plan.status = "failed"
        self.audit("plan_finished", f"plan {plan.id} {plan.status} {done}/{total}")
        self._report(plan, done, total)

    def _report(self, plan, done, total):
        lines = [f"{MARK[s.status]} {s.n}. {s.tool}: {s.message or s.status}" for s in plan.steps]
        headline = {"done": f"The plan is complete: all {total} steps succeeded and were verified.",
                    "failed": f"The plan stopped: {done} of {total} steps succeeded.",
                    "cancelled": f"The plan was stopped: {done} of {total} steps were completed."}[plan.status]
        if plan.notices:
            lines.append("Not included: " + "; ".join(plan.notices))
        self.notify(headline + "\n" + "\n".join(lines), headline)

    # ---------- for the dashboard ----------
    def snapshot(self):
        p = self.plan
        if p is None:
            return None
        return {"id": p.id, "goal": p.goal, "status": p.status, "notices": p.notices,
                "steps": [{"n": s.n, "tool": s.tool, "why": s.why, "level": s.level,
                           "status": s.status, "message": s.message} for s in p.steps]}
