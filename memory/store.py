"""SQLite memory: saved notes, conversation history and privacy settings."""
import os
import re
import sqlite3
import threading
import time

from memory.safety import looks_secret

CATEGORIES = ("preference", "project", "fact", "instruction", "other")
MAX_TEXT = 500
MAX_MEMORIES = 500
STOP = {"the", "and", "for", "are", "but", "not", "you", "your", "with", "this", "that",
        "have", "has", "was", "were", "what", "when", "where", "who", "how", "can", "could",
        "would", "should", "about", "from", "they", "them", "then", "than", "there",
        "his", "her", "its", "our", "out", "all", "any", "get", "got", "does", "did",
        "tell", "please", "jarvis"}
DEFAULTS = {"save_history": "1", "allow_commands": "1", "allow_computer": "1", "camera_cloud": "0"}


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def tokens(text):
    return {w for w in re.findall(r"[a-z0-9']+", text.lower()) if len(w) > 2 and w not in STOP}


class MemoryStore:
    def __init__(self, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.lock = threading.Lock()
        with self.lock:
            self.db.executescript("""
                CREATE TABLE IF NOT EXISTS memories(
                    id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'other',
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS messages(
                    id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL,
                    role TEXT NOT NULL, content TEXT NOT NULL,
                    source TEXT NOT NULL DEFAULT 'text', ts TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
            """)
            self.db.commit()

    # ---------- settings ----------
    def get_setting(self, key, default=None):
        with self.lock:
            row = self.db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        value = row["value"] if row else DEFAULTS.get(key, default)
        return value == "1" if key in DEFAULTS else value

    def set_setting(self, key, value):
        if key not in DEFAULTS:
            raise ValueError("Unknown setting.")
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",
                            (key, "1" if value else "0"))
            self.db.commit()

    # ---------- memories ----------
    @staticmethod
    def _check(text, category):
        text = " ".join((text or "").split())
        if not text:
            return None, None, ("invalid", "The memory is empty.")
        if len(text) > MAX_TEXT:
            return None, None, ("invalid", f"Too long (max {MAX_TEXT} characters).")
        category = category if category in CATEGORIES else "other"
        reason = looks_secret(text)
        if reason:
            return None, None, ("rejected",
                                f"Not saved: {reason}. I never store secrets in memory.")
        return text, category, None

    def add_memory(self, text, category="other"):
        """Returns (status, info). status: saved | duplicate | rejected | invalid."""
        text, category, err = self._check(text, category)
        if err:
            return err
        with self.lock:
            dup = self.db.execute("SELECT id FROM memories WHERE lower(text)=lower(?)",
                                  (text,)).fetchone()
            if dup:
                return "duplicate", "I already have that saved."
            if self.db.execute("SELECT COUNT(*) FROM memories").fetchone()[0] >= MAX_MEMORIES:
                return "invalid", "Memory is full. Delete some memories first."
            now = _now()
            cur = self.db.execute(
                "INSERT INTO memories(text,category,created_at,updated_at) VALUES(?,?,?,?)",
                (text, category, now, now))
            self.db.commit()
            return "saved", cur.lastrowid

    def update_memory(self, mem_id, text, category=None):
        text, category, err = self._check(text, category)
        if err:
            return err
        with self.lock:
            cur = self.db.execute(
                "UPDATE memories SET text=?, category=?, updated_at=? WHERE id=?",
                (text, category, _now(), mem_id))
            self.db.commit()
        return ("saved", mem_id) if cur.rowcount else ("invalid", "Memory not found.")

    def delete_memory(self, mem_id):
        with self.lock:
            cur = self.db.execute("DELETE FROM memories WHERE id=?", (mem_id,))
            self.db.commit()
        return cur.rowcount > 0

    def delete_all_memories(self):
        with self.lock:
            self.db.execute("DELETE FROM memories")
            self.db.commit()

    def list_memories(self):
        with self.lock:
            rows = self.db.execute("SELECT * FROM memories ORDER BY updated_at DESC, id DESC").fetchall()
        return [dict(r) for r in rows]

    def count(self):
        with self.lock:
            return self.db.execute("SELECT COUNT(*) FROM memories").fetchone()[0]

    def search_memories(self, query, limit=20):
        q = tokens(query)
        scored = []
        for m in self.list_memories():
            hit = len(q & tokens(m["text"]))
            if hit:
                scored.append((hit, m))
        scored.sort(key=lambda p: -p[0])
        return [m for _, m in scored[:limit]]

    def relevant_memories(self, text, limit=8):
        """Notes to give the AI: everything if few, otherwise the best matches."""
        allm = self.list_memories()
        if len(allm) <= 12:
            return allm
        picked = self.search_memories(text, limit)
        for m in allm[:4]:                          # plus the newest few
            if m not in picked:
                picked.append(m)
        return picked

    # ---------- conversation history ----------
    def log_message(self, session_id, role, content, source="text"):
        if looks_secret(content):
            content = "[not saved: this message looked like it contained a secret]"
        with self.lock:
            self.db.execute(
                "INSERT INTO messages(session_id,role,content,source,ts) VALUES(?,?,?,?,?)",
                (session_id, role, content[:8000], source, _now()))
            self.db.commit()

    def list_sessions(self, limit=30):
        with self.lock:
            rows = self.db.execute(
                "SELECT session_id, MIN(ts) AS started, COUNT(*) AS n FROM messages "
                "GROUP BY session_id ORDER BY MIN(id) DESC LIMIT ?", (limit,)).fetchall()
            out = []
            for r in rows:
                first = self.db.execute(
                    "SELECT content FROM messages WHERE session_id=? AND role='user' "
                    "ORDER BY id LIMIT 1", (r["session_id"],)).fetchone()
                out.append({"session_id": r["session_id"], "started": r["started"],
                            "count": r["n"], "preview": (first["content"][:80] if first else "")})
        return out

    def get_session(self, session_id):
        with self.lock:
            rows = self.db.execute(
                "SELECT role,content,source,ts FROM messages WHERE session_id=? ORDER BY id",
                (session_id,)).fetchall()
        return [dict(r) for r in rows]

    def search_messages(self, query, limit=20):
        words = sorted(tokens(query))[:5]
        if not words:
            return []
        where = " OR ".join("content LIKE ?" for _ in words)
        with self.lock:
            rows = self.db.execute(
                f"SELECT role,content,ts,session_id FROM messages WHERE {where} "
                "ORDER BY id DESC LIMIT 200", [f"%{w}%" for w in words]).fetchall()
        scored = []
        for r in rows:
            hit = len(set(words) & tokens(r["content"]))
            scored.append((hit, dict(r)))
        scored.sort(key=lambda p: -p[0])
        return [m for _, m in scored[:limit]]

    def clear_history(self):
        with self.lock:
            self.db.execute("DELETE FROM messages")
            self.db.commit()
