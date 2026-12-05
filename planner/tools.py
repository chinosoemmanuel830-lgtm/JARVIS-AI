"""The only actions a plan may use. Each tool checks permissions itself and verifies
its own result. Level 1 = safe, Level 2 = needs approval when reached."""
import os
import re
import sys
import time

from integrations.computer import actions, documents, safety, sysinfo
from integrations.computer.actions import ActionError
from memory.safety import looks_secret

WORKSPACE_NAME = "Projects"
FILE_EXTS = {".txt", ".md", ".py", ".html", ".css", ".js", ".json", ".csv"}
SAFE_OPEN_EXTS = {".txt", ".md", ".png", ".jpg", ".jpeg", ".pdf"}
WEB_EXTS = {".html", ".htm"}
RESERVED = {"con", "prn", "aux", "nul"} | {f"com{i}" for i in range(1, 10)} | {f"lpt{i}" for i in range(1, 10)}
NAME_RE = r"[^<>:\"/\\|?*\x00-\x1f]{1,60}"
FILE_RE = r"[^<>:\"/\\|?*\x00-\x1f]{1,80}"
DRAFT_SYSTEM = ("You write content for a project file. Output ONLY the requested content, with no "
                "introduction, no explanation and no markdown code fences around it.")


class ToolResult:
    def __init__(self, status, message, output=""):
        self.status, self.message, self.output = status, message, output


class Param:
    def __init__(self, hint, required=True, max_len=500, pattern=None):
        self.hint, self.required, self.max_len, self.pattern = hint, required, max_len, pattern


class Tool:
    def __init__(self, name, level, description, params, handler):
        self.name, self.description, self.params, self.handler = name, description, params, handler
        self._level = level

    def level_of(self, args):
        return self._level(args) if callable(self._level) else self._level


class ToolContext:
    """What tools need from the rest of JARVIS."""
    def __init__(self, load_perms, data_dir, llm, summarize, audit, camera=None, vision=None):
        self.load_perms, self.data_dir, self.llm = load_perms, data_dir, llm
        self.summarize, self.audit, self.camera, self.vision = summarize, audit, camera, vision


# ---------- helpers ----------
def safe_name(name):
    name = re.sub(r"[<>:\"/\\|?*\x00-\x1f]", "-", name).strip().strip(".")
    name = re.sub(r"\s+", " ", name)[:60].strip()
    if not name or name.lower() in RESERVED:
        raise ActionError("That name cannot be used for a folder or file.")
    return name


def workspace(perms):
    if not perms.folders:
        raise ActionError("I have no approved folder to work in. Add one in "
                          "config/computer_permissions.json.")
    root = os.path.join(safety.real(perms.folders[0]), WORKSPACE_NAME)
    if not safety.in_approved(root, perms.folders):
        raise ActionError("The Projects folder must be inside an approved folder.")
    return root


def project_path(perms, folder, filename=None):
    root = workspace(perms)
    path = os.path.join(root, safe_name(folder))
    if filename is not None:
        path = os.path.join(path, safe_name(filename))
    if not safety.is_inside(path, root):
        raise ActionError("That location is outside my Projects folder.")
    return path


def unique_path(path):
    if not os.path.exists(path):
        return path
    base, ext = os.path.splitext(path)
    i = 1
    while os.path.exists(f"{base} ({i}){ext}"):
        i += 1
    return f"{base} ({i}){ext}"


def _ext(filename):
    return os.path.splitext(filename)[1].lower()


# ---------- tool handlers ----------
def t_system_info(args, ctx):
    text, _ = sysinfo.describe()
    return ToolResult("ok", "Read the system information.", text)


def t_search_files(args, ctx):
    found = actions.search_files(ctx.load_perms(), args["query"])
    text = "\n".join(found)
    return ToolResult("ok", f"Found {len(found)} file(s).", text)


def t_read_file(args, ctx):
    perms = ctx.load_perms()
    path = actions.resolve_file(perms, args["file"])
    text, truncated = documents.read_document(path, max_chars=6000)
    return ToolResult("ok", f"Read {os.path.basename(path)}" + (" (first part)." if truncated else "."), text)


def t_summarize_file(args, ctx):
    perms = ctx.load_perms()
    path = actions.resolve_file(perms, args["file"])
    text, _ = documents.read_document(path, max_chars=9000)
    summary = ctx.summarize(text, os.path.basename(path))
    return ToolResult("ok", f"Summarised {os.path.basename(path)}.", summary)


def t_ask_ai(args, ctx):
    answer = (ctx.llm(args["prompt"], DRAFT_SYSTEM) or "").strip()
    answer = re.sub(r"^```[a-z]*\n|\n```$", "", answer).strip()
    if not answer:
        return ToolResult("retry", "The AI returned nothing.")
    return ToolResult("ok", f"Drafted {len(answer)} characters of text.", answer[:100000])


def t_create_folder(args, ctx):
    path = project_path(ctx.load_perms(), args["name"])
    existed = os.path.isdir(path)
    os.makedirs(path, exist_ok=True)
    if not os.path.isdir(path):
        return ToolResult("failed", "I tried to create the folder but it does not exist.")
    return ToolResult("ok", ("The folder already existed: " if existed else "Created the folder ") + path, path)


def t_write_text_file(args, ctx):
    perms = ctx.load_perms()
    if _ext(args["filename"]) not in FILE_EXTS:
        raise ActionError("I only create these file types: " + ", ".join(sorted(FILE_EXTS)) + ".")
    content = args["content"]
    if looks_secret(content):
        raise ActionError("I will not write passwords, keys or similar secrets into a file.")
    folder = project_path(perms, args["folder"])
    os.makedirs(folder, exist_ok=True)
    path = unique_path(project_path(perms, args["folder"], args["filename"]))   # never overwrite
    data = content.encode("utf-8")
    with open(path, "xb") as f:
        f.write(data)
    if not os.path.isfile(path) or os.path.getsize(path) != len(data):          # verify
        return ToolResult("failed", "I wrote the file but could not verify it.")
    renamed = "" if os.path.basename(path) == safe_name(args["filename"]) else " (name was taken, so I used a new one)"
    return ToolResult("ok", f"Saved {path}{renamed}", path)


def t_create_note(args, ctx):
    path = actions.create_note(ctx.load_perms(), args["title"], args["text"])
    if not os.path.isfile(path):
        return ToolResult("failed", "I could not verify the note was saved.")
    return ToolResult("ok", f"Saved the note {path}", path)


def t_open_app(args, ctx):
    perms = ctx.load_perms()
    name = args["name"]
    key = actions.find_app(perms, name)
    if key:
        actions.open_app(perms, key)
        return ToolResult("ok", f"Sent the launch request for {key}. (I cannot see the window, "
                                "but Windows reported no error.)", key)
    if perms.start_menu:
        found = actions.match_start_menu(actions.start_menu_apps(), name)
        if len(found) == 1:
            actions.launch_shortcut(actions.start_menu_apps()[found[0]])
            return ToolResult("ok", f"Sent the launch request for {found[0]}. (I cannot see the "
                                    "window, but Windows reported no error.)", found[0])
        if len(found) > 1:
            raise ActionError("Several programs match: " + ", ".join(found[:6]) + ".")
    raise ActionError(f"“{name}” is not in my approved apps.")


def _website_level(args):
    try:
        _url, host = actions.prepare_url(args.get("url", "x.invalid"))
    except ActionError:
        return 2
    return 1 if _approved_hosts and any(host == d or host.endswith("." + d) for d in _approved_hosts()) else 2


_approved_hosts = None      # set by build_tools


def t_open_website(args, ctx):
    url, host = actions.prepare_url(args["url"])
    actions.open_url(url)
    return ToolResult("ok", f"Sent {host} to your browser.", url)


def _open_level(args):
    return 2 if _ext(args.get("filename", "")) in WEB_EXTS else 1


def t_open_project_file(args, ctx):
    perms = ctx.load_perms()
    ext = _ext(args["filename"])
    if ext not in SAFE_OPEN_EXTS | WEB_EXTS:
        raise ActionError("I only open .html, .txt, .md, .pdf and picture files.")
    path = project_path(perms, args["folder"], args["filename"])
    if not os.path.isfile(path):
        raise ActionError("That file does not exist.")
    if hasattr(os, "startfile"):
        os.startfile(path)
    else:
        import webbrowser
        webbrowser.open("file://" + path)
    return ToolResult("ok", f"Asked Windows to open {os.path.basename(path)}.", path)


def t_organize_files(args, ctx):
    perms = ctx.load_perms()
    folder = actions.resolve_folder(perms, args["folder"])
    moves = actions.plan_organize(folder)
    if not moves:
        return ToolResult("ok", "There was nothing to organise.")
    n = actions.run_organize(moves, os.path.join(ctx.data_dir, "last_organize.json"))
    if n == 0:
        return ToolResult("failed", "I could not move any files.")
    partial = f" ({len(moves) - n} could not be moved)" if n < len(moves) else ""
    return ToolResult("ok", f"Moved {n} file(s){partial}. Nothing was deleted. "
                            "(“undo last organise” puts them back.)")


def t_run_script(args, ctx):
    perms = ctx.load_perms()
    name = args["name"].strip().lower()
    path = perms.scripts.get(name)
    if not path:
        raise ActionError(f"“{name}” is not an approved script.")
    code, out = actions.run_script(path)
    return ToolResult("ok" if code == 0 else "failed", f"Script finished with exit code {code}.", out)


def t_camera_on(args, ctx):
    ok, msg = ctx.camera.start()
    if ok:
        ctx.camera.mark_baseline()
    return ToolResult("ok" if ok else "failed", msg)


def t_camera_describe(args, ctx):
    if not ctx.camera.is_on:
        raise ActionError("The camera is off.")
    res = ctx.vision._describe(None, ctx.load_perms())
    return ToolResult("ok", "Looked through the camera.", res.reply)


def t_camera_off(args, ctx):
    ctx.camera.stop()
    return ToolResult("ok" if not ctx.camera.is_on else "failed", "The camera is off.")


def build_tools(ctx):
    """Returns {name: Tool}. Camera tools are only included when a camera exists."""
    global _approved_hosts
    _approved_hosts = lambda: ctx.load_perms().websites
    P = Param
    tools = [
        Tool("system_info", 1, "Read basic computer information (CPU, memory, disk).", {}, t_system_info),
        Tool("search_files", 1, "Find files by name in approved folders.", {"query": P("words in the file name", max_len=100)}, t_search_files),
        Tool("read_file", 1, "Read an approved text, Word or PDF file.", {"file": P("file name", max_len=200)}, t_read_file),
        Tool("summarize_file", 1, "Summarise an approved document.", {"file": P("file name", max_len=200)}, t_summarize_file),
        Tool("ask_ai", 1, "Ask the AI to draft text (README, plan, code, web page). Output can be used later as {sN}.", {"prompt": P("what to write", max_len=3000)}, t_ask_ai),
        Tool("create_folder", 1, "Create a project folder inside the Projects workspace.", {"name": P("folder name", max_len=60, pattern=NAME_RE, )}, t_create_folder),
        Tool("write_text_file", 1, "Save a NEW text/code file (.txt .md .py .html .css .js .json .csv) in a project folder. Never overwrites.",
             {"folder": P("project folder name", max_len=60, pattern=NAME_RE), "filename": P("file name with extension", max_len=80, pattern=FILE_RE), "content": P("file text, or {sN}", max_len=100000)}, t_write_text_file),
        Tool("create_note", 1, "Save a short note in the Notes folder.", {"title": P("title", max_len=100), "text": P("text", max_len=3000)}, t_create_note),
        Tool("open_app", 1, "Open an approved program.", {"name": P("program name", max_len=60)}, t_open_app),
        Tool("open_website", _website_level, "Open a website (Level 1 for approved sites, Level 2 otherwise).", {"url": P("web address", max_len=300)}, t_open_website),
        Tool("open_project_file", _open_level, "Open a file from a project folder (.html needs approval, Level 2).",
             {"folder": P("project folder name", max_len=60, pattern=NAME_RE), "filename": P("file name", max_len=80, pattern=FILE_RE)}, t_open_project_file),
        Tool("organize_files", 2, "Sort files in an approved folder into sub-folders (nothing is deleted).", {"folder": P("approved folder name", max_len=200)}, t_organize_files),
        Tool("run_script", 2, "Run a Python script from the approved scripts list.", {"name": P("approved script name", max_len=60)}, t_run_script),
    ]
    if ctx.camera is not None and ctx.vision is not None:
        tools += [
            Tool("camera_on", 2, "Turn the camera on.", {}, t_camera_on),
            Tool("camera_describe", 1, "Describe what the camera sees (camera must be on).", {}, t_camera_describe),
            Tool("camera_off", 1, "Turn the camera off.", {}, t_camera_off),
        ]
    return {t.name: t for t in tools}
