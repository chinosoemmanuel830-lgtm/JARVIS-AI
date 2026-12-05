"""Spoken/typed commands for the task planner."""
import re

from integrations.computer.actions import ActionError
from integrations.computer.assistant import ActionResult
from planner.plan import PlanError


def _r(p):
    return re.compile(p, re.IGNORECASE)


class PlannerCommands:
    def __init__(self, engine, computer):
        self.engine, self.computer = engine, computer

    def routes(self):
        return [
            (_r(r"^(?:please\s+)?(?:(?:make|create|prepare|draw\s+up)\s+(?:me\s+)?a\s+plan\s+(?:to|for|that)|plan\s+task:?|task:|do\s+this\s+task:?)\s+(.+)$"), self._make),
            (_r(r"^(?:cancel|discard|abort|stop)\s+(?:the\s+|this\s+|my\s+)?(?:plan|task)$"), self._cancel),
            (_r(r"^(?:show|what(?:'s|\s+is))\s+(?:the\s+)?(?:plan|task)(?:\s+status)?$|^plan\s+status$"), self._status),
        ]

    def _make(self, m, perms):
        goal = m.group(1).strip()
        try:
            plan = self.engine.create(goal)
        except PlanError as e:
            raise ActionError(f"I could not make a safe plan for that: {e}. Try describing it in "
                              "simpler steps using what I can do (type “what can you access” "
                              "to see my abilities).")
        except ActionError:
            raise
        except Exception as e:
            raise ActionError(str(e) or "The AI could not be reached to make a plan.")
        res = self.computer._confirm(
            self.engine.describe(plan),
            lambda: self.engine.start(plan),
            f"run this plan with {len(plan.steps)} steps",
            seconds=600)
        info = self.computer.pending_info()
        self.engine.draft_pending_id = info["id"] if info else None
        return res

    def _cancel(self, m, perms):
        if self.engine.cancel():
            return ActionResult("Plan stopped.", "Plan stopped.")
        return ActionResult("There is no plan to stop.", "There is no plan to stop.")

    def _status(self, m, perms):
        snap = self.engine.snapshot()
        if not snap:
            return ActionResult("There is no plan yet. Say “make a plan to …”.")
        lines = [f"Plan: {snap['goal']} ({snap['status']})"]
        lines += [f" {s['n']}. {s['tool']}: {s['status']}" for s in snap["steps"]]
        return ActionResult("\n".join(lines), f"The plan is {snap['status']}.")
