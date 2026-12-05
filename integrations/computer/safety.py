"""Path safety: nothing outside approved folders, and no secret-looking files."""
import os
import re

SENSITIVE = re.compile(
    r"^(?:\.env(?:\..*)?|id_rsa.*|id_ed25519.*|.*\.(?:pem|key|pfx|p12|kdbx|ppk)|"
    r".*password.*|.*credential.*|.*secret.*|jarvis\.db|known_hosts|authorized_keys)$",
    re.IGNORECASE)
SKIP_DIRS = {"venv", ".venv", "node_modules", ".git", "__pycache__", "appdata",
             "$recycle.bin", "system volume information", "windows",
             "program files", "program files (x86)"}


def real(path):
    return os.path.realpath(os.path.expanduser(path))


def is_inside(path, folder):
    try:
        base = real(folder)
        return os.path.commonpath([real(path), base]) == base
    except ValueError:                       # different drives
        return False


def in_approved(path, folders):
    return any(is_inside(path, f) for f in folders)


def is_sensitive(path):
    parts = [p.lower() for p in real(path).replace("\\", "/").split("/") if p]
    if any(p in SKIP_DIRS for p in parts[:-1]):
        return True
    return bool(SENSITIVE.match(os.path.basename(path)))
