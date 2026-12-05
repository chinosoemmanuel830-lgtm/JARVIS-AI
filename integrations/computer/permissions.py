"""The list of things JARVIS is allowed to do on this computer.
Stored in config/computer_permissions.json and re-read on every command."""
import json
import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CONFIG_PATH = os.path.join(PROJECT_ROOT, "config", "computer_permissions.json")

HELP = ("Edit this file to choose what JARVIS may do. It is re-read on every command, so "
        "no restart is needed. Only things listed here can be opened, read or run. "
        "In paths use forward slashes, for example C:/Users/YOU/Downloads")


class ConfigError(Exception):
    pass


def default_config():
    files = os.path.join(os.path.expanduser("~"), "Documents", "JarvisFiles")
    apps = {}
    if sys.platform.startswith("win"):
        apps = {"notepad": "notepad.exe", "calculator": "calc.exe", "paint": "mspaint.exe",
                "file explorer": "explorer.exe", "task manager": "taskmgr.exe"}
    return {
        "_help": HELP,
        "approved_folders": [files],
        "notes_folder": os.path.join(files, "Notes"),
        "approved_apps": apps,
        "approved_websites": ["google.com", "wikipedia.org", "youtube.com", "github.com",
                              "ollama.com", "python.org"],
        "approved_scripts": {},
        "allow_start_menu_apps": False,
        "_note_start_menu_apps": "Set allow_start_menu_apps to true to let JARVIS open any "
                                 "program that has a Start Menu shortcut (Windows only).",
    }


class Permissions:
    def __init__(self, data):
        self.folders = [os.path.abspath(os.path.expanduser(str(f)))
                        for f in data.get("approved_folders", [])]
        notes = data.get("notes_folder") or (os.path.join(self.folders[0], "Notes") if self.folders else "")
        self.notes_folder = os.path.abspath(os.path.expanduser(notes)) if notes else ""
        self.apps = {}
        for name, cmd in (data.get("approved_apps") or {}).items():
            parts = [cmd] if isinstance(cmd, str) else list(cmd)
            if parts and all(isinstance(p, str) for p in parts):
                self.apps[str(name).lower().strip()] = parts
        self.start_menu = bool(data.get("allow_start_menu_apps", False))
        self.websites = [str(w).lower().strip() for w in data.get("approved_websites", [])]
        self.scripts = {str(k).lower().strip(): os.path.abspath(os.path.expanduser(str(v)))
                        for k, v in (data.get("approved_scripts") or {}).items()}


def load(path=CONFIG_PATH):
    if not os.path.isfile(path):
        data = default_config()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        for folder in data["approved_folders"] + [data["notes_folder"]]:
            os.makedirs(folder, exist_ok=True)
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("the file must contain one JSON object")
        return Permissions(data)
    except (OSError, ValueError, TypeError, AttributeError) as e:
        raise ConfigError(f"I cannot read config/computer_permissions.json ({e}). "
                          "Check it for typos such as a missing comma or a single backslash.")
