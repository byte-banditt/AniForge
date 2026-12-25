import json

import pytest

from aniforge import config
from aniforge.lab import voice_test
from aniforge.shared.formats import CATALOGUE


class FakeSarvam:
    def __init__(self):
        self.calls = []

    def speak(self, text, language, speaker, direction, strength, path, purpose):
        self.calls.append((language, speaker, direction))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"sound of " + path.stem.encode())
        return {"seconds": 1.0}

    def listen(self, path, language, purpose):
        self.calls.append(path.stem)
        return voice_test.SENTENCES[language], language


@pytest.fixture
def local(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "LOCAL", tmp_path)
    return tmp_path


def answers(path, manifest, listener, clips, heard=None, **more):
    data = {"test": manifest["test"], "listener": listener, "answers": [{"clip": c["id"], "heard": heard or c["direction"]} for c in clips], **more}
    path.write_text(json.dumps(data))
    return path


def test_64_balanced_clips_and_16_in_the_pilot(local):
    clips = voice_test.load_manifest("flash")["clips"]
    assert len(clips) == len({c["id"] for c in clips}) == 64
    pilot = [(c["language"], c["direction"]) for c in clips if c["pilot"]]
    assert len(pilot) == len(set(pilot)) == 16
    assert len({(c["language"], c["speaker"], c["direction"], c["take"]) for c in clips}) == 64


def test_make_can_be_repeated_without_paying_twice(local):
    sarvam = FakeSarvam()
    voice_test.make("flash", True, sarvam)
    assert len(sarvam.calls) == 16
    voice_test.make("flash", True, sarvam)
    assert len(sarvam.calls) == 16
    voice_test.make("flash", False, sarvam)
    assert len(sarvam.calls) == 64


def test_page_gives_nothing_away(local):
    manifest = voice_test.make("flash", False, FakeSarvam())
    page, count = voice_test.make_page("flash", "hi-IN")
    text = page.read_text(encoding="utf-8")
    data = json.loads(text.split("const data = ")[1].split(";\n")[0])
    assert count == 32 and set(data["clips"][0]) == {"id", "audio"}
    assert not any(c["speaker"] in text for c in manifest["clips"])
    order = {c["id"]: c["direction"] for c in manifest["clips"]}
    assert [order[c["id"]] for c in data["clips"]] != sorted((order[c["id"]] for c in data["clips"]), key=list(CATALOGUE["directions"]).index)


def test_wrong_words_are_stored_and_reported(local):
    sarvam = FakeSarvam()
    manifest = voice_test.make("flash", True, sarvam)
    assert "in 0 of 0 checked clips" in voice_test.report(manifest, [])
    sarvam.calls.clear()
    voice_test.check("flash", sarvam)
    manifest = voice_test.check("flash", sarvam)
    assert len(sarvam.calls) == 16 and voice_test.report(manifest, []).count("in 8 of 8 checked clips") == 2
    clip = next(c for c in manifest["clips"] if c["language"] == "hi-IN" and c["made"])
    clip["words"] = "तुम वहाँ कैसे आए?"  # there, not here
    text = voice_test.report(manifest, [])
    assert "in 7 of 8 checked clips" in text and f"{clip['id']}: तुम वहाँ कैसे आए?" in text


def test_report_only_counts_real_answers(local, tmp_path):
    manifest = voice_test.make("flash", True, FakeSarvam())
    hindi = [c for c in manifest["clips"] if c["language"] == "hi-IN" and c["made"]]
    empty = voice_test.report(manifest, [])
    assert empty.count("No answers yet") == 2 and "%)" not in empty
    one = answers(tmp_path / "a.json", manifest, "one", hindi)
    two = answers(tmp_path / "b.json", manifest, "two", hindi[:4], heard="neutral")
    text = voice_test.report(manifest, [one, two, one, answers(tmp_path / "c.json", {"test": "other"}, "x", hindi)])
    right = 8 + sum(c["direction"] == "neutral" for c in hindi[:4])
    assert f"Recognised: {right} of 12" in text and "Listeners: 2. Answers: 12." in text
    assert "same listener answered the same clip twice: 8" in text and "from a different test: 1" in text
    assert "No answers yet" in text  # Marathi has none


def test_auditions_are_paid_for_once_and_shown(tmp_path):
    from aniforge.app.window import SAMPLES
    from aniforge.lab import audition
    from aniforge.sarvam.voices import Flash

    class Sarvam:
        voice, purposes = Flash(), []

        def speak(self, text, language, speaker, direction, sound, strength, path, purpose):
            self.purposes.append(purpose)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes((SAMPLES / "sample_project/audio/line_04_test_tone.wav").read_bytes())
            return {"model": self.voice.name, "speaker": speaker, "seconds": 1.9, "settings": {}}

        def listen(self, path, language, purpose):
            return "<b>", language

    sarvam = Sarvam()
    film, takes = audition.make(tmp_path, sarvam)
    assert len(takes) == 12 and len({(t["take"]["speaker"], t["line"]) for t in takes}) == 12
    audition.make(tmp_path, sarvam)
    assert sarvam.purposes == ["app"] * 12
    text = audition.page(tmp_path, film, takes).read_text(encoding="utf-8")
    assert text.count("<audio") == 12 and all((tmp_path / t["take"]["file"]).exists() for t in takes) and "<b>" not in text
