"""Tests for the task planner. Run:  python tests\\test_planner.py
Uses a FAKE AI and a temporary folder: no real apps open, nothing outside the temp folder changes."""
import json
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from integrations.computer import actions, permissions
from integrations.computer.assistant import ComputerAssistant
from planner import engine as engine_module
from planner.commands import PlannerCommands
from planner.engine import PlanEngine
from planner.llm_planner import make_plan
from planner.plan import PlanError, validate_plan
from planner.tools import ToolContext, build_tools

passed = failed = 0


def check(name, ok):
    global passed, failed
    passed, failed = (passed + 1, failed) if ok else (passed, failed + 1)
    print("PASS " if ok else "FAIL ", name)


def wait_for(cond, timeout=8):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.05)
    return False


tmp = tempfile.mkdtemp()
files = os.path.join(tmp, "Files"); os.makedirs(files)
script = os.path.join(files, "hello.py"); open(script, "w").write("print('script ran ok')")
open(os.path.join(files, "photo.jpg"), "w").write("x")
cfg = os.path.join(tmp, "perms.json")
json.dump({"approved_folders": [files], "notes_folder": os.path.join(files, "Notes"),
           "approved_apps": {"notepad": [sys.executable, "-c", "pass"]},
           "approved_websites": ["wikipedia.org"], "approved_scripts": {"hello": script}}, open(cfg, "w"))
data_dir = os.path.join(tmp, "data")
opened_urls, started = [], []
actions.open_url = lambda u: opened_urls.append(u)
os.startfile = lambda p: started.append(p)                    # pretend Windows "open"

ca = ComputerAssistant(config_path=cfg, data_dir=data_dir)
plan_replies = []
messages = []
ctx = ToolContext(load_perms=lambda: permissions.load(cfg), data_dir=data_dir,
                  llm=lambda prompt, system: "Draft text from the AI.",
                  summarize=lambda t, n: "summary", audit=ca._audit)
registry = build_tools(ctx)
engine = PlanEngine(registry, ctx, ca, lambda prompt, system: plan_replies.pop(0),
                    lambda text, speech=None: messages.append(text), ca._audit)
ca.add_routes(PlannerCommands(engine, ca).routes())


def say(t):
    r = ca.handle(t)
    return None if r is None else r.reply


def plan_json(steps, not_possible=()):
    return json.dumps({"steps": steps, "not_possible": list(not_possible)})


def step(tool, why="", **args):
    return {"tool": tool, "args": args, "why": why}


# ---------- validation ----------
bad = {
    "no steps": ({"steps": []}, "no steps"),
    "unknown tool": ({"steps": [step("hack_pc")]}, "unknown tool"),
    "restricted tool": ({"steps": [step("delete_file", file="a")]}, "restricted"),
    "shell is restricted": ({"steps": [step("run_command", cmd="dir")]}, "restricted"),
    "unknown argument": ({"steps": [step("create_folder", name="A", force="yes")]}, "unknown argument"),
    "missing argument": ({"steps": [step("write_text_file", folder="A", filename="a.md")]}, "missing"),
    "forward reference": ({"steps": [step("ask_ai", prompt="{s2}"), step("ask_ai", prompt="x")]}, "earlier step"),
    "too many steps": ({"steps": [step("system_info")] * 9}, "maximum"),
    "path in folder name": ({"steps": [step("create_folder", name="a/b")]}, "invalid value"),
    "non-text argument": ({"steps": [step("create_folder", name=["x"])]}, "must be text"),
}
for label, (raw, word) in bad.items():
    try:
        validate_plan(raw, registry); check(f"rejected: {label}", False)
    except PlanError as e:
        check(f"rejected: {label}", word in str(e))
p = validate_plan({"steps": [step("open_project_file", folder="A", filename="index.html"),
                             step("open_project_file", folder="A", filename="notes.md"),
                             step("open_website", url="wikipedia.org"),
                             step("open_website", url="example.com"),
                             step("run_script", name="hello")]}, registry)
check("levels: html=2, md=1, approved site=1, other site=2, script=2", [s.level for s in p.steps] == [2, 1, 1, 2, 2])
check("goal words add notices", "deleting data" in " ".join(
    validate_plan({"steps": [step("system_info")]}, registry, "delete my old files and check the system").notices))

# ---------- making a plan with the AI ----------
plan_replies[:] = ["I think you should...", "```json\n" + plan_json([step("system_info", "check")]) + "\n```"]
check("one retry fixes a bad first answer", make_plan("x", registry, lambda p_, s_: plan_replies.pop(0)).steps[0].tool == "system_info")
plan_replies[:] = ["nonsense", "still nonsense"]
try:
    make_plan("x", registry, lambda p_, s_: plan_replies.pop(0)); check("gives up after two bad answers", False)
except PlanError:
    check("gives up after two bad answers", True)

# ---------- a normal Level 1 plan, end to end ----------
plan_replies[:] = [plan_json([
    step("create_folder", "Make the folder", name="Solar Lamp"),
    step("ask_ai", "Draft the README", prompt="Write a README for a solar lamp"),
    step("write_text_file", "Save it", folder="Solar Lamp", filename="README.md", content="{s2}"),
])]
r = say("make a plan to create a project folder for a solar lamp with a README")
check("plan is shown and needs approval", r and "Plan:" in r and "approval" in r and "[L1] create_folder" in r)
check("nothing has run before approval", not os.path.exists(os.path.join(files, "Projects")))
say("yes")
check("plan finishes", engine.wait_idle() and engine.plan.status == "done")
readme = os.path.join(files, "Projects", "Solar Lamp", "README.md")
check("folder and file really exist, inside Projects", os.path.isfile(readme))
check("file holds the AI's draft (step output was passed on)", open(readme).read() == "Draft text from the AI.")
check("final report says it was verified", any("complete" in m and "verified" in m for m in messages))

# ---------- Level 2 step: asks again, then continues ----------
messages.clear()
plan_replies[:] = [plan_json([
    step("run_script", "Run my script", name="hello"),
    step("create_note", "Note it", title="done", text="script finished"),
])]
say("make a plan to run my hello script and make a note")
say("yes")
check("plan pauses for the Level 2 step", wait_for(lambda: ca.pending_info() and "Level 2" in ca.pending_info()["description"]))
check("script has not run before approval", engine.plan.steps[0].status == "waiting")
say("yes")
check("plan completes after approval", engine.wait_idle() and engine.plan.status == "done")
check("script output was captured", "script ran ok" in engine.plan.steps[0].output)
check("note was written after the Level 2 step", len(os.listdir(os.path.join(files, "Notes"))) == 1)

# ---------- denying a Level 2 step stops everything after it ----------
plan_replies[:] = [plan_json([
    step("run_script", "Run my script", name="hello"),
    step("create_folder", "Should never happen", name="After Denial"),
])]
say("make a plan to run the script then make a folder"); say("yes")
wait_for(lambda: ca.pending_info() and "Level 2" in ca.pending_info()["description"])
say("no")
check("denial cancels the plan", engine.wait_idle() and engine.plan.status == "cancelled")
check("steps after a denied step do not run", not os.path.exists(os.path.join(files, "Projects", "After Denial")))

# ---------- a failing step stops the plan and says so ----------
plan_replies[:] = [plan_json([
    step("open_app", "Open it", name="nonexistent program"),
    step("create_folder", "Should be skipped", name="Skipped Folder"),
])]
say("make a plan to open a program and then make a folder"); say("yes")
check("failure stops the plan", engine.wait_idle() and engine.plan.status == "failed")
check("later steps are marked skipped", engine.plan.steps[1].status == "skipped" and
      not os.path.exists(os.path.join(files, "Projects", "Skipped Folder")))
check("failure is reported honestly", any("✗" in m and "not in my approved apps" in m for m in messages))

# ---------- recovering from a manageable problem ----------
plan_replies[:] = [plan_json([
    step("write_text_file", "first", folder="Twice", filename="a.md", content="one"),
    step("write_text_file", "second", folder="Twice", filename="a.md", content="two"),
])]
say("make a plan to write the same file twice"); say("yes"); engine.wait_idle()
twice = sorted(os.listdir(os.path.join(files, "Projects", "Twice")))
check("existing file is never overwritten; a new name is used", twice == ["a (1).md", "a.md"] and
      open(os.path.join(files, "Projects", "Twice", "a.md")).read() == "one")
check("the rename is reported", "name was taken" in engine.plan.steps[1].message)

# ---------- safety inside tools ----------
plan_replies[:] = [plan_json([step("create_folder", name="..\\..\\evil")]), plan_json([step("create_folder", name="..\\..\\evil")])]
check("path separators are rejected before anything runs", "invalid value" in (say("make a plan to test paths") or ""))
plan_replies[:] = [plan_json([step("create_folder", "dots only", name="..")])]
say("make a plan to test dots"); say("yes"); engine.wait_idle()
check("a name made only of dots is refused by the tool", engine.plan.steps[0].status == "failed" and
      not os.path.exists(os.path.join(tmp, "evil")))
check("everything created stays inside Projects", all(
    os.path.realpath(os.path.join(files, "Projects", d)).startswith(os.path.realpath(os.path.join(files, "Projects")))
    for d in os.listdir(os.path.join(files, "Projects"))))
plan_replies[:] = [plan_json([step("write_text_file", folder="Safe", filename="note.txt", content="my password is hunter2")])]
say("make a plan to write a note"); say("yes"); engine.wait_idle()
check("secrets are not written to files", engine.plan.steps[0].status == "failed" and "secrets" in engine.plan.steps[0].message)
plan_replies[:] = [plan_json([step("write_text_file", folder="Safe", filename="run.exe", content="x")])]
say("make a plan to write an exe"); say("yes"); engine.wait_idle()
check("only allowed file types can be created", engine.plan.steps[0].status == "failed")

# ---------- opening a generated web page needs approval ----------
plan_replies[:] = [plan_json([
    step("write_text_file", "page", folder="Site", filename="index.html", content="<html></html>"),
    step("open_project_file", "show it", folder="Site", filename="index.html"),
])]
say("make a plan to build a page and open it"); say("yes")
wait_for(lambda: ca.pending_info() and "Level 2" in ca.pending_info()["description"])
check("opening .html waits for approval", not started)
say("yes"); engine.wait_idle()
check("then it opens", engine.plan.status == "done" and len(started) == 1)

# ---------- stopping, expiry and one-plan-at-a-time ----------
plan_replies[:] = [plan_json([step("run_script", "x", name="hello")])]
say("make a plan to run the script"); say("yes")
wait_for(lambda: ca.pending_info() and "Level 2" in ca.pending_info()["description"])
check("a second plan is refused while one is running",
      "already running" in (say("make a plan to check the system") or ""))
say("stop the plan")
check("stop cancels a waiting plan and clears the approval", engine.wait_idle() and engine.plan.status == "cancelled" and ca.pending_info() is None)

engine_module.STEP_APPROVAL_SECONDS = 1
plan_replies[:] = [plan_json([step("run_script", "x", name="hello")])]
say("make a plan to run the script"); say("yes")
check("an unanswered approval expires and stops the plan", engine.wait_idle(8) and engine.plan.status == "cancelled")
engine_module.STEP_APPROVAL_SECONDS = 120

plan_replies[:] = [plan_json([step("system_info", "look")])]
say("make a plan to check the system")
r = say("cancel the plan")
check("a plan waiting for approval can be discarded", "stopped" in r.lower() and engine.plan.status == "cancelled" and ca.pending_info() is None)
check("approving a discarded plan does nothing", say("yes") is None)

# ---------- restricted requests and bad AI answers ----------
plan_replies[:] = [plan_json([step("delete_file", file="x")]), plan_json([step("delete_file", file="x")])]
check("a plan with a restricted action is refused", "restricted" in (say("make a plan to delete my files") or ""))
plan_replies[:] = ["no json", "still no json"]
check("unusable AI answers give a helpful message", "could not make a safe plan" in (say("make a plan to do something") or ""))
check("normal chat is not intercepted", say("what is a plan?") is None and say("plan my day") is None)
check("status command", "Plan:" in (say("show the plan") or ""))

# ---------- snapshot and audit ----------
snap = engine.snapshot()
check("dashboard snapshot has what the panel needs", set(snap) >= {"goal", "status", "steps", "notices"} and
      set(snap["steps"][0]) >= {"n", "tool", "level", "status", "message"})
log = open(os.path.join(data_dir, "actions.log")).read()
check("plan events are in the audit log", all(k in log for k in ("plan_created", "plan_step", "plan_approved", "plan_finished")))
check("file contents are not in the audit log", "Draft text from the AI." not in log and "hunter2" not in log)

print(f"\n{passed} passed, {failed} failed")
print("SUCCESS: task planner works." if failed == 0 else "Some tests failed - read above.")
