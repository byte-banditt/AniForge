"""Checks that the spoken words match the written line."""

import unicodedata
from difflib import SequenceMatcher

_NUKTA = "\u093c"


def words(text):
    """Words without punctuation, in one spelling. ख़ and ख count as the same letter."""
    text = unicodedata.normalize("NFD", text).replace(_NUKTA, "").replace("\u0901", "\u0902")
    text = unicodedata.normalize("NFC", text).casefold()
    kept = "".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in text)
    return kept.split()


def compare(written, heard):
    """{"score": 0 to 1, "missing": [...], "extra": [...], "ok": bool}

    The score compares letters with the spaces removed, because a listener model may
    split or join words without anything being wrong with the voice.
    """
    want, got = words(written), words(heard)
    letters = SequenceMatcher(None, "".join(want), "".join(got), autojunk=False)
    score = letters.ratio() if want or got else 1.0
    # A whole short word can vanish without moving the score much, and नहीं changes everything.
    word_lost = any(kind != "equal" and abs((b - a) - (d - c)) >= 3 for kind, a, b, c, d in letters.get_opcodes())
    missing, extra = [], []
    for kind, a, b, c, d in SequenceMatcher(None, want, got, autojunk=False).get_opcodes():
        if kind != "equal":
            missing += want[a:b]
            extra += got[c:d]
    return {"score": round(score, 3), "missing": missing, "extra": extra, "ok": score >= 0.85 and not word_lost}
