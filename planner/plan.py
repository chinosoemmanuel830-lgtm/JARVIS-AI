"""Plan data, validation and templating. The AI only proposes data; this code decides
what is allowed."""
import itertools
import json
import re

MAX_STEPS = 8
REF = re.compile(r"\{s(\d+)\}")
# Level 3 (restricted) actions. They do not exist as tools, and are named here so the
# refusal can be explained clearly.
RESTRICTED_TOOLS = {"delete_file", "delete_folder", "remove_file", "send_email", "send_message",
                    "install_software", "make_call", "place_call", "transfer_money", "pay",
                    "change_password", "run_command", "shell", "exec", "format_drive"}
_RESTRICTED_WORDS = [
    (r"\b(?:delete|erase|wipe|remove)\b.*\b(?:file|folder|data|photo|document|drive)s?\b", "deleting data (Level 3, restricted)"),
    (r"\binstall\b", "installing software (not available yet)"),
    (r"\b(?:send|email|e-mail|text|sms|whatsapp)\b.*\b(?:message|email|mail|sms|text|whatsapp|him|her|them)\b", "sending messages (not available yet)"),
    (r"\b(?:call|phone|ring)\s+(?:me|him|her|them|\w+)\b", "phone calls (needs the Android app, not built yet)"),
    (r"\b(?:pay|purchase|buy|transfer\s+money|bank|credit\s+card)\b", "financial actions (Level 3, restricted)"),
    (r"\b(?:password|credential|login|log in|2fa)\b", "security and login changes (Level 3, restricted)"),
]
_ids = itertools.count(1)


class PlanError(Exception):
    pass


class Step:
    def __init__(self, n, tool, args, why, level):
        self.n, self.tool, self.args, self.why, self.level = n, tool, args, why, level
        self.status, self.message, self.output = "pending", "", ""


class Plan:
    def __init__(self, goal, steps, notices):
        self.id = next(_ids)
        self.goal, self.steps, self.notices = goal, steps, notices
        self.status = "draft"          # draft, approved, running, done, failed, cancelled


def extract_json(text):
    """Pull the first JSON object out of the AI's answer (it may add words or ``` fences)."""
    text = re.sub(r"```(?:json)?", "", text or "")
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise PlanError("the AI did not answer with a JSON plan")
    try:
        data = json.loads(text[start:end + 1])
    except ValueError:
        raise PlanError("the AI's plan was not valid JSON")
    if not isinstance(data, dict):
        raise PlanError("the AI's plan was not a JSON object")
    return data


def restricted_notices(goal):
    low = (goal or "").lower()
    return [label for pattern, label in _RESTRICTED_WORDS if re.search(pattern, low)]


def validate_plan(raw, registry, goal=""):
    steps_raw = raw.get("steps")
    if not isinstance(steps_raw, list) or not steps_raw:
        raise PlanError("the plan has no steps")
    if len(steps_raw) > MAX_STEPS:
        raise PlanError(f"the plan has {len(steps_raw)} steps; the maximum is {MAX_STEPS}")
    steps = []
    for i, item in enumerate(steps_raw, 1):
        if not isinstance(item, dict):
            raise PlanError(f"step {i} is not an object")
        name = str(item.get("tool", "")).strip().lower()
        if name in RESTRICTED_TOOLS:
            raise PlanError(f"step {i} uses “{name}”, which is a restricted action I do not perform")
        tool = registry.get(name)
        if tool is None:
            raise PlanError(f"step {i} uses an unknown tool “{name[:30]}”")
        args = item.get("args") or {}
        if not isinstance(args, dict):
            raise PlanError(f"step {i}: args must be an object")
        clean = {}
        for key, value in args.items():
            spec = tool.params.get(key)
            if spec is None:
                raise PlanError(f"step {i} ({name}) has an unknown argument “{key}”")
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                value = str(value)
            if not isinstance(value, str):
                raise PlanError(f"step {i}: argument “{key}” must be text")
            if len(value) > spec.max_len:
                raise PlanError(f"step {i}: argument “{key}” is too long")
            if spec.pattern and not re.fullmatch(spec.pattern, REF.sub("x", value)):
                raise PlanError(f"step {i}: argument “{key}” has an invalid value ({spec.hint})")
            for ref in REF.findall(value):
                if not 1 <= int(ref) < i:
                    raise PlanError(f"step {i} refers to {{s{ref}}}, which is not an earlier step")
            clean[key] = value
        for key, spec in tool.params.items():
            if spec.required and key not in clean:
                raise PlanError(f"step {i} ({name}) is missing the argument “{key}”")
        why = str(item.get("why", ""))[:200]
        steps.append(Step(i, name, clean, why, tool.level_of(clean)))
    notices = []
    extra = raw.get("not_possible")
    if isinstance(extra, list):
        notices += [str(x)[:200] for x in extra[:5] if str(x).strip()]
    for n in restricted_notices(goal):
        if n not in notices:
            notices.append(n)
    return Plan(goal, steps, notices)


def substitute(args, outputs):
    """Replace {sN} with the output of step N (data only; it can never add new steps)."""
    def fill(value):
        return REF.sub(lambda m: outputs.get(int(m.group(1)), "")[:20000], value)
    return {k: fill(v) for k, v in args.items()}
