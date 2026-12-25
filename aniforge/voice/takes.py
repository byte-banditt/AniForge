"""One new version of one spoken line: voice, word check and mouth."""

import uuid

from ..config import write_json
from ..shared.job import digest
from .mouth import mouth_track
from .words import compare

MAX_TAKES = 3


def voice_for(sarvam, character):
    """The character's own voice for the current voice model. The first one that fits the language and the body is the default."""
    choices = sarvam.voice.voices.get(character["language"], [])
    chosen = character.get("voices", {}).get(sarvam.voice.name)
    if chosen in choices:
        return chosen
    if not choices:
        raise ValueError(f"There is no voice for {character['name']}'s language yet.")
    body = (character.get("source") or {}).get("parts", {}).get("body")
    return next((voice for voice in choices if sarvam.voice.bodies.get(voice) == body), choices[0])


def make_take(sarvam, folder, project, line_id):
    line = next(l for l in project["lines"] if l["id"] == line_id)
    character = next(c for c in project["characters"] if c["id"] == line["who"])
    strength = next((shot.get("strength", 0.6) for shot in project["shots"] if shot.get("line") == line_id), 0.6)
    purpose = "film" if project.get("main_film") else "app"
    take_id = uuid.uuid4().hex[:8]
    name = f"audio/{line_id}_{take_id}.wav"
    used = sarvam.speak(line["text"], character["language"], voice_for(sarvam, character), line["direction"], line["sound"],
                        strength, folder / name, purpose)
    # The voice is already paid for, so it is kept even if the word check cannot run.
    try:
        heard, _ = sarvam.listen(folder / name, character["language"], purpose=purpose)
        check = {"heard": heard, **compare(line["text"], heard)}
    except RuntimeError as error:
        check = {"heard": None, "ok": None, "problem": str(error)}
    mouth = f"mouth/{line_id}_{take_id}.json"
    write_json(folder / mouth, mouth_track(folder / name, line["text"]))
    return {"id": take_id, "file": name, "mouth": mouth, **used, "check": check, "said": said(line)}


def said(line):
    """What a take was made from. A take whose value differs belongs to older words or another direction."""
    return digest([line["text"], line["direction"], line["sound"], line["who"]])[:12]
