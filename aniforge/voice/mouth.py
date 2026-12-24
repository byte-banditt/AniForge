"""Mouth shapes from a voice clip and its written line.

Loudness opens and closes the mouth. The vowels in the written line choose the shape.
Works for every Indic script in Unicode's ISCII-based blocks, because they share one layout.
"""

import unicodedata
import wave

import numpy as np

from ..shared.formats import FPS

SHAPES = ("aa", "ih", "ou", "ee", "oh")
CLOSED = "closed"

# Offsets inside each 128-character Indic block (Devanagari starts at U+0900).
_VOWELS = {
    "aa": (0x06, 0x3E, 0x11, 0x49, 0x12, 0x4A), "ih": (0x07, 0x08, 0x3F, 0x40), "ou": (0x09, 0x0A, 0x41, 0x42),
    "ee": (0x0E, 0x0F, 0x10, 0x46, 0x47, 0x48, 0x0D, 0x45), "oh": (0x13, 0x14, 0x4B, 0x4C),
}
_SHAPE_AT = {offset: shape for shape, offsets in _VOWELS.items() for offset in offsets}
_SIGNS = range(0x3E, 0x4D)
_HALANT, _NUKTA, _SHORT_A = 0x4D, 0x3C, 0x05
_CONSONANTS = [*range(0x15, 0x3A), *range(0x58, 0x60)]
_LIPS = range(0x2A, 0x2F)  # प फ ब भ म
_LATIN = {"a": "aa", "e": "ee", "i": "ih", "o": "oh", "u": "ou"}


def _offset(char):
    return (ord(char) - 0x0900) % 0x80 if 0x0900 <= ord(char) <= 0x0D7F else None


def visemes(text):
    """[(shape, opening)] in speaking order. The opening is 0 to 1."""
    found = []
    text = unicodedata.normalize("NFC", text)
    for position, char in enumerate(text):
        offset = _offset(char)
        if offset is None:
            low = char.lower()
            if low in _LATIN:
                found.append((_LATIN[low], 1.0))
            elif low in "pbm":
                found.append((CLOSED, 0.0))
        elif offset in _CONSONANTS:
            if offset in _LIPS:
                found.append((CLOSED, 0.0))
            following = [o for o in map(_offset, text[position + 1:position + 3]) if o != _NUKTA]
            after = following[0] if following else None
            # A consonant with no sign and no halant carries a short "a". Hindi and Marathi drop it at the end of a word.
            ends_word = position + 1 >= len(text) or not (text[position + 1].isalpha() or unicodedata.category(text[position + 1])[0] == "M")
            if after != _HALANT and after not in _SIGNS and not ends_word:
                found.append(("aa", 1 / 3))
        elif offset == _SHORT_A:
            found.append(("aa", 1 / 3))
        elif offset in _SHAPE_AT:
            found.append((_SHAPE_AT[offset], 1.0))
    return found


def loudness(path, fps=FPS):
    """One value from 0 to 1 per film frame, relative to the loudest part of the clip."""
    with wave.open(str(path), "rb") as audio:
        if audio.getsampwidth() != 2:
            raise ValueError("Only 16-bit WAV files are supported.")
        rate, channels = audio.getframerate(), audio.getnchannels()
        samples = np.frombuffer(audio.readframes(audio.getnframes()), dtype="<i2").astype(np.float64)
    samples = samples.reshape(-1, channels).mean(axis=1) / 32768
    count = max(1, int(np.ceil(len(samples) * fps / rate)))
    edges = np.linspace(0, count * rate / fps, count + 1).astype(int)
    level = np.array([np.sqrt(np.mean(samples[a:b] ** 2)) if len(samples[a:b]) else 0.0 for a, b in zip(edges, edges[1:])])
    top = np.percentile(level, 95) if level.any() else 0.0
    # Below about -60 dB of full scale the clip is silence, not quiet speech.
    return np.clip(level / top, 0, 1) if top > 0.001 else np.zeros(count)


def mouth_track(path, text, fps=FPS):
    level = loudness(path, fps)
    speaking = np.flatnonzero(level > 0.12)
    tracks = {shape: np.zeros(len(level)) for shape in SHAPES}
    sounds = visemes(text)
    if len(speaking) and sounds:
        # Closed lips take less time than a vowel, and a short "a" less than a long one.
        weight = np.array([0.5 if shape == CLOSED else 0.6 if size < 1 else 1.0 for shape, size in sounds])
        ends = np.cumsum(weight) / weight.sum() * len(speaking)
        for slot, frame in enumerate(speaking):
            shape, size = sounds[min(int(np.searchsorted(ends, slot + 0.5)), len(sounds) - 1)]
            if shape != CLOSED:
                tracks[shape][frame] = size * level[frame] ** 0.6
        starts = np.concatenate([[0], ends[:-1]])
        for (shape, _), start in zip(sounds, starts):
            if shape == CLOSED:  # lips stay shut for at least 2 frames, or the closing is invisible
                first = speaking[min(int(start), len(speaking) - 1)]
                for track in tracks.values():
                    track[first:first + 2] = 0
    return {"fps": fps, "shapes": {shape: [round(float(v), 3) for v in track] for shape, track in tracks.items()}}
