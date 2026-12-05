"""Loads the .env file safely and explains problems in plain words."""
import os
import re

from dotenv import load_dotenv

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_PATH = os.path.join(PROJECT_ROOT, ".env")
_GOOD_LINE = re.compile(r"^\s*(?:#.*)?$|^\s*(?:export\s+)?[A-Za-z_][A-Za-z0-9_.\-]*\s*=.*$")
SECRET_NAME = re.compile(r"KEY|TOKEN|SECRET|PASSWORD", re.IGNORECASE)


def detect_encoding(raw):
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return "utf-16"                       # PowerShell's >> often saves like this
    return "utf-8-sig"


def load_env():
    """Read .env (also when it was saved as UTF-16). Safe to call many times."""
    if os.path.isfile(ENV_PATH):
        with open(ENV_PATH, "rb") as f:
            enc = detect_encoding(f.read())
        load_dotenv(ENV_PATH, encoding=enc)


def read_lines():
    if not os.path.isfile(ENV_PATH):
        return None
    with open(ENV_PATH, "rb") as f:
        raw = f.read()
    return raw.decode(detect_encoding(raw), errors="replace").splitlines(), detect_encoding(raw)


def _explain(raw):
    """Why python-dotenv rejects this line (no secret values are shown)."""
    line = (raw.strip().splitlines() or [""])[0].strip()      # look at that one line only
    if line.startswith("="):
        return "the line starts with = and has no name before it"
    value = line.split("=", 1)[1].strip() if "=" in line else ""
    if value[:1] in ("'", '"'):
        quote = value[0]
        end = value.find(quote, 1)
        if end == -1:
            return (f"it opens a {quote} quote that is never closed on the same line "
                    "(this can also swallow the lines after it)")
        rest = value[end + 1:].strip()
        if rest and not rest.startswith("#"):
            return "there is extra text after the closing quote"
    return "the line is not valid"


def _label(raw):
    line = (raw.strip().splitlines() or [""])[0].strip()
    return (line.split("=", 1)[0].strip()[:30] + "=…") if "=" in line else (line[:4] + "…")


def problems():
    """Plain-English list of things wrong with the .env file (never shows secret values)."""
    got = read_lines()
    if got is None:
        return ["There is no .env file in the jarvis folder. Copy .env.example to .env."]
    lines, enc = got
    out, flagged = [], set()
    if enc == "utf-16":
        out.append("The file was saved as UTF-16. JARVIS can still read it, but re-save it as "
                   "UTF-8 (in VS Code: click UTF-16 at the bottom right > Save with Encoding > UTF-8).")
    # 1) exactly what python-dotenv itself rejects
    try:
        import io
        from dotenv.parser import parse_stream
        for b in parse_stream(io.StringIO("\n".join(lines) + "\n")):
            if b.error:
                n = b.original.line
                flagged.add(n)
                out.append(f"Line {n} ({_label(b.original.string)}): {_explain(b.original.string)}. "
                           "Fix it, or put a # at the start to turn it into a comment.")
    except Exception:
        pass
    # 2) lines that are not NAME=value at all
    for n, line in enumerate(lines, 1):
        if n not in flagged and not _GOOD_LINE.match(line):
            out.append(f"Line {n} is not in the form NAME=value (it starts with “{line.strip()[:4]}…”). "
                       "Delete it, or put a # at the start to make it a comment.")
    return out


def summary():
    """Numbered view of the file with secret-looking values hidden."""
    got = read_lines()
    if got is None:
        return ["(no .env file)"]
    shown = []
    for n, line in enumerate(got[0], 1):
        if line.strip() and not _GOOD_LINE.match(line):
            shown.append(f"{n:>3}: {line.strip()[:4]}…  (hidden: not a NAME=value line)")
            continue
        name, sep, value = line.partition("=")
        if sep and (SECRET_NAME.search(name) or re.search(r"[A-Za-z0-9_\-]{24,}", value)) and value.strip():
            line = name + "=(hidden)"
        shown.append(f"{n:>3}: {line}")
    return shown
