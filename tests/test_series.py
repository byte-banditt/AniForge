from copy import deepcopy
from pathlib import Path

import pytest

from aniforge.app import series
from aniforge.app.store import Store
from aniforge.shared import formats, continuity


def ensemble(tmp_path):
    store = Store.copy_of(Path(formats.__file__).parent / "sample_project", tmp_path)
    project = deepcopy(store.project)
    project["characters"] += [dict(c, id=i, name=i.title()) for c, i in zip(project["characters"], ["dev", "mira"])]
    project["shots"][0]["visible"] = ["tara", "dev"]
    store.apply(project)
    return store


def test_four_actors_two_episodes(tmp_path):
    store = ensemble(tmp_path)
    first = series.approve(tmp_path, store)
    second = series.open_version(tmp_path, first["series"], 1, sequel=True)
    second.apply(dict(second.project, shots=first["shots"], lines=first["lines"]))
    for directory in ("audio", "mouth"):
        import shutil
        shutil.copytree(store.folder / directory, second.folder / directory)
    second.apply(series.move_actor(second.project, "mira", -2))
    saved = series.approve(tmp_path, second)
    assert saved["episode"] == 2
    assert [c["id"] for c in saved["characters"]][1] == "mira"
    for version in (first, saved):
        restored = series.open_version(tmp_path, first["series"], version["revision"])
        reopened = Store(restored.folder)
        assert reopened.project == version
        assert reopened.project["lines"] == first["lines"]
        assert {c["id"]: c["source"] for c in reopened.project["characters"]} == {c["id"]: c["source"] for c in first["characters"]}
        job = reopened.build("preview")
        assert job["shots"][0]["visible"] == ["tara", "dev"]
    with pytest.raises(ValueError, match="newer"):
        series.approve(tmp_path, store)


def test_only_visible_designs_invalidate_a_shot(tmp_path):
    store = ensemble(tmp_path)
    before = store.build("preview")
    design = deepcopy(store.project["characters"][-1]["source"])
    design["parts"]["outfit_colour"] = "#dd0011"
    store.change_character("mira", source=design)
    after = store.build("preview")
    assert before["shots"][0]["key"] == after["shots"][0]["key"]
    assert before["shots"][1]["key"] != after["shots"][1]["key"]
    store.change_shot(store.project["shots"][0]["id"], visible=["mira"], actions=[])
    assert any("speaker" in p for p in store.problems())


def test_private_knowledge_flashback_and_stale_rejection(tmp_path):
    store = ensemble(tmp_path)
    reveal = dict(actor="dev", kind="lie", topic="letter", value="Arin did it", time=110)
    memory = dict(actor="mira", kind="memory", topic="letter", value="I saw Dev switch it", time=110)
    suspicion = dict(actor="tara", kind="belief", topic="letter", value="Arin did it", time=111)
    injury = dict(actor="mira", kind="appearance", topic="vision", value="left eye patch", time=112)
    pending = continuity.propose(store.project, [memory, reveal, suspicion, injury])
    for p in list(pending["proposals"]):
        pending = continuity.review(pending, p, True)
    store.apply(pending)
    assert not continuity.knowledge(Store(store.folder).project, "mira", 300)
    first = series.approve(tmp_path, store)
    assert not continuity.knowledge(first, "mira", 109)
    assert continuity.knowledge(first, "tara", 199) == [suspicion]
    assert continuity.knowledge(first, "dev", 199) == [reveal]
    new = series.open_version(tmp_path, first["series"], 1, sequel=True)
    shots = [dict(id=s, seconds=1, camera="wide_two", story_time=t) for s, t in (("early", 100), ("now", 200))]
    new.apply(dict(new.project, shots=shots))
    early, now = new.build("preview")["shots"]
    assert "eye_patches" not in early and now["eye_patches"] == {"mira": "left"}
    wrong = dict(suspicion, time=200, value="Mira did it")
    altered = continuity.propose(new.project, [wrong])
    rejected = continuity.review(altered, altered["proposals"][0], False)
    assert continuity.approved(rejected) == first["history"]
    new.apply(altered)
    new.change_shot("early", seconds=2)
    assert not new.project["proposals"]
    with pytest.raises(ValueError, match="stale"):
        continuity.review(new.project, altered["proposals"][0], True)
    right = dict(suspicion, time=201, value="Dev did it")
    corrected = continuity.propose(new.project, [right, right])
    assert continuity.conflicts(corrected, right)
    new.apply(continuity.review(corrected, corrected["proposals"][0], True))
    second = series.approve(tmp_path, new)
    assert continuity.knowledge(second, "tara", 300) == [right]
    assert second["history"].count(right) == 1
    assert series.open_version(tmp_path, first["series"], 1).project == first


def test_adaptive_preview_keeps_final(tmp_path):
    store = ensemble(tmp_path)
    full = store.build("final", memory=1)
    light = store.build("preview", memory=1100)
    board = store.build("preview", memory=1)
    assert board["mode"] == "still" and full["resolution"] == [1920, 1080]
    assert full["frames"] == light["frames"] == board["frames"]
    assert full["characters"] == light["characters"] == board["characters"]
    assert all("detail" not in s for s in full["shots"])
    assert {s["key"] for s in light["shots"]}.isdisjoint(s["key"] for s in board["shots"])


def test_multilingual_audition_and_archived_takes(tmp_path):
    from test_app_logic import FakeSarvam
    from aniforge.voice.takes import make_take, audition, resolve_sample, available_cast
    from aniforge.sarvam import director

    api = FakeSarvam()
    store = ensemble(tmp_path)
    take = make_take(api, store.folder, store.project, "line_02")
    store.add_take("line_02", take)
    store.change_character("tara", description="A new travelling coat")
    store.apply(series.move_actor(store.project, "tara", 1))
    store.apply(director.change_line(store.project, "line_02", text="फिर मिलेंगे"))
    assert make_take(api, store.folder, store.project, "line_02")["cast"] == take["cast"]
    store.change_character("tara", language="mr-IN")
    with pytest.raises(ValueError, match="sample"):
        make_take(api, store.folder, store.project, "line_02")
    def review(accept):
        actor = next(a for a in store.project["characters"] if a["id"] == "tara")
        sample = audition(api, store.folder, actor)
        store.change_character("tara", audition=sample)
        saved = Store(store.folder).project
        actor = next(a for a in saved["characters"] if a["id"] == "tara")
        updated = resolve_sample(actor, sample, accept, api.voice)
        store.apply(dict(saved, characters=[updated if c["id"] == "tara" else c for c in saved["characters"]]))
        return sample["cast"]
    rejected = review(False)
    assert (store.folder / take["file"]).is_file()
    assert take in Store(store.folder).line("line_02")["previous_takes"]
    with pytest.raises(ValueError, match="sample"):
        make_take(api, store.folder, store.project, "line_02")
    accepted = review(True)
    assert accepted["speaker"] != rejected["speaker"]
    assert make_take(api, store.folder, store.project, "line_02")["cast"] == accepted
    store.change_character("tara", language="hi-IN")
    assert available_cast(store.project["characters"][1], api.voice) == take["cast"]


def test_generic_farewell_never_copies_story_or_identity(tmp_path):
    import json
    from aniforge.app import techniques
    store = ensemble(tmp_path)
    actions = [dict(who="mira", move="wave", start=.1), dict(who="dev", move="bow", start=.5)]
    shot = dict(id="farewell", visible=["mira", "dev"], seconds=2, camera="pull_back_slow",
                actions=actions, expressions={"mira": "happy"})
    project = dict(store.project, shots=[shot], lines=[], idea="A private plot", title="Confidential")
    file = techniques.save(tmp_path, project, shot)
    raw = file.read_text()
    assert all(word not in raw for word in ("mira", "dev", "private", "Confidential", "takes", "source", "audio", "description"))
    other = dict(project, characters=project["characters"][:2], shots=[dict(id="end", seconds=1, camera="fixed")])
    result = techniques.apply(other, "end", json.loads(raw), ["tara", "rudra"])
    new = result["shots"][0]
    assert new["camera"] == "pull_back_slow" and new["expressions"] == {"tara": "happy"}
    assert [(a["who"], a["start"]) for a in new["actions"]] == [("tara", .1), ("rudra", .5)]
    new["actions"][0]["start"] = .3
    assert actions[0]["start"] == .1 and file.read_text() == raw
    assert other["shots"][0]["camera"] == "fixed"


def test_track_events_and_translate_only_the_speaker(tmp_path):
    from aniforge.sarvam import director
    project = ensemble(tmp_path).project
    class Fixture:
        def write(self, messages, name, schema, max_tokens):
            if name == "continuity":
                return {"events": [dict(actor="mira", kind="secret", topic="letters", value="Private switch", shot="shot_03")]}
            assert "Private switch" not in str(messages)
            return {"line_02": {"hindi": "फिर मिलेंगे"}}
    draft = director.track_events(Fixture(), project)
    assert not continuity.approved(draft)
    accepted = continuity.review(draft, draft["proposals"][0], True)
    episode = dict(project, history=continuity.approved(accepted), episode=2)
    words = director._translate(Fixture(), episode, episode["characters"][0], episode["lines"][:1])
    assert words["line_02"] == "फिर मिलेंगे"





def test_recall_actor_after_skipping_an_episode(tmp_path):
    store = ensemble(tmp_path)
    first = series.approve(tmp_path, store)
    sequel = series.open_version(tmp_path, first["series"], 1, sequel=True)
    shot = dict(id="alone", camera="fixed", seconds=1)
    sequel.apply(dict(sequel.project, characters=first["characters"][:1], shots=[shot]))
    series.approve(tmp_path, sequel)
    third = series.open_version(tmp_path, first["series"], 2, sequel=True)
    third.apply(dict(third.project, shots=[shot]))
    assert set(series.absent_cast(tmp_path, third.project)) == {"rudra", "mira", "dev"}
    series.recall(tmp_path, third, "mira")
    assert Store(third.folder).project["characters"][-1] == first["characters"][-1]
    assert third.project["shots"][0]["visible"] == ["tara"]
    with pytest.raises(ValueError, match="latest"):
        series.open_version(tmp_path, first["series"], 1, sequel=True)


def test_dub_does_not_leak_the_reveal_into_a_flashback(tmp_path):
    from aniforge.sarvam import director
    project = ensemble(tmp_path).project
    line = project["lines"][0]
    story = dict(project, lines=[line, dict(line, id="after", meaning="Now I know.")],
                 shots=[dict(id="old", line=line["id"], story_time=9), dict(id="new", line="after", story_time=11)],
                 history=[dict(actor="tara", kind="memory", topic="letter", value="Blue seal", time=10),
                          dict(actor="mira", kind="secret", topic="other", value="Hidden", time=1)])
    class Fixture:
        def write(self, messages, name, schema, max_tokens):
            key, = schema["properties"]
            assert ("Blue seal" in str(messages)) == (key == "after")
            assert "Hidden" not in str(messages)
            assert ("Now I know" in str(messages)) == (key == "after")
            return {key: {"hindi": "अब समझ गई।"}}
    result = director.dub_actor(Fixture(), story, "tara")
    assert all(l["take"] is None and l["text"] == "अब समझ गई।" for l in result["lines"])
    assert result["lines"][0]["takes"] == line["takes"]


def test_cached_preview_survives_free_memory_changes(tmp_path):
    store = ensemble(tmp_path)
    low = store.build("preview", memory=1200)
    for shot in low["shots"]:
        folder = store.job_folder / "out/preview" / f"{shot['id']}-{shot['key'][:10]}"
        folder.mkdir(parents=True)
        (folder / "done.json").write_text("{}")
    assert store.build("preview", memory=8000) == low
    assert store.build("final", memory=1200)["mode"] == "final"


def test_landmark_fit_changes_geometry_and_preserves_swatches():
    from PySide6.QtGui import QImage, QColor
    from aniforge.app.portrait import fit
    image = QImage(300, 300, QImage.Format.Format_RGB32)
    image.fill(QColor("#705a41"))
    points = [(150, 20), (150, 250), (70, 105), (230, 105), (119, 130), (181, 130),
              (95, 201), (205, 201), (126, 190), (174, 190)] + [(150, 180)] * 5
    options = dict.fromkeys(formats.PORTRAIT_OPTIONS, True)
    narrow = fit(image, points, "male", options)
    points[4], points[5] = (111, 130), (189, 130)
    wide = fit(image, points, "male", options)
    assert wide["spacing"] > narrow["spacing"]
    assert wide["portrait"]["glasses"] and wide["portrait"]["shirt"] == "#705a41"
    assert not formats.check_parts(wide)
    with pytest.raises(ValueError):
        fit(image, [(0, 0)] * len(points), "male", options)


def test_stale_open_window_cannot_approve_over_new_edits(tmp_path):
    store = ensemble(tmp_path)
    stale = Store(store.folder)
    store.change_character("tara", name="Updated")
    with pytest.raises(ValueError, match="changed on disk"):
        series.approve(tmp_path, stale)
    assert not series.versions(tmp_path)
    assert Store(store.folder).project == store.project
