"""Spoken/typed memory commands, handled locally (not by the AI model)."""
import re

from memory.store import MemoryStore

_REMEMBER = re.compile(
    r"^\s*(?:please\s+)?(?:remember(?:\s+that|\s*:|\s+(?=(?:my|i|i'm|im|we|our)\b))"
    r"|(?:make|take)\s+a\s+note(?:\s+that|\s*:)?)\s*(.+?)\s*$",
    re.IGNORECASE | re.DOTALL)
_LIST = re.compile(
    r"^\s*(?:(?:what|tell me what)\s+(?:do\s+you|can\s+you)\s+remember(?:\s+about\s+me)?"
    r"|what\s+do\s+you\s+know\s+about\s+me|list\s+(?:my\s+)?(?:memories|notes))\s*[?.!]*\s*$",
    re.IGNORECASE)
_FORGET = re.compile(r"^\s*(?:please\s+)?forget\b", re.IGNORECASE)


def guess_category(text):
    t = text.lower()
    if re.search(r"\b(prefer|like|love|favou?rite|hate|dislike|enjoy)\b", t):
        return "preference"
    if re.search(r"\b(project|working on|building|developing)\b", t):
        return "project"
    if re.search(r"\b(always|never|whenever|when i say|from now on)\b", t):
        return "instruction"
    return "fact"


def handle(text, store: MemoryStore):
    """Return a reply string if text was a memory command, otherwise None."""
    m = _REMEMBER.match(text)
    if m:
        note = m.group(1).strip().rstrip(".")
        status, info = store.add_memory(note, guess_category(note))
        if status == "saved":
            return f"Noted. I will remember that {note}."
        return info
    if _LIST.match(text):
        items = store.list_memories()[:10]
        if not items:
            return "I have nothing saved yet. Say 'remember that' followed by a fact."
        listing = "; ".join(i["text"] for i in items)
        return f"I remember {len(items)} thing{'s' if len(items) != 1 else ''}: {listing}."
    if _FORGET.match(text):
        return ("For safety, I only delete memories from the Memory manager on the "
                "dashboard, so nothing is erased by mistake.")
    return None
