"""Small text helpers for voice (no audio libraries needed)."""
import re

SLEEP_PHRASES = {
    "goodbye", "good bye", "go to sleep", "stop listening",
    "that is all", "thats all", "that s all", "standby", "stand by",
}

# Words the speech model sometimes invents from silence or noise.
JUNK = {"", "you", "thank you", "thanks for watching", "bye", "the", "uh", "um"}


def normalize(text):
    """lowercase, remove punctuation, single spaces."""
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", text.lower()).split())


def wake_words(phrase):
    words = {normalize(phrase)}
    if normalize(phrase) == "jarvis":          # common mishearings
        words |= {"jarvas", "jarvus", "jarvis s"}
    return words


def extract_command(text, phrase):
    """Return (heard_wake_phrase, command_without_wake_phrase)."""
    heard = False
    cleaned = text
    for w in sorted(wake_words(phrase), key=len, reverse=True):
        pattern = r"\b(?:hey|hi|ok|okay)?\s*" + re.escape(w) + r"\b[\s,.!?:;-]*"
        new = re.sub(pattern, "", cleaned, flags=re.IGNORECASE)
        if new != cleaned:
            heard = True
            cleaned = new
    return heard, cleaned.strip()


def is_junk(text):
    return normalize(text) in JUNK


def is_sleep_command(text):
    return normalize(text) in SLEEP_PHRASES


def clean_for_speech(text):
    """Remove markdown symbols so they are not read aloud."""
    text = re.sub(r"```.*?```", " (code omitted) ", text, flags=re.DOTALL)
    text = re.sub(r"[*#`_>~|]", "", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


_BOUNDARY = re.compile(r"(?<=[.!?])[\"')\]]*\s+|\n+")
_CLAUSE = re.compile(r"(?<=[,;:])\s+")


class SentenceChunker:
    """Cuts streamed AI text into sentence-sized lines so JARVIS can start
    speaking before the whole reply has been written. Code blocks are skipped."""

    def __init__(self, min_first=20, min_next=60, max_len=220):
        self.min_first, self.min_next, self.max_len = min_first, min_next, max_len
        self.raw = ""          # text received, may still hold half a ``` marker
        self.buf = ""          # clean text waiting for a sentence end
        self.acc = ""          # finished sentences waiting to reach the minimum length
        self.in_code = False
        self.emitted = 0

    def _strip_code(self, final):
        text, kept = self.raw, ""
        while True:
            i = text.find("```")
            if i == -1:
                break
            if not self.in_code:
                kept += text[:i]
            text = text[i + 3:]
            self.in_code = not self.in_code
            if self.in_code:
                kept += " (code omitted) "
        hold = ""
        if not final:
            m = re.search(r"`{1,2}$", text)
            if m:
                hold, text = m.group(0), text[:m.start()]
        if not self.in_code:
            kept += text
        self.raw = hold
        self.buf += kept

    def _threshold(self):
        return self.min_first if self.emitted == 0 else self.min_next

    def _emit(self, out, text):
        text = text.strip()
        if text:
            out.append(text)
            self.emitted += 1

    def _cut(self, final):
        out = []
        while True:
            m = _BOUNDARY.search(self.buf)
            if self.emitted == 0 and not self.acc:      # speak the very first words early
                c = next((x for x in _CLAUSE.finditer(self.buf) if x.start() >= 30), None)
                if c and (not m or c.start() < m.start()):
                    m = c
            if m:
                part, self.buf = self.buf[:m.start()], self.buf[m.end():]
            elif len(self.buf) > self.max_len:          # very long run without punctuation
                cut = self.buf.rfind(" ", 0, self.max_len)
                cut = cut if cut > 0 else self.max_len
                part, self.buf = self.buf[:cut], self.buf[cut:]
            else:
                break
            self.acc = (self.acc + " " + part).strip()
            if len(self.acc) >= self._threshold():
                self._emit(out, self.acc)
                self.acc = ""
        if final:
            self._emit(out, (self.acc + " " + self.buf).strip())
            self.acc = self.buf = ""
        return out

    def feed(self, piece):
        """Give a new piece of text; returns a list of lines ready to speak."""
        self.raw += piece
        self._strip_code(final=False)
        return self._cut(final=False)

    def flush(self):
        """Call at the end; returns the last line to speak (or '')."""
        self._strip_code(final=True)
        out = self._cut(final=True)
        return " ".join(out)
