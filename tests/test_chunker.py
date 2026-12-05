"""Tests the code that lets JARVIS start speaking early.  Run:  python tests\\test_chunker.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from voice.text_utils import SentenceChunker

passed = failed = 0


def check(name, ok):
    global passed, failed
    passed, failed = (passed + 1, failed) if ok else (passed, failed + 1)
    print("PASS " if ok else "FAIL ", name)


def run(pieces):
    c = SentenceChunker()
    out = []
    for p in pieces:
        out += c.feed(p)
    tail = c.flush()
    return out + ([tail] if tail else [])


text = ("Hello there! I am Jarvis, your assistant. Battery power is stored as chemical energy. "
        "It converts to electricity when needed. The value 3.5 volts is common.")
a = run(list(text))
check("same result whether streamed letter by letter or at once", a == run([text]))
check("first line is ready after the first sentence", a[0] == "Hello there! I am Jarvis, your assistant.")
check("no text is lost", " ".join(a) == text)
check("3.5 is not split", any("3.5 volts" in x for x in a))
check("code blocks are not read aloud",
      run(["Here:\n```python\nprint(1)\n```\nDone now."]) == ["Here:  (code omitted)", "Done now."])
check("long text without punctuation is still cut", all(len(x) < 260 for x in run(["word " * 100])))
check("empty text gives nothing", run(["  ", "\n"]) == [])
early = run(list("Well, that is a really interesting question to think about, and here is why it matters. Then more.")) 
check("a long first sentence starts at its first comma", early[0].endswith("to think about,"))
check("short opening is not cut at a comma", run(list("Yes, I can help with that today. More."))[0].startswith("Yes, I can help"))
print(f"\n{passed} passed, {failed} failed")
print("SUCCESS" if failed == 0 else "Some tests failed")
