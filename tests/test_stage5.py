"""Stage 5 tests for memory. Run:  python tests\\test_stage5.py
Uses a temporary database, so your real memories are never touched."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from memory.safety import looks_secret
from memory.store import MemoryStore
from memory import commands

passed = failed = 0


def check(name, condition):
    global passed, failed
    if condition:
        passed += 1
        print("PASS ", name)
    else:
        failed += 1
        print("FAIL ", name)


store = MemoryStore(os.path.join(tempfile.mkdtemp(), "test.db"))

# saving and duplicates
s, mem_id = store.add_memory("My favourite colour is green", "preference")
check("save a memory", s == "saved")
check("duplicate is detected", store.add_memory("my favourite colour is GREEN")[0] == "duplicate")
check("empty is rejected", store.add_memory("   ")[0] == "invalid")

# secrets are refused
for bad in ["my password is hunter2", "api key: sk-abcdefghijklmnop1234",
            "card 4111 1111 1111 1111", "token a8f3k2j9d0s7a6h5g4f3d2s1a0z9x8c7"]:
    check(f"secret refused: {bad[:22]}", store.add_memory(bad)[0] == "rejected")
check("normal text not flagged", looks_secret("I work on a robot called Atlas") is None)

# search, update, delete
store.add_memory("I am building a robot called Atlas", "project")
check("search finds robot note", any("Atlas" in m["text"] for m in store.search_memories("robot")))
check("update works", store.update_memory(mem_id, "My favourite colour is blue", "preference")[0] == "saved")
check("update is visible", any("blue" in m["text"] for m in store.list_memories()))
check("update blocks secrets", store.update_memory(mem_id, "my password is abc")[0] == "rejected")
check("delete works", store.delete_memory(mem_id) and store.count() == 1)

# voice/text commands
check("remember command", "Noted" in commands.handle("Remember that I prefer short answers", store))
check("note saved by command", any("short answers" in m["text"] for m in store.list_memories()))
check("secret command refused", "Not saved" in commands.handle("remember that my password is abc123", store))
check("list command", "remember" in commands.handle("what do you remember about me", store).lower())
check("forget is not done by voice", "dashboard" in commands.handle("forget everything", store))
check("normal chat not intercepted", commands.handle("What is the capital of France?", store) is None)
check("'remember when' not intercepted", commands.handle("Remember when we talked", store) is None)

# relevance
for i in range(15):
    store.add_memory(f"Filler fact number {i} about topic{i}")
store.add_memory("My dog is called Biscuit", "fact")
rel = [m["text"] for m in store.relevant_memories("what is my dog called")]
check("relevant memory is chosen from many", any("Biscuit" in t for t in rel))

# history
store.log_message("s1", "user", "Tell me about volcanoes", "text")
store.log_message("s1", "assistant", "Volcanoes are openings in the crust.", "text")
store.log_message("s1", "user", "my password is hunter2", "text")
check("sessions listed", store.list_sessions()[0]["count"] == 3)
check("session readable", len(store.get_session("s1")) == 3)
check("secret not stored in history", all("hunter2" not in m["content"] for m in store.get_session("s1")))
check("history search", len(store.search_messages("volcanoes")) >= 1)

# settings and clearing
check("default settings on", store.get_setting("save_history") and store.get_setting("allow_commands"))
store.set_setting("save_history", False)
check("setting can be turned off", store.get_setting("save_history") is False)
store.clear_history()
check("clear history", store.list_sessions() == [])
store.delete_all_memories()
check("delete all memories", store.count() == 0)

print(f"\n{passed} passed, {failed} failed")
print("SUCCESS: Stage 5 memory logic works." if failed == 0 else "Some tests failed - read above.")
