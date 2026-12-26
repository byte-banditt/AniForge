"""Character construction from a brief through the approval boundary, without network calls."""
import copy
import json
from pathlib import Path

import pytest
from PySide6.QtGui import QImage

from aniforge.app import build, workshop
from aniforge.app.store import Store
from aniforge.sarvam import construction, director
from aniforge.sarvam.budget import Ledger
from aniforge.sarvam.client import ARTIST, STORYBOARD, Sarvam
from aniforge.sarvam.voices import Flash
from aniforge.shared import design, formats
from test_sarvam import FakeSdk

BRIEF = dict(silhouette="Floating sphere", surfaces="Blue enamel", articulation="Swivel head", eyes="paired")
REVIEW = dict(approved=False, observation="The shell is too dark.", correction="Use brighter blue.")


def plan(colour="#18304e"):
    def form(bone, pos, radii, finish):
        return dict(bone=bone, mirror="", points=[pos, radii], triangles=[], shape="ellipsoid", colour=colour, finish=finish)
    return dict(bones=[dict(name="core", motion="body", parent="", pivot=[0, 0, 40]),
                       dict(name="skull", motion="head", parent="core", pivot=[0, 0, 70])],
                forms=[form("core", [0, 0, 40], [27, 23, 40], "cel"),
                       form("skull", [0, 0, 95], [34, 29, 30], "cel"),
                       form("skull", [10, -26, 99], [6, 7, 6], "eye")])


def test_build_is_strict_on_job_and_model_boundaries(tmp_path):
    assert not formats.check_build(plan())
    valid = dict(shape="mesh", points=[[0, 0, 0], [1, 0, 0], [0, 1, 0]], triangles=[[0, 1, 2]])
    p = plan()
    p["forms"][0].update(valid)
    assert not formats.check_build(p)
    for problem in (dict(triangles=[[0, 1, 3]]), dict(triangles=[[True, 1, 2]]), dict(triangles=[[0, 1, 1]]),
                    dict(points=[[0, 0, 0], [1, 0, 0], [2, 0, 0]]), dict(colour="red"), dict(script="print(1)"),
                    dict(mirror="unknown"), dict(shape="python"), dict(bone="../bad")):
        bad = copy.deepcopy(p)
        bad["forms"][0].update(problem)
        assert formats.check_build(bad)
    for problem in (dict(parent="skull"), dict(pivot=[0, 0, float("nan")]), dict(motion="fixed"), dict(name="core")):
        bad = plan()
        bad["bones"][1].update(problem)
        assert formats.check_build(bad)
    for points in ([[0, 0, 2, 2, 1], [0, 0, 2, 3, 4]], [[0, 0, 0, 1, 1], [2, 1, 2, 0, 0]]):
        bad = plan()
        bad["forms"][1].update(shape="sweep", points=points)
        assert formats.check_build(bad)
    p["forms"] *= 20
    with pytest.raises(ValueError):
        build.render_source(None, tmp_path, {"type": "build", "plan": p}, "cel")
    assert not (tmp_path / "order.json").exists()


def test_saved_character_is_reusable_undoable_and_caches_by_plan(tmp_path):
    store = Store(home=tmp_path)
    original = store.project
    store.apply(workshop.with_character(original, None, "Blue", "Robot", {"type": "build", "plan": plan()}))
    assert not store.problems() and Store(store.folder).project == store.project
    first = store.build("preview")["shots"][0]
    store.apply(workshop.with_character(store.project, "actor", "Blue", "Robot", {"type": "build", "plan": plan("#339999")}))
    assert first["key"] != store.build("preview")["shots"][0]["key"]
    store.undo()
    assert first == store.build("preview")["shots"][0]
    store.undo()
    assert store.project == original


class Renderer:
    def run(self, flag, order, folder):
        assert flag == "--build"
        source = json.loads(order.read_text())["source"]
        assert not (design.check_design(source["design"]) if source["type"] == "design" else formats.check_build(source["plan"]))
        for name in ("angle", "front", "side", "back"):
            image = QImage(60, 60, QImage.Format.Format_RGB32)
            image.fill(0x2299bb)
            assert image.save(str(folder / f"{name}.png"))

    def stop(self):
        pass


def client(tmp_path, *answers):
    return Sarvam(key="test", ledger=Ledger(tmp_path / "log"), voice_model=Flash(), sdk=FakeSdk(answers), studio=True)


def test_reference_is_sanitized_and_only_glm_receives_pixels(tmp_path):
    image = QImage(1024, 640, QImage.Format.Format_RGB32)
    image.fill(0xeda011)
    image.setText("owner", "hidden name")
    path = tmp_path / "private-name.png"
    assert image.save(str(path))
    ref = build.reference_png(path)
    assert QImage.fromData(ref).width() == 768 and not QImage.fromData(ref).textKeys()
    api = client(tmp_path, BRIEF, plan(), REVIEW, plan("#3399ff"), dict(REVIEW, approved=True))
    versions, warning = build.Workshop(Renderer()).run(api, "", ref, "cel", 2, lambda _: None, free=True)
    assert len(versions) == 2 and not warning and versions[-1].review["approved"]
    assert versions[0].source["plan"]["forms"][2]["mirror"] == "skull"
    assert versions[0].source["plan"] != versions[1].source["plan"]
    sent = api._sdk.sent
    assert [r["model"] for r in sent] == [ARTIST, STORYBOARD, ARTIST, STORYBOARD, ARTIST]
    for r in sent:
        assert ("data:image/png" in str(r)) == (r["model"] == ARTIST)
        assert path.name not in str(r)
    assert REVIEW["correction"] in str(sent[3])
    assert "approved" in sent[2]["response_format"]["json_schema"]["schema"]["required"]
    assert api.ledger.summary()["requests"] == 5


def test_text_only_and_failed_review_preserve_candidate(tmp_path):
    api = client(tmp_path, dict(BRIEF, eyes="single"), plan(), {"approved": "yes"})
    versions, warning = build.Workshop(Renderer()).run(api, "A cyclops", None, "cel", 1, lambda _: None, free=True)
    assert warning and len(versions) == 1 and versions[0].review is None
    assert "data:image/png" not in str(api._sdk.sent[0])
    assert not versions[0].source["plan"]["forms"][2]["mirror"]


def test_cancellation_and_limits_stop_before_paid_work(tmp_path):
    api = client(tmp_path)
    task = build.Workshop(Renderer())
    with pytest.raises(ValueError):
        task.run(api, "robot", None, "cel", 3, print)
    task.stop()
    with pytest.raises(RuntimeError, match="stopped"):
        task.run(api, "robot", None, "cel", 1, print)
    api.studio = False
    with pytest.raises(ValueError):
        construction.design(api, "robot")
    assert not api._sdk.sent


def test_script_keeps_workshop_role_without_uploading_geometry(tmp_path):
    from test_direction import PLACE
    from test_sarvam import STORY, raw_shot
    project = workshop.with_character(formats.new_project(), None, "Blue", "Robot", {"type": "build", "plan": plan()})
    story = {**STORY, "lines": [], "conflict": "conversation", "style": "cel", "characters": STORY["characters"][:1]}
    shots = {slot: raw_shot(slot, actions=[dict(who="actor", move="wave", start=0)])
             for slot in ("opening", "visual_1", "visual_2", "visual_ending")}
    api = client(tmp_path, story, PLACE, shots)
    script = director.write_script(api, "Blue waves", 15, ["en-IN"], silent=True, roles={0: project["characters"][0]})
    assert director.apply_script(project, script, "wave")["characters"][0]["source"]["plan"] == plan()
    assert "triangles" not in str(api._sdk.sent)


@pytest.mark.blender
def test_blender_generates_views_rig_and_a_gesture(tmp_path):
    from aniforge import config
    from aniforge.app.blender import Blender
    exe = Path(config.settings()["blender"])
    if not exe.is_file():
        pytest.skip("Blender is not installed")
    renderer = Blender(exe)
    model = plan()
    model["bones"].append(dict(name="wing", parent="core", motion="left_wing", pivot=[23, 0, 55]))
    model["forms"].append(dict(bone="wing", mirror="", shape="sweep", finish="facet", colour="#8999ff",
                               points=[[23, 0, 55, 7, 4], [48, 0, 25, 2, 1]], triangles=[]))
    model["forms"].append(dict(bone="skull", mirror="", shape="mesh", finish="facet", colour="#efbb11",
                               points=[[-7, -31, 90], [7, -31, 90], [0, -36, 78]], triangles=[[0, 1, 2]]))
    build.render_source(renderer, tmp_path, {"type": "build", "plan": model}, "cel")
    assert (tmp_path / "character.blend").stat().st_size > 1000
    assert len({(tmp_path / f"{angle}.png").read_bytes() for angle in ("front", "side", "back", "angle")}) == 4
    store = Store(home=tmp_path)
    store.apply(workshop.with_character(store.project, None, "Blue", "Robot", {"type": "build", "plan": model}))
    job = store.build("still")
    renderer.run(store.job_folder)
    store.remember_made(store.project, job)
    picture, fresh = store.picture("shot_01")
    assert fresh and picture.is_file()
