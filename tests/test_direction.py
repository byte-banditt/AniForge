import json
from pathlib import Path

import pytest

from aniforge.shared import formats, job
from aniforge.sarvam import director
from aniforge.sarvam.voices import Flash, Preview

PLACE = {"name": "The glass dunes", "sky": "#384977", "horizon": "#ff9454", "ground": "#904133",
         "surface": "sand", "sun": -30, "ink": 1.3, "shade": 0.7,
         "layers": [{"kind": "crystal", "colour": "#58eafe", "x": 2, "depth": 7, "base": 0,
                     "height": 4, "width": 1, "span": 9, "count": 5}]}


def test_location_is_bounded_and_affects_cache(tmp_path):
    import shutil
    p = tmp_path / "project"
    shutil.copytree(Path(formats.__file__).parent / "sample_project", p)
    base = job.load_project(p)
    def build(place):
        (p / "project.json").write_text(json.dumps({**base, "setting": place}), encoding="utf-8")
        return job.build_job(p, tmp_path / "job")
    a = build(PLACE)
    assert a["setting"]["name"] == PLACE["name"] and a == build(PLACE)
    b = build({**PLACE, "sky": "#123456"})
    assert all(i["key"] != j["key"] for i, j in zip(a["shots"], b["shots"]))
    for change in (dict(count=100000), dict(kind="../bad"), dict(height=float("nan")), dict(depth=-10), dict(count=True)):
        with pytest.raises(job.JobError):
            build({**PLACE, "layers": [{**PLACE["layers"][0], **change}]})


def test_a_creature_stands_out_from_the_set():
    glow = {**PLACE["layers"][0], "kind": "lantern", "colour": "#ff5a2a"}
    place = {**PLACE, "layers": [*PLACE["layers"], glow, {**glow, "kind": "peak"}]}
    assert director.stand_out(place, []) == place == director.stand_out(place, ["#888888"])  # nobody, or a grey one
    new = director.stand_out(place, ["#8e1f2a"])  # a red dragon
    assert not formats.check_setting(new) and new["sky"] == place["sky"] and new["layers"][:2] == place["layers"][:2]
    for before, after in ((place["ground"], new["ground"]), (place["layers"][2]["colour"], new["layers"][2]["colour"])):
        wide = [max(c) - min(c) for c in ([int(one[i:i + 2], 16) for i in (1, 3, 5)] for one in (before, after))]
        assert wide[1] < .6 * wide[0]
    assert director.stand_out(new, ["#3366cc"])["sky"] != new["sky"]


def test_cast_uses_the_director_and_bounded_delivery():
    class Actor:
        voice = Flash()
        def write(self, messages, name, schema, max_tokens):
            assert "low and calm" in str(messages)
            return {"speaker": "2", "pitch": -.16, "pace": .89}
    role = dict(name="Uma", language="hi-IN", description="An explorer", voice_brief="low and calm")
    cast = director.cast_voice(Actor(), role, [])
    assert cast["speaker"] in Actor.voice.voices["hi-IN"]
    assert cast["pitch"] == -.16 and cast["pace"] == .89
    assert len(Actor.voice.voices["hi-IN"]) > 50


def test_preview_needs_a_rate_and_enforces_limit(tmp_path):
    p = tmp_path / "voice.json"
    data = json.loads(Path("preview.local.example.json").read_text(encoding="utf8"))
    for rate in (None, -1, float("nan"), True):
        p.write_text(json.dumps({**data, "credits_per_1000_characters": rate}))
        with pytest.raises(ValueError):
            Preview(p)
    p.write_text(json.dumps({**data, "credits_per_1000_characters": 4}))
    with pytest.raises(ValueError):
        Preview(p).request("x" * 501, "hi-IN", "voice_1", "neutral", None, .5)


def test_mesh_details_and_explicit_character_traits():
    feature = dict(anchor="chest", start=[6, -10, 2], bend=[9, -15, 4], end=[12, -10, 12],
                   colour="#fcf502", mirror=True, width=2, tip=.2, thickness=.4)
    assert not formats.check_sculpt([feature])
    for bad in (dict(anchor="untrusted"), dict(width=float("inf")), dict(mirror=1),
                dict(start=[100, 0, 0]), dict(end=feature["start"]), dict(bend=["x", 1, 2])):
        assert formats.check_sculpt([{**feature, **bad}])
    assert formats.check_sculpt([feature] * 11)
    parts = director.refine_design({"maturity": 1, "pieces": []}, "A woman, 19, narrow gold eyes, orange armour")
    assert parts["maturity"] == 0 and parts["opening"] < 1 and "shoulder_armour" in parts["pieces"]
    assert director.refine_design({}, "A man, 70, round jaw")["jaw"] > 1
    assert director.excludes_rain("No rain.") and not director.excludes_rain("night rain")


def test_new_script_does_not_inherit_another_design_with_the_same_name():
    project = job.load_project(Path(formats.__file__).parent / "sample_project")
    original = project["characters"][0]
    fresh = {**original["source"], "parts": {**original["source"]["parts"], "jaw": .79}}
    script = {**project, "setting": PLACE, "characters": [{**original, "source": fresh}]}
    changed = director.apply_script(project, script, "Dunes")
    assert changed["characters"][0]["source"] == fresh != original["source"]
    assert changed["setting"] == PLACE


def test_unpriced_account_speech_is_reported_then_reconciled(tmp_path, monkeypatch):
    from aniforge import config
    from aniforge.sarvam.budget import Ledger, BudgetError
    p = tmp_path / "preview.json"
    monkeypatch.setattr(config, "PREVIEW_FILE", p)
    data = json.loads(Path("preview.local.example.json").read_text(encoding="utf8"))
    data.update(credits_per_1000_characters=None, account_billing=True)
    p.write_text(json.dumps(data))
    model = Preview()
    assert model.cost("abc") is None
    ledger = Ledger(tmp_path / "events.jsonl", limit=1, film_reserve=0)
    with ledger.request("speech", None, unpriced_characters=200):
        assert ledger.summary()["unpriced_characters"] == 200
    assert ledger.entries()[0]["credits"] is None
    p.write_text(json.dumps({**data, "credits_per_1000_characters": 5}))
    assert ledger.summary()["spent"] == 1 and not ledger.summary()["unpriced_characters"]
    with pytest.raises(BudgetError):
        with ledger.request("speech", None, unpriced_characters=5):
            pytest.fail("The spending limit must still apply.")


def test_speaker_is_reused_after_reload_and_recast_when_direction_changes(tmp_path, monkeypatch):
    from aniforge.app.store import Store
    from aniforge.voice.takes import make_take
    from test_app_logic import FakeSarvam
    store = Store.copy_of(Path(formats.__file__).parent / "sample_project", tmp_path)
    actor = FakeSarvam()
    first = make_take(actor, store.folder, store.project, "line_04")
    assert store.add_take("line_04", first)
    reopened = Store(store.folder)
    monkeypatch.setattr(actor, "write", lambda *args: pytest.fail("Casting should be reused"))
    other = make_take(actor, reopened.folder, reopened.project, "line_02")
    assert other["cast"] == first["cast"]
    reopened.change_character("tara", voice_brief="Tired, with slow delivery")
    assert not reopened.add_take("line_02", other) and not reopened.line("line_04")["take"]
    reopened.undo()
    assert reopened.line("line_04")["take"] == first["id"]


def test_art_and_sculpted_landmarks_are_bounded_and_cacheable(tmp_path):
    art = dict(hold=3, threshold=.4, bloom=.1, outline="#111111", rim="#eeddee", saturation=.9)
    layer = {**PLACE["layers"][0], "kind": "profile", "profile": [.7, .2, 1, .05]}
    place = {**PLACE, "art": art, "layers": [layer]}
    assert not formats.check_setting(place)
    for change in (dict(hold=True), dict(hold=1.5), dict(hold=0), dict(saturation=2), dict(outline="x"), dict(bloom=float("nan"))):
        assert formats.check_setting({**place, "art": {**art, **change}})
    for bad in ([], [.1], [1] * 13, [.5, 1.01], [0, 1], [True, 1]):
        assert formats.check_setting({**place, "layers": [{**layer, "profile": bad}]})
    project = job.load_project(Path(formats.__file__).parent / "sample_project")
    shot = {**project["shots"][0], "line": None, "actions": [], "effects": []}
    project.update(lines=[], shots=[shot], setting=place)

    def build():
        (tmp_path / "project.json").write_text(json.dumps(project), encoding="utf8")
        return job.build_job(tmp_path, tmp_path / "render", "preview")["shots"][0]

    first = build()
    assert first["audio"] is first["mouth"] is first["caption"] is None
    art["hold"] = 1
    second = build()
    layer["profile"][0] = .1
    assert len({first["key"], second["key"], build()["key"]}) == 3
