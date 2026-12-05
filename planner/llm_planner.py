"""Asks the AI for a plan, then lets plan.py decide whether it is acceptable."""
from planner.plan import PlanError, extract_json, validate_plan

EXAMPLE = """{"steps":[
 {"tool":"create_folder","args":{"name":"Demo Project"},"why":"Make a folder for the project"},
 {"tool":"ask_ai","args":{"prompt":"Write a short README for a demo project about a solar lamp."},"why":"Draft the README text"},
 {"tool":"write_text_file","args":{"folder":"Demo Project","filename":"README.md","content":"{s2}"},"why":"Save the README in the folder"}],
 "not_possible":[]}"""


def build_system(registry):
    lines = []
    for t in registry.values():
        args = ", ".join(t.params) or "no arguments"
        level = t.level_of({}) if not callable(t._level) else "1 or 2"
        lines.append(f"- {t.name}({args}): {t.description} [Level {level}]")
    return (
        "You are the planning module of a personal assistant. Turn the user's goal into a short "
        "plan using ONLY these tools:\n" + "\n".join(lines) + "\n\n"
        "Rules:\n"
        "- Answer with ONE JSON object and nothing else: {\"steps\": [...], \"not_possible\": [...]}.\n"
        "- Each step is {\"tool\": name, \"args\": {...}, \"why\": short reason}. Use at most 8 steps.\n"
        "- Use ask_ai to draft any text or code, then write_text_file to save it. A later step can "
        "use an earlier step's result by writing {s1}, {s2} and so on (the step number).\n"
        "- Files are created inside the Projects workspace. Use the same folder name in every step.\n"
        "- Never invent tools. You cannot delete things, install software, send messages, make calls, "
        "pay for anything or change passwords. If part of the goal needs that, leave it out and add "
        "a short sentence to not_possible.\n\nExample:\n" + EXAMPLE)


def make_plan(goal, registry, llm):
    """llm(prompt, system) -> text. Raises PlanError if no acceptable plan comes back."""
    system = build_system(registry)
    base = f"Goal: {goal}\nAnswer with the JSON plan only."
    problem = None
    for _attempt in range(2):
        prompt = base if problem is None else (
            f"{base}\n\nYour previous answer was rejected because {problem}. "
            "Correct it and answer with the JSON plan only.")
        try:
            return validate_plan(extract_json(llm(prompt, system)), registry, goal)
        except PlanError as e:
            problem = str(e)
    raise PlanError(problem)
