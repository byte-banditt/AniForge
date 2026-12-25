"""One new version of one spoken line: voice, word check and mouth."""

import uuid

from ..config import write_json
from ..sarvam.director import cast_voice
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
    saved = character.get("cast", {})
    if saved.get("key") == casting_key(character, sarvam.voice.name) and saved.get("speaker") in choices:
        return saved["speaker"]
    if not choices:
        raise ValueError(f"There is no voice for {character['name']}'s language yet.")
    body = (character.get("source") or {}).get("parts", {}).get("body")
    return next((voice for voice in choices if body and sarvam.voice.bodies.get(voice) == body), choices[0])


def casting_key(character, model):
    return digest([model, character["language"], character.get("description", ""), character.get("voice_brief", "")])


def make_take(sarvam, folder, project, line_id, casts=None):
    line = next(l for l in project["lines"] if l["id"] == line_id)
    character = next(c for c in project["characters"] if c["id"] == line["who"])
    strength = next((shot.get("strength", 0.6) for shot in project["shots"] if shot.get("line") == line_id), 0.6)
    purpose = "film" if project.get("main_film") else "app"
    take_id = uuid.uuid4().hex[:8]
    name = f"audio/{line_id}_{take_id}.wav"
    model = sarvam.voice.name
    casts = {} if casts is None else casts
    key = casting_key(character, model)
    chosen = character.get("voices", {}).get(model)
    saved = character.get("cast") or {}
    options = sarvam.voice.voices.get(character["language"], [])
    if chosen in options:
        cast = {"speaker": chosen, "pitch": 0, "pace": 1}
    elif saved.get("key") == key and saved.get("speaker") in options:
        cast = saved
    elif character["id"] in casts:
        cast = casts[character["id"]]
    else:
        taken = [c["cast"]["speaker"] for c in project["characters"] if c.get("cast") and c != character]
        cast = cast_voice(sarvam, character, taken + [c["speaker"] for c in casts.values()])
    casts[character["id"]] = cast
    used = sarvam.speak(line["text"], character["language"], cast["speaker"], line["direction"], line["sound"],
                        strength, folder / name, purpose, **({"performance": cast} if chosen not in options else {}))
    used["cast"] = {**cast, "key": key}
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
