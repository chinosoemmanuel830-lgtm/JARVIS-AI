"""Understands computer commands, asks for confirmation, and keeps an audit log.

IMPORTANT SAFETY DESIGN
- Commands are matched against a fixed list of patterns. The AI model never writes
  commands that get executed, and file contents are never treated as commands.
- Anything outside config/computer_permissions.json is refused.
- Risky actions wait for an explicit yes (spoken, typed or button) for 60 seconds.
"""
import json
import os
import re
import threading
import time
from urllib.parse import quote_plus

from integrations.computer import actions, documents, permissions, safety, sysinfo
from integrations.computer.actions import ActionError

CONFIRM_SECONDS = 60
YES = re.compile(r"^(?:yes|yeah|yep|confirm(?:ed)?|approve[d]?|do it|go ahead|proceed|ok(?:ay)?)$", re.I)
NO = re.compile(r"^(?:no|nope|cancel|deny|denied|abort|don'?t|do not|stop)$", re.I)
NOT_FILE_TLDS = {"txt", "md", "py", "pdf", "docx", "doc", "json", "csv", "exe", "png", "jpg",
                 "jpeg", "zip", "log", "xlsx", "pptx", "mp3", "mp4"}


class ActionResult:
    def __init__(self, reply, speech=None):
        self.reply = reply
        self.speech = speech


def _r(pattern):
    return re.compile(pattern, re.IGNORECASE)


class ComputerAssistant:
    def __init__(self, config_path=permissions.CONFIG_PATH, data_dir=None,
                 summarize=None, is_enabled=lambda: True):
        self.config_path = config_path
        self.data_dir = data_dir or os.path.join(permissions.PROJECT_ROOT, "data")
        self.summarize = summarize            # function(text, filename) -> summary
        self.is_enabled = is_enabled
        self._lock = threading.Lock()
        self._pending = None
        self._next_id = 1
        self._routes = [
            (_r(r"^(?:show\s+|tell\s+me\s+|what(?:'s|\s+is)\s+)?(?:my\s+|the\s+)?(?:system\s+(?:info|information|status|performance)|computer\s+(?:info|information|specs|status|performance)|cpu\s+usage|ram\s+usage|memory\s+usage)$|^how\s+is\s+my\s+computer(?:\s+doing)?$"), self._sysinfo),
            (_r(r"^(?:what\s+(?:can|may)\s+you\s+(?:access|open)|list\s+(?:your\s+)?(?:approved|allowed)\s+\w+|show\s+(?:your\s+)?permissions)$"), self._perms_list),
            (_r(r"^(?:search\s+(?:google|the\s+web|online|the\s+internet)\s+for|google)\s+(.+)$"), self._web_search),
            (_r(r"^undo\s+(?:the\s+)?last\s+organi[sz]e(?:ation)?$"), self._undo),
            (_r(r"^organi[sz]e\s+(?:the\s+)?files\s+in\s+(?:my\s+|the\s+)?(.+?)(?:\s+folder)?$"), self._organize),
            (_r(r"^organi[sz]e\s+(?:my\s+|the\s+)?(.+?)\s+folder$"), self._organize),
            (_r(r"^run\s+(?:the\s+)?script\s+(.+)$"), self._run_script),
            (_r(r"^(?:create|write|save)\s+(?:a\s+)?(?:note|file)\s+(?:called|named|titled)\s+(.+?)\s*(?:saying|that\s+says|with\s+text|:)\s+(.+)$"), self._note),
            (_r(r"^summari[sz]e\s+(?:the\s+)?(?:file|document)\s+(.+)$"), self._summarize),
            (_r(r"^(?:read|show|open)\s+(?:the\s+)?(?:file|document)\s+(.+)$"), self._read),
            (_r(r"^(?:find|locate|search\s+for)\s+(?:the\s+|my\s+)?files?\s+(?:named\s+|called\s+|with\s+|containing\s+|about\s+)?(.+)$"), self._find),
            (_r(r"^(?:open|go\s+to|visit|browse\s+to)\s+(?:the\s+)?(?:website\s+)?((?:https?://)?[^\s/]+\.([a-z]{2,})(?:/\S*)?)$"), self._url),
            (_r(r"^(?:open|launch)\s+(?:the\s+)?(.+?)(?:\s+(?:app|application|program))?$"), self._open),
        ]

    def add_routes(self, routes):
        """Add more command patterns (they are checked before the built-in ones)."""
        self._routes = list(routes) + self._routes

    # ---------- audit log ----------
    def _audit(self, event, detail=""):
        try:
            os.makedirs(self.data_dir, exist_ok=True)
            with open(os.path.join(self.data_dir, "actions.log"), "a", encoding="utf-8") as f:
                f.write(json.dumps({"ts": time.strftime("%Y-%m-%d %H:%M:%S"),
                                    "event": event, "detail": str(detail)[:300]}) + "\n")
        except OSError:
            pass

    # ---------- confirmation ----------
    def _confirm(self, description, run, speech_what, on_deny=None, seconds=CONFIRM_SECONDS):
        with self._lock:
            pid = self._next_id
            self._next_id += 1
            self._pending = {"id": pid, "description": description, "run": run, "on_deny": on_deny,
                             "expires": time.time() + seconds}
        self._audit("needs_approval", description)
        return ActionResult(
            f"I need your approval first:\n{description}\n"
            "Say or type “yes” to go ahead, or “no” to cancel (or use the buttons). "
            f"This expires in {int(seconds)} seconds.",
            f"I need your approval to {speech_what}. Say yes or no.")

    def _live_pending(self):
        with self._lock:
            p = self._pending
            if p and time.time() > p["expires"]:
                self._pending = None
                p = None
            return p

    def pending_info(self):
        p = self._live_pending()
        if not p:
            return None
        return {"id": p["id"], "description": p["description"],
                "seconds_left": max(0, int(p["expires"] - time.time()))}

    def resolve(self, approve, pid=None):
        """Approve or deny the waiting action. Returns an ActionResult or None."""
        p = self._live_pending()
        if not p or (pid is not None and pid != p["id"]):
            return None
        with self._lock:
            self._pending = None
        if not approve:
            self._audit("denied", p["description"])
            if p.get("on_deny"):
                p["on_deny"]()
            return ActionResult("Cancelled. I did not do anything.", "Cancelled.")
        self._audit("approved", p["description"])
        try:
            res = p["run"]()
        except ActionError as e:
            res = ActionResult(str(e))
        except Exception as e:
            self._audit("error", f"{type(e).__name__}: {e}")
            res = ActionResult(f"That did not work: {type(e).__name__}.")
        self._audit("done", p["description"])
        return res

    # ---------- main entry ----------
    def handle(self, text):
        t = re.sub(r"[.!?]+\s*$", "", text.strip())
        if self._live_pending():
            if YES.match(t):
                return self.resolve(True)
            if NO.match(t):
                return self.resolve(False)
        for pattern, handler in self._routes:
            m = pattern.match(t)
            if not m:
                continue
            if not self.is_enabled():
                return ActionResult("Computer actions are switched off. "
                                    "Turn them on in the Computer panel.")
            try:
                res = handler(m, permissions.load(self.config_path))
            except permissions.ConfigError as e:
                return ActionResult(str(e))
            except (ActionError, documents.DocumentError) as e:
                self._audit("refused", f"{t[:80]} -> {e}")
                return ActionResult(str(e))
            except Exception as e:
                self._audit("error", f"{type(e).__name__}: {e}")
                return ActionResult(f"Something went wrong: {type(e).__name__}"
                                    + (f" - {str(e)[:150]}" if str(e) else "") + ".")
            if res is not None:
                return res
        return None

    # ---------- handlers ----------
    def _sysinfo(self, m, perms):
        text, speech = sysinfo.describe()
        return ActionResult(text, speech)

    def _perms_list(self, m, perms):
        folders = "\n".join(f"  - {f}" for f in perms.folders) or "  (none)"
        lines = [f"Apps I may open: {', '.join(sorted(perms.apps)) or 'none'}"
                 + (" plus any program with a Start Menu shortcut" if perms.start_menu else ""),
                 f"Folders I may read: \n{folders}",
                 f"Websites I open without asking: {', '.join(perms.websites) or 'none'}",
                 f"Scripts I may run (with your approval): {', '.join(sorted(perms.scripts)) or 'none'}",
                 "I cannot delete files, install software or change settings.",
                 "Edit config/computer_permissions.json to change these."]
        return ActionResult("\n".join(lines), "I have listed what I am allowed to access.")

    def _web_search(self, m, perms):
        q = m.group(1).strip()[:200]
        actions.open_url("https://www.google.com/search?q=" + quote_plus(q))
        self._audit("web_search", q)
        return ActionResult(f"Searching Google for “{q}” in your browser.", "Searching Google.")

    def _url(self, m, perms):
        if m.group(2).lower() in NOT_FILE_TLDS:
            return None                                  # looks like a file name, not a website
        url, host = actions.prepare_url(m.group(1))
        if actions.website_approved(perms, host):
            actions.open_url(url)
            self._audit("open_website", url)
            return ActionResult(f"Opening {host}.", f"Opening {host}.")

        def run():
            actions.open_url(url)
            return ActionResult(f"Opening {host}.", f"Opening {host}.")
        return self._confirm(f"Open the website {url}", run, f"open {host}")

    def _open(self, m, perms):
        name = m.group(1).strip()
        key = actions.find_app(perms, name)
        if key:
            actions.open_app(perms, key)
            self._audit("open_app", key)
            return ActionResult(f"Opening {key}.", f"Opening {key}.")
        if perms.start_menu:
            found = actions.match_start_menu(actions.start_menu_apps(), name)
            if len(found) == 1:
                actions.launch_shortcut(actions.start_menu_apps()[found[0]])
                self._audit("open_start_menu_app", found[0])
                return ActionResult(f"Opening {found[0]}.", f"Opening {found[0]}.")
            if len(found) > 1:
                shown = ", ".join(found[:6])
                return ActionResult(f"I found several programs: {shown}. Which one do you mean?",
                                    "I found several programs. Which one do you mean?")
        if len(name.split()) <= 3:
            apps = ", ".join(sorted(perms.apps)) or "none yet"
            return ActionResult(f"“{name}” is not in my approved apps. Approved apps: {apps}. "
                                "You can add more in config/computer_permissions.json.",
                                f"{name} is not in my approved apps.")
        return None                                      # long sentence: let the AI answer

    def _find(self, m, perms):
        results = actions.search_files(perms, m.group(1))
        self._audit("find_files", m.group(1)[:80])
        if not results:
            return ActionResult(f"I found no files matching “{m.group(1).strip()}” in my approved folders.",
                                "I found no matching files.")
        listing = "\n".join(f"{i}. {p}" for i, p in enumerate(results, 1))
        names = ", ".join(os.path.basename(p) for p in results[:3])
        return ActionResult(f"I found {len(results)} file(s):\n{listing}",
                            f"I found {len(results)} files, including {names}.")

    def _read(self, m, perms):
        if m.group(0).lower().startswith("open"):           # e.g. "open file explorer"
            key = actions.find_app(perms, "file " + m.group(1))
            if key:
                actions.open_app(perms, key)
                self._audit("open_app", key)
                return ActionResult(f"Opening {key}.", f"Opening {key}.")
        path = actions.resolve_file(perms, m.group(1))
        text, truncated = documents.read_document(path, max_chars=1500)
        self._audit("read_file", path)
        more = "\n\n[…shortened. Ask me to summarise it for the whole picture.]" if truncated else ""
        return ActionResult(f"{os.path.basename(path)}:\n\n{text}{more}",
                            f"I have shown the start of {os.path.basename(path)} on screen.")

    def _summarize(self, m, perms):
        path = actions.resolve_file(perms, m.group(1))
        text, truncated = documents.read_document(path, max_chars=12000)
        self._audit("summarize_file", path)
        name = os.path.basename(path)
        if not self.summarize:
            return ActionResult(f"{name}:\n\n{text[:1500]}")
        try:
            summary = self.summarize(text, name)
        except Exception as e:
            return ActionResult(f"I read {name} but could not summarise it: {e}")
        note = "\n\n(Only the first part of a long file was used.)" if truncated else ""
        return ActionResult(f"Summary of {name}:\n\n{summary}{note}", summary)

    def _note(self, m, perms):
        path = actions.create_note(perms, m.group(1), m.group(2))
        self._audit("create_note", path)
        return ActionResult(f"Saved the note as {path}",
                            "Your note has been saved.")

    def _organize(self, m, perms):
        folder = actions.resolve_folder(perms, m.group(1))
        moves = actions.plan_organize(folder)
        if not moves:
            return ActionResult(f"There is nothing to organise in {folder}. "
                                "(I only sort images, documents, audio, video, archives, code and programs.)")
        sample = "\n".join(f"  {os.path.basename(s)} -> {os.path.basename(os.path.dirname(d))}/"
                           for s, d in moves[:8])
        more = f"\n  …and {len(moves) - 8} more" if len(moves) > 8 else ""
        log = os.path.join(self.data_dir, "last_organize.json")

        def run():
            n = actions.run_organize(moves, log)
            return ActionResult(f"Moved {n} file(s). Nothing was deleted. "
                                "Say “undo last organise” to put them back.",
                                f"Done. I moved {n} files.")
        return self._confirm(f"Move {len(moves)} file(s) into sub-folders inside {folder}:\n{sample}{more}",
                             run, f"organise {len(moves)} files")

    def _undo(self, m, perms):
        log = os.path.join(self.data_dir, "last_organize.json")
        if not os.path.isfile(log):
            raise ActionError("There is nothing to undo.")

        def run():
            n = actions.run_undo(log)
            return ActionResult(f"Put {n} file(s) back where they were.", f"Done. I restored {n} files.")
        return self._confirm("Undo the last file organising (move the files back).", run, "undo the last organising")

    def _run_script(self, m, perms):
        name = m.group(1).strip().lower()
        path = perms.scripts.get(name)
        if not path:
            names = ", ".join(sorted(perms.scripts)) or "none"
            raise ActionError(f"“{name}” is not an approved script. Approved scripts: {names}.")

        def run():
            code, out = actions.run_script(path)
            self._audit("ran_script", f"{name} exit={code}")
            return ActionResult(f"Script “{name}” finished (exit code {code}).\n{out or '(no output)'}",
                                f"The script {name} has finished.")
        return self._confirm(f"Run the approved script “{name}”:\n{path}", run, f"run the script {name}")

    # ---------- for the dashboard ----------
    def permissions_summary(self):
        try:
            p = permissions.load(self.config_path)
        except permissions.ConfigError as e:
            return {"error": str(e)}
        return {"apps": sorted(p.apps), "folders": p.folders, "websites": p.websites,
                "scripts": sorted(p.scripts)}
