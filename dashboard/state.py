"""Shared, thread-safe state that the dashboard displays."""
import itertools
import threading
import time


class State:
    def __init__(self):
        self.lock = threading.Lock()
        self._ids = itertools.count(1)
        self.messages = []
        self.notifications = []
        self.thinking = False
        self.voice_phase = "off"   # off, loading, calibrating, standby, listening
        self.heard = ""

    def add_message(self, role, text="", source="text"):
        with self.lock:
            m = {"id": next(self._ids), "role": role, "text": text, "source": source,
                 "time": time.strftime("%H:%M:%S"), "done": role == "user"}
            self.messages.append(m)
            del self.messages[:-200]
            return m

    def append_text(self, msg, piece):
        with self.lock:
            msg["text"] += piece

    def set_text(self, msg, text):
        with self.lock:
            msg["text"] = text

    def finish(self, msg):
        with self.lock:
            msg["done"] = True

    def clear_messages(self):
        with self.lock:
            self.messages.clear()

    def notify(self, level, text):
        with self.lock:
            self.notifications.append({"id": next(self._ids), "level": level,
                                       "text": text, "time": time.strftime("%H:%M:%S")})
            del self.notifications[:-50]

    def copy_lists(self):
        with self.lock:
            return [dict(m) for m in self.messages], [dict(n) for n in self.notifications]
