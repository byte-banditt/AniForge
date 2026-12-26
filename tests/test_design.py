"""Designed characters: the list of choices, the request that fills it in, the shape tools, the moves of creatures, then the real Blender."""

import copy
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from aniforge import config
from aniforge.app import build
from aniforge.app.blender import Blender, BlenderError, command
from aniforge.sarvam import designer
from aniforge.sarvam.budget import Ledger
from aniforge.sarvam.client import ARTIST, Sarvam
from aniforge.sarvam.voices import Flash
from aniforge.shared import design, formats
from test_sarvam import FakeSdk
from test_workshop import Renderer

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "aniforge/blender"))
import moves  # noqa: E402
import sculpt  # noqa: E402

BLENDER = Path(config.settings()["blender"])
blender = pytest.mark.skipif(not BLENDER.is_file(), reason="Blender is not installed")
WOMAN = dict(stance="person", like="human", covering="skin", body="woman", hair="ponytail", outfit="long_coat", size=1.65)
DRAGON = dict(stance="four_legs", like="dragon", covering="scales", wings="leather", tail="thick", horns="swept", back="spikes", teeth="sharp", feet="claws", size=1.5)
WISHES = [{"wish": "a dragon", "expressed_by": "like", "nearest": "dragon"}, {"wish": "holds a sword", "expressed_by": "nothing", "nearest": "claws"}]


def order(**changes):
    return {"id": "ira", "name": "Ira", "source": {"type": "design", "design": design.blank(**{**WOMAN, **changes})}}


def test_a_design_is_only_ever_data():
    def in_a_film(one):
        return formats.check_characters([{"id": "d", "name": "D", "language": "hi-IN", "source": {"type": "design", "design": one}}])
    good = design.blank(**DRAGON)
    assert not design.check_design(good) and not in_a_film(good)
    for change in (dict(stance="car"), dict(size=9), dict(size=True), dict(size=float("nan")), dict(size="1"), dict(wear=["hat"]), dict(wear=["scarf", "scarf"]), dict(whiskers=1), dict(like="eagle"),
                   dict(like=["dragon"]), dict(script="import os"), dict(colours={**good["colours"], "main": "red"}), dict(colours={"main": "#112233"})):
        bad = {**good, **change}
        assert design.check_design(bad) and in_a_film(bad), change
    assert design.check_design(None) and design.check_design({k: v for k, v in good.items() if k != "tail"})


def test_every_field_is_offered_to_the_model_with_its_limits():
    asked = design.design_schema()["properties"]["design"]
    assert set(asked["properties"]) == set(asked["required"]) == set(design.FIELDS)
    assert asked["properties"]["size"] == {"type": "number", "minimum": .25, "maximum": 2.6}
    assert all(name in designer.GUIDE for name in (*design.STANCES, *design.CHOICES["manner"], *design.ANY_HEAD))


def test_small_slips_are_put_right():
    slips = design.settle(design.blank(stance="bird", like="dog", size=99, muzzle=-1, wear=["scarf", "scarf"], whiskers=True))
    assert (slips["like"], slips["wings"], slips["size"], slips["muzzle"], slips["wear"], slips["whiskers"]) == ("eagle", "feathered", 2.6, .5, ["scarf"], False)
    assert design.settle(design.blank(stance="person", covering="fur", like="cat"))["covering"] == "skin"
    assert design.settle(design.blank(stance="serpent", like="dragon", whiskers=True))["whiskers"]
    assert design.settle("nothing") == "nothing"


def studio(tmp_path, *answers):
    return Sarvam(key="key", ledger=Ledger(tmp_path / "ledger.jsonl"), voice_model=Flash(), sdk=FakeSdk(answers), studio=True)


def test_words_become_a_design_and_wishes_without_a_field_are_named(tmp_path):
    api = studio(tmp_path, {"wishes": WISHES, "design": {**design.blank(**DRAGON), "size": 40}})
    answer = designer.design_character(api, "A dragon with a sword")
    assert answer == {"design": {**design.blank(**DRAGON), "size": 2.6}, "not_available": [{"asked": "holds a sword", "nearest": "claws"}]}
    assert api._sdk.sent[0]["model"] == ARTIST and "A dragon with a sword" in str(api._sdk.sent[0]["messages"])


def test_the_workshop_improves_a_design_after_a_review(tmp_path):
    first, second = design.blank(**DRAGON), design.blank(**DRAGON, bulk=1.3)
    review = {"approved": False, "observation": "Too thin.", "correction": "Make it massive."}
    api = studio(tmp_path, {"wishes": WISHES, "design": first}, review, {"wishes": WISHES[:1], "design": second}, {**review, "approved": True})
    versions, warning = build.Workshop(Renderer()).run(api, "A dragon", None, "cel", 2, lambda _: None)
    assert not warning and [v.source for v in versions] == [{"type": "design", "design": first}, {"type": "design", "design": second}]
    assert versions[0].missing == [{"asked": "holds a sword", "nearest": "claws"}] and versions[-1].review["approved"]
    assert "Make it massive." in str(api._sdk.sent[2]["messages"]) and len(api._sdk.sent) == 4
    with pytest.raises(ValueError):
        build.render_source(None, tmp_path, {"type": "design", "design": {**first, "tail": "../x"}}, "cel")


def test_creatures_know_every_move_and_hit_at_the_same_moment_as_people():
    import beasts
    for kind, table in beasts.REPERTOIRES.items():
        assert set(table.MOVES) == set(moves.MOVES), kind
        for name, move in table.MOVES.items():
            for manner in design.CHOICES["manner"]:
                assert all(set(table.sample(name, n / 8, manner)) == set(beasts.REST) for n in range(24)), (kind, name)
            for told in ("contact", "stop", "lands") if move.get("loop") else ("contact", "seconds", "stop", "lands"):
                assert move.get(told) == moves.MOVES[name].get(told), (kind, name, told)  # sound and script follow these
        assert table.speed("walk", .8) > 0


def solid(p):
    return sculpt.melt(sculpt.ball(p, (0, 0, .5), (.2, .15, .3)), sculpt.ball(p, (.2, 0, .5), (.1, .1, .1)), .05)


def test_a_solid_gets_a_closed_skin_that_can_be_cut_and_made_thick():
    points, faces = sculpt.skin(solid, (-.4, -.3, 0), (.4, .3, 1), .02)
    assert np.abs(solid(points.T)).max() < 1e-6 and len(sculpt.border(faces)) == 0
    assert (sculpt.facing(points, faces) * sculpt.unit(sculpt.slope(solid, points))).sum(1).min() > .8  # all faces look outwards
    points, faces, height = sculpt.cut(points, faces, points[:, 2] - .45, points[:, 2])
    assert points[:, 2].min() == pytest.approx(.45, abs=1e-6) and np.allclose(height, points[:, 2]) and len(sculpt.border(faces))
    _, faces, _ = sculpt.thicken(points, faces, .004)
    assert len(sculpt.border(faces)) == 0


def test_strands_keep_their_length_trail_behind_and_stay_out_of_a_body():
    rest = np.stack([[(i * .02, 0, 1 - .05 * r) for r in range(8)] for i in range(5)])
    strands = sculpt.Strands(rest, np.linspace(1, .05, 8)[None].repeat(5, 0), beside=[(i, i + 1) for i in range(4)])
    body = (np.array((.6, 0, 0.)), np.array((.6, 0, 2.)), .1, .1)
    for frame in range(24):
        points = strands.move(np.eye(3), np.array((frame * .02, 0, 0)), 1.0, frame / 24, 0.0, [body])
        assert np.linalg.norm(points[:, 3:, :2] - (.6, 0), axis=-1).min() > .09
    assert np.linalg.norm(np.diff(points, axis=1), axis=-1) == pytest.approx(.05, rel=.05)
    assert points[0, -1, 0] < points[0, 0, 0] - .01


@blender
def test_the_soles_stay_on_the_ground_the_legs_in_the_coat_and_every_finger_joint_bends(tmp_path):
    (tmp_path / "order.json").write_text(json.dumps(order()), encoding="utf-8")
    done = subprocess.run(command(BLENDER, HERE / "probe_design.py", tmp_path), capture_output=True, text=True, timeout=150)
    said = [line for line in done.stdout.splitlines() if line.startswith("MEASURED ")]
    assert said, done.stdout[-2000:] + done.stderr[-2000:]
    found = json.loads(said[0][9:])
    assert found["finite"]
    assert {move: low for move, low in found["lowest"].items() if low < -.01} == {}
    assert {move: share for move, share in found["outside"].items() if share > 5} == {}  # per cent of the leg
    assert len(found["bends"]) == 30 and min(found["bends"]) > math.radians(25)


@blender
def test_the_renderer_draws_a_person_and_refuses_a_damaged_order(tmp_path):
    from PySide6.QtGui import QImage

    def draw(character):
        (tmp_path / "order.json").write_text(json.dumps(character), encoding="utf-8")
        Blender(BLENDER).run("--character", tmp_path / "order.json", tmp_path / "picture.png")
        return QImage(str(tmp_path / "picture.png"))
    red = copy.deepcopy(order())
    red["source"]["design"]["colours"]["outfit"] = "#a3262a"
    first, again, other = draw(order()), draw(order()), draw(red)
    assert (first.width(), first.height()) == (720, 900) and first == again and first != other
    red["source"]["design"]["colours"]["outfit"] = "red; import os"
    with pytest.raises(BlenderError, match="Invalid design"):
        draw(red)


CREATURES = {
    "dragon": DRAGON,
    "eagle": dict(stance="bird", like="eagle", covering="feathers", wings="feathered", tail="feathers", feet="talons", size=.9),
    "naga": dict(stance="serpent", like="snake", covering="scales", markings="bands", belly="plates", size=2.2),
    "shark": dict(stance="swimmer", like="shark", covering="scales", tail="fish", teeth="sharp", size=2.4),
    "ghost": dict(stance="floating", like="fox", covering="fur", eyes="glowing", ears="pointed", tail="bushy", size=1.2),
    "robot": dict(stance="upright", like="human", covering="metal", eyes="glowing", feet="boots", size=1.8),
    "robot dog": dict(stance="four_legs", like="dog", covering="metal", eyes="single", size=.7),
    "golem": dict(stance="upright", like="human", covering="stone", bulk=1.5, size=2.2),
    "panda": dict(stance="upright", like="bear", covering="fur", markings="patches", ears="round", size=1.6),
    "elephant": dict(stance="four_legs", like="elephant", covering="skin", ears="elephant", teeth="tusks", size=2.0),
    "stag": dict(stance="four_legs", like="deer", covering="fur", horns="antlers", tail="short", feet="hooves", size=1.2),
    "demon": dict(WOMAN, body="man", hair="short", outfit="armour", horns="curved", wings="leather", tail="thin", ears="elf"),
}


@blender
@pytest.mark.parametrize("name", CREATURES)
def test_every_kind_of_creature_is_built_with_four_views_and_a_rig(tmp_path, name):
    source = {"type": "design", "design": design.blank(**CREATURES[name])}
    build.render_source(Blender(BLENDER), tmp_path, source, "cel")
    assert (tmp_path / "character.blend").stat().st_size > 1000
    assert len({(tmp_path / f"{angle}.png").read_bytes() for angle in ("front", "side", "back", "angle")}) == 4
