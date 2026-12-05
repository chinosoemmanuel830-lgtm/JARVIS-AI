"""Blocks secrets (passwords, API keys, card numbers...) from being stored."""
import re

_WORDS = re.compile(
    r"(?<![a-z])(?:password|passcode|passphrase|api[\s_-]?key|secret[\s_-]?key|"
    r"private[\s_-]?key|access[\s_-]?token|auth(?:orization)?[\s_-]?token|bearer|"
    r"cvv|cvc|pin\s+(?:code|number)|my\s+pin|ssn|social\s+security|credit\s+card|"
    r"card\s+number|bank\s+account|account\s+number|seed\s+phrase|recovery\s+phrase)",
    re.IGNORECASE,
)
_CARD = re.compile(r"(?:\d[ -]?){13,19}")
_PREFIX = re.compile(r"(?:sk-|ghp_|github_pat_|xox[bap]-|AKIA|eyJ)[A-Za-z0-9_\-]{8,}")
_LONG = re.compile(r"[A-Za-z0-9_\-]{24,}")


def looks_secret(text):
    """Return a short reason if the text looks like it contains a secret, else None."""
    if _WORDS.search(text):
        return "it mentions a password, key, PIN or similar"
    if _CARD.search(text):
        return "it contains a long number that could be a card or account number"
    if _PREFIX.search(text):
        return "it contains something that looks like an API key"
    for word in _LONG.findall(text):
        if re.search(r"[A-Za-z]", word) and re.search(r"\d", word):
            return "it contains a long code that could be a secret key"
    return None
