"""The individual computer actions. Each one checks permissions itself."""
import ipaddress
import json
import os
import re
import shutil
import subprocess
import sys
import time
from urllib.parse import urlparse

from integrations.computer import safety
from memory.safety import looks_secret

MAX_DEPTH = 6
MAX_MOVES = 200
SCRIPT_TIMEOUT = 60

CATEGORIES = {}
for _folder, _exts in {
    "Images": ".jpg .jpeg .png .gif .bmp .webp .svg",
    "Documents": ".pdf .doc .docx .txt .md .rtf .odt .ppt .pptx .xls .xlsx .csv",
    "Audio": ".mp3 .wav .flac .m4a .ogg",
    "Video": ".mp4 .mkv .avi .mov .wmv",
    "Archives": ".zip .rar .7z .tar .gz",
    "Code": ".py .js .html .css .c .cpp .h .json",
    "Programs": ".exe .msi",
}.items():
    for _e in _exts.split():
        CATEGORIES[_e] = _folder


class ActionError(Exception):
    """A problem to explain to the user in plain words."""


# ---------- apps ----------
def find_app(perms, name):
    n = name.lower().strip()
    if n in perms.apps:
        return n
    matches = [k for k in perms.apps if n in k or k in n]
    return matches[0] if len(matches) == 1 else None


def open_app(perms, key):
    cmd = perms.apps[key]
    exe = shutil.which(cmd[0]) or (cmd[0] if os.path.isfile(cmd[0]) else None)
    if not exe:
        raise ActionError(f"I cannot find '{cmd[0]}' on this computer. "
                          "Check the path in config/computer_permissions.json.")
    subprocess.Popen([exe] + cmd[1:], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL)          # no shell, fixed command only


def start_menu_apps(roots=None):
    """Programs with a Start Menu shortcut: {lowercase name: .lnk path}. Windows only."""
    if roots is None:
        if not sys.platform.startswith("win"):
            return {}
        sub = os.path.join("Microsoft", "Windows", "Start Menu", "Programs")
        roots = [os.path.join(os.environ.get("ProgramData", ""), sub),
                 os.path.join(os.environ.get("APPDATA", ""), sub)]
    apps = {}
    for root in roots:
        if not root or not os.path.isdir(root):
            continue
        for dirpath, _dirs, files in os.walk(root):
            for f in files:
                if not f.lower().endswith(".lnk"):
                    continue
                name = os.path.splitext(f)[0].lower().strip()
                if any(bad in name for bad in ("uninstall", "remove", "installer")):
                    continue                              # never offer uninstallers
                apps.setdefault(name, os.path.join(dirpath, f))
    return apps


def match_start_menu(apps, name):
    n = name.lower().strip()
    if n in apps:
        return [n]
    return sorted(k for k in apps if n in k)


def launch_shortcut(path):
    if not hasattr(os, "startfile"):
        raise ActionError("Opening Start Menu programs only works on Windows.")
    os.startfile(path)                                    # opens the program, nothing else


# ---------- websites ----------
def prepare_url(raw):
    """Return (url, host) or raise ActionError. Only plain http/https sites."""
    raw = raw.strip().strip("\"'")
    if not re.match(r"^https?://", raw, re.I):
        if re.match(r"^[a-z][a-z0-9+.\-]*:", raw, re.I) and not re.match(r"^[^/]+:\d+", raw):
            raise ActionError("I only open http and https websites.")
        raw = "https://" + raw
    u = urlparse(raw)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ActionError("That does not look like a valid website address.")
    if u.username or u.password:
        raise ActionError("I do not open links that contain a login or password.")
    host = u.hostname.lower()
    try:
        ipaddress.ip_address(host)
        is_ip = True
    except ValueError:
        is_ip = False
    if is_ip or host == "localhost" or host.endswith(".local") or "." not in host:
        raise ActionError("I only open normal public websites, not IP addresses or local addresses.")
    return raw, host


def website_approved(perms, host):
    return any(host == d or host.endswith("." + d) for d in perms.websites)


def open_url(url):
    import webbrowser
    webbrowser.open(url)


# ---------- files ----------
def search_files(perms, query, limit=20, max_scan=20000):
    words = re.findall(r"[a-z0-9]+", query.lower())
    if not words:
        return []
    found, scanned = [], 0
    for folder in perms.folders:
        base = safety.real(folder)
        if not os.path.isdir(base):
            continue
        for root, dirs, files in os.walk(base, followlinks=False):
            dirs[:] = [d for d in dirs if d.lower() not in safety.SKIP_DIRS and not d.startswith(".")]
            if root[len(base):].count(os.sep) >= MAX_DEPTH:
                dirs[:] = []
            for f in files:
                scanned += 1
                if scanned > max_scan:
                    return found
                if f.startswith("."):
                    continue
                low = f.lower()
                path = os.path.join(root, f)
                if all(w in low for w in words) and not os.path.islink(path) \
                        and not safety.is_sensitive(path):
                    found.append(path)
                    if len(found) >= limit:
                        return found
    return found


def resolve_file(perms, ref):
    ref = ref.strip().strip("\"'")
    if os.path.isabs(ref) or ref.startswith("~"):
        p = safety.real(ref)
        if not safety.in_approved(p, perms.folders):
            raise ActionError("That file is outside the folders I am allowed to use.")
        if safety.is_sensitive(p):
            raise ActionError("I do not open files that may contain secrets.")
        if not os.path.isfile(p):
            raise ActionError("I cannot find that file.")
        return p
    matches = search_files(perms, ref, limit=10)
    exact = [m for m in matches if os.path.basename(m).lower() == ref.lower()]
    if exact:
        return exact[0]
    if len(matches) == 1:
        return matches[0]
    if not matches:
        raise ActionError(f"I could not find a file matching '{ref}' in my approved folders.")
    names = "\n".join(f"- {os.path.basename(m)}" for m in matches[:8])
    raise ActionError(f"I found several files:\n{names}\nPlease say the full file name.")


def create_note(perms, title, text):
    if looks_secret(f"{title} {text}"):
        raise ActionError("I will not write passwords, keys or similar secrets into a file.")
    folder = safety.real(perms.notes_folder) if perms.notes_folder else ""
    if not folder or not safety.in_approved(folder, perms.folders):
        raise ActionError("My notes folder must be inside an approved folder. "
                          "Check notes_folder in config/computer_permissions.json.")
    os.makedirs(folder, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40] or "note"
    path = os.path.join(folder, f"{slug}-{time.strftime('%Y%m%d-%H%M%S')}.md")
    with open(path, "x", encoding="utf-8") as f:        # "x" never overwrites
        f.write(f"# {title.strip()}\n\n{text.strip()}\n")
    return path


# ---------- organise ----------
def resolve_folder(perms, name):
    n = name.strip().strip("\"'")
    if os.path.isabs(n) or n.startswith("~"):
        p = safety.real(n)
        if os.path.isdir(p) and safety.in_approved(p, perms.folders):
            return p
    for f in perms.folders:
        base = safety.real(f)
        if os.path.basename(base).lower() == n.lower() and os.path.isdir(base):
            return base
        sub = os.path.join(base, n)
        if os.path.isdir(sub) and safety.is_inside(sub, base):
            return safety.real(sub)
    listing = ", ".join(os.path.basename(safety.real(f)) for f in perms.folders) or "none"
    raise ActionError(f"'{n}' is not one of my approved folders. Approved folders: {listing}.")


def plan_organize(folder):
    home = safety.real("~")
    if folder == home or os.path.dirname(folder) == folder:
        raise ActionError("I will not reorganise your whole home folder or a drive.")
    moves = []
    for entry in sorted(os.scandir(folder), key=lambda e: e.name.lower()):
        if not entry.is_file(follow_symlinks=False) or entry.name.startswith("."):
            continue
        if safety.is_sensitive(entry.path):
            continue
        cat = CATEGORIES.get(os.path.splitext(entry.name)[1].lower())
        if cat:
            moves.append((entry.path, os.path.join(folder, cat, entry.name)))
        if len(moves) >= MAX_MOVES:
            break
    return moves


def _unique(path):
    if not os.path.exists(path):
        return path
    base, ext = os.path.splitext(path)
    i = 1
    while os.path.exists(f"{base} ({i}){ext}"):
        i += 1
    return f"{base} ({i}){ext}"


def run_organize(moves, log_path):
    done = []
    for src, dst in moves:
        try:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            dst = _unique(dst)
            shutil.move(src, dst)
            done.append([src, dst])
        except OSError:
            continue
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    with open(log_path, "w", encoding="utf-8") as f:
        json.dump({"moves": done}, f)
    return len(done)


def run_undo(log_path):
    if not os.path.isfile(log_path):
        raise ActionError("There is nothing to undo.")
    with open(log_path, encoding="utf-8") as f:
        moves = json.load(f)["moves"]
    restored = 0
    for src, dst in reversed(moves):
        if os.path.isfile(dst) and not os.path.exists(src):
            shutil.move(dst, src)
            restored += 1
            try:
                os.rmdir(os.path.dirname(dst))          # only removes empty folders
            except OSError:
                pass
    os.remove(log_path)
    return restored


# ---------- scripts ----------
def run_script(path):
    if not path.lower().endswith(".py") or not os.path.isfile(path):
        raise ActionError("That script is missing or is not a .py file.")
    try:
        r = subprocess.run([sys.executable, path], capture_output=True, text=True,
                           timeout=SCRIPT_TIMEOUT, cwd=os.path.dirname(path),
                           stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise ActionError(f"The script took longer than {SCRIPT_TIMEOUT} seconds, so I stopped it.")
    out = (r.stdout + ("\n" + r.stderr if r.stderr.strip() else "")).strip()
    return r.returncode, (out[:1500] + ("…" if len(out) > 1500 else ""))
