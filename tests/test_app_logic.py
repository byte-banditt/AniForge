import copy
import json
import struct
from pathlib import Path

import pytest

from aniforge.app import vrm
from aniforge.app.store import Store
from aniforge.sarvam.voices import Flash
from aniforge.shared import formats
from aniforge.voice.takes import make_take, said, voice_for

SHARED = Path(formats.__file__).parent
WAV = (SHARED / "sample_project/audio/line_04_test_tone.wav").read_bytes()


@pytest.fixture
def store(tmp_path):
    return Store.copy_of(SHARED / "sample_project", tmp_path)


def take(store, line_id, name, seconds=1.9):
    old = formats.chosen_take(store.line(line_id)) or store.line(line_id)["takes"][0]
    return {**old, "id": name, "seconds": seconds, "said": said(store.line(line_id))}


def test_sample_opens_without_a_key_and_the_original_stays(store, monkeypatch):
    before = (SHARED / "sample_project/project.json").read_bytes()
    assert store.problems() == [] and store.build("preview")["frames"] == 204
    store.change_shot("shot_03", camera="orbit")
    assert (SHARED / "sample_project/project.json").read_bytes() == before


def test_undo_and_redo_are_saved(store):
    first = copy.deepcopy(store.project)
    store.change_shot("shot_03", camera="orbit")
    assert not store.change_shot("shot_03", camera="orbit")  # nothing changed, nothing to undo
    store.undo()
    assert store.project == first == Store(store.folder).project and not store.can_undo
    store.redo()
    assert Store(store.folder).shot("shot_03")["camera"] == "orbit"


def test_retake_changes_one_shot_and_undo_brings_the_old_voice_back(store):
    keys = lambda: {s["id"]: s["key"] for s in store.build("final")["shots"]}
    before = keys()
    (store.folder / "mouth/new.json").write_text('{"fps": 24, "shapes": {}}')
    store.add_take("line_04", {**take(store, "line_04", "new"), "mouth": "mouth/new.json"})
    assert [s for s, k in keys().items() if k != before[s]] == ["shot_05"]
    store.undo()
    assert keys() == before


def test_only_three_versions_and_none_from_older_words(store):
    for n in range(5):
        store.add_take("line_04", take(store, "line_04", f"t{n}"))
    assert [t["id"] for t in store.line("line_04")["takes"]] == ["t2", "t3", "t4"] and store.line("line_04")["take"] == "t4"
    late = take(store, "line_04", "late")
    store.apply({**store.project, "lines": [{**l, "direction": "sad", "take": None} if l["id"] == "line_04" else l for l in store.project["lines"]]})
    assert not store.add_take("line_04", late)  # made for the shout, but the line is sad now
    store.add_take("line_04", take(store, "line_04", "sad"))
    assert [t["id"] for t in store.line("line_04")["takes"]] == ["sad"]


def test_longer_voice_then_longer_shot(store):
    store.add_take("line_04", take(store, "line_04", "long", seconds=3.4))
    (shot, line, needed), = formats.check_speech_fits(store.project)
    assert (shot, line) == ("shot_05", "line_04")
    store.lengthen_shot(shot, needed)
    assert store.problems() == [] and store.shot(shot)["seconds"] >= needed


def test_finished_shots(store):
    job = store.build("preview")
    assert store.finished(job) == set()
    shot = job["shots"][0]
    folder = store.job_folder / "out/preview" / f"{shot['id']}-{shot['key'][:10]}"
    folder.mkdir(parents=True)
    assert store.finished(job) == set()  # half finished
    (folder / "done.json").write_text("{}")
    assert store.finished(job) == {shot["id"]}


def test_new_project_folders_do_not_collide(tmp_path):
    names = [Store().place(tmp_path).name for _ in range(2)]
    assert names == ["untitled", "untitled-2"]


def test_the_folder_takes_the_name_of_the_first_script(tmp_path, monkeypatch):
    (tmp_path / "the-gate").mkdir()
    store = Store()
    store.name_folder()
    assert store.folder is None
    store.place(tmp_path)
    store.apply({**store.project, "title": "The Gate"})
    store.name_folder()
    assert store.folder.name == "the-gate-2" and Store(store.folder).project["title"] == "The Gate" and not (tmp_path / "untitled").exists()
    store.apply({**store.project, "title": "Another"})
    store.name_folder()
    assert store.folder.name == "the-gate-2"
    other = Store()
    other.place(tmp_path)
    monkeypatch.setattr("pathlib.Path.rename", lambda *a: (_ for _ in ()).throw(PermissionError()))
    other.name_folder()
    assert other.folder.name == "untitled"


class FakeSarvam:
    voice = Flash()

    def __init__(self, heard="तो देखिए मैंने क्या सीखा"):
        self.heard = heard

    def write(self, messages, name, schema, max_tokens):
        assert name == "cast"
        return {"speaker": "1", "pitch": -.05, "pace": .92}

    def speak(self, text, language, speaker, direction, sound, strength, path, purpose, performance=None):
        path.write_bytes(WAV)
        self.used = (speaker, direction, strength, purpose)
        return {"model": self.voice.name, "speaker": speaker, "seconds": 1.9, "settings": {}}

    def listen(self, path, language, purpose):
        if self.heard is None:
            raise RuntimeError("offline")
        return self.heard, language


def test_make_take(store):
    sarvam = FakeSarvam()
    made = make_take(sarvam, store.folder, store.project, "line_04")
    assert made["check"]["ok"] and sarvam.used == ("ishita_hi_social", "shout", 0.8, "app")
    store.add_take("line_04", made)
    assert store.problems() == [] and store.build("preview")
    assert make_take(FakeSarvam("कुछ और"), store.folder, store.project, "line_04")["check"]["ok"] is False
    assert make_take(FakeSarvam(None), store.folder, store.project, "line_04")["check"]["ok"] is None
    make_take(sarvam, store.folder, {**store.project, "main_film": True}, "line_04")
    assert sarvam.used[3] == "film"


def test_each_character_keeps_a_voice():
    tara = {"name": "Tara", "language": "hi-IN", "voices": {"Bulbul v4 Flash": "mukul_hi_suspense"}}
    assert voice_for(FakeSarvam, tara) == "mukul_hi_suspense"
    assert voice_for(FakeSarvam, {**tara, "language": "mr-IN"}) == "mukul_mr_stories"
    with pytest.raises(ValueError):
        voice_for(FakeSarvam, {**tara, "language": "xx-XX"})


def test_the_first_voice_fits_the_body():
    def voice(language, **more):
        return voice_for(FakeSarvam, {"name": "x", "language": language, **more})

    man, woman = ({"source": {"type": "parts", "parts": {"body": body}}} for body in ("male", "female"))
    assert voice("hi-IN", **man) == "shubh_hi_stories_dramatic" and voice("hi-IN", **woman) == "ishita_hi_social"
    assert voice("mr-IN", **man) == "mukul_mr_stories" and voice("mr-IN", **woman) == "rupali_mr_stories"
    imported = {"source": {"type": "vrm", "file": "characters/x.vrm"}}
    assert voice("mr-IN", **imported) == voice("mr-IN", source=None) == "mukul_mr_stories"


def vrm_file(path, extensions, body=None):
    raw = body if body is not None else json.dumps({"extensions": extensions}).encode()
    raw += b" " * (-len(raw) % 4)
    path.write_bytes(b"glTF" + struct.pack("<IIII", 2, 20 + len(raw), len(raw), 0x4E4F534A) + raw)
    return path


def test_vrm_1_and_0(tmp_path):
    new = {"VRMC_vrm": {"meta": {"name": "Mira", "authors": ["A"], "licenseUrl": "https://vrm.dev/licenses/1.0/", "allowExcessivelyViolentUsage": False},
                        "humanoid": {"humanBones": {b: {} for b in vrm.BONES}}, "expressions": {"preset": {f: {} for f in vrm.FACES}}}}
    seen = vrm.inspect(vrm_file(tmp_path / "a.vrm", new))
    assert (seen["version"], seen["name"], seen["missing_bones"], seen["missing_faces"]) == ("1.0", "Mira", [], [])
    assert ("Violent scenes", "no") in seen["licence"]
    old = {"VRM": {"meta": {"title": "Old", "licenseName": "CC0"}, "humanoid": {"humanBones": [{"bone": b} for b in vrm.BONES - {"head"}]},
                   "blendShapeMaster": {"blendShapeGroups": [{"presetName": n} for n in ("a", "i", "u", "e", "blink", "joy", "angry", "sorrow")]}}}
    seen = vrm.inspect(vrm_file(tmp_path / "b.vrm", old))
    assert (seen["version"], seen["missing_bones"], seen["missing_faces"]) == ("0.x", ["head"], ["oh"])


def test_unsafe_or_broken_imports_are_refused(tmp_path):
    (tmp_path / "a.blend").write_bytes(b"BLENDER")
    (tmp_path / "text.vrm").write_text("hello, I am not a model at all")
    (tmp_path / "short.vrm").write_bytes(b"glTF")
    (tmp_path / "lies.vrm").write_bytes(b"glTF" + struct.pack("<IIII", 2, 40, 2**31, 0x4E4F534A) + b"x" * 20)
    for name, words in (("a.blend", "scripts"), ("text.vrm", "not a real"), ("short.vrm", "not a real"), ("lies.vrm", "damaged")):
        with pytest.raises(vrm.VrmError, match=words):
            vrm.inspect(tmp_path / name)
    with pytest.raises(vrm.VrmError, match="no VRM character"):
        vrm.inspect(vrm_file(tmp_path / "plain.vrm", {}))
    with pytest.raises(vrm.VrmError, match="incomplete"):
        vrm.inspect(vrm_file(tmp_path / "half.vrm", {"VRM": {"meta": None}}))
    with pytest.raises(vrm.VrmError, match="damaged"):
        vrm.inspect(vrm_file(tmp_path / "deep.vrm", None, b"[" * 100000))


@pytest.mark.parametrize("place, value", [
    (("title",), None), (("shots",), "x"), (("characters", 0, "id"), "../../elsewhere"), (("lines", 0, "id"), "../x"),
    (("lines", 0, "takes", 0, "file"), "../../../etc/passwd"), (("lines", 0, "takes", 0, "seconds"), float("nan")),
    (("characters", 0, "source", "parts", "hair_colour"), "red; image: url(x)"), (("shots", 0, "actions", 0, "start"), 1e99),
])
def test_a_damaged_project_is_refused_and_the_place_is_named(tmp_path, place, value):
    project = json.loads((SHARED / "sample_project/project.json").read_text(encoding="utf-8"))
    item = project
    for step in place[:-1]:
        item = item[step]
    item[place[-1]] = value
    (tmp_path / "project.json").write_text(json.dumps(project))
    with pytest.raises(ValueError, match=f"damaged at: {place[0]}.*{place[-1]}" if len(place) > 1 else f"damaged at: {place[0]}"):
        Store(tmp_path)


def test_files_that_are_not_projects_are_refused(tmp_path):
    for text in ("", "[]", "{}", "[" * 100000, '{"format": "aniforge.project", "version": 2}'):
        (tmp_path / "project.json").write_text(text)
        with pytest.raises(ValueError, match="damaged|does not hold"):
            Store(tmp_path)


def test_a_project_with_a_mistake_still_opens_to_be_corrected(store):
    store.change_shot("shot_03", camera="from_a_newer_version", seconds=99)
    assert len(Store(store.folder).problems()) >= 2
