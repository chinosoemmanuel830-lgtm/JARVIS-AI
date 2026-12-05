"""Stage 2 test: checks that JARVIS remembers earlier messages."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ai_brain.brain import Jarvis, BrainError

try:
    jarvis = Jarvis()
    print(f"Mode: {jarvis.mode} | Model: {jarvis.model}")

    print("\nTest 1: basic reply")
    r1 = jarvis.ask_full("My name is Sam and my favourite colour is green. Just say OK.")
    print("JARVIS:", r1)

    print("\nTest 2: memory of earlier message")
    r2 = jarvis.ask_full("What is my name and favourite colour?")
    print("JARVIS:", r2)
    memory_ok = "sam" in r2.lower() and "green" in r2.lower()
    print("Memory test:", "PASS" if memory_ok else "FAIL")

    print("\nTest 3: reset clears memory")
    jarvis.reset()
    print("History length after reset:", len(jarvis.history), "(should be 0)")

    print("\nSUCCESS: Stage 2 brain works." if memory_ok and not jarvis.history
          else "\nSome tests failed - read the output above.")
except BrainError as e:
    print("FAILED (friendly error):", e)
except Exception as e:
    print("FAILED:", type(e).__name__, "-", e)
