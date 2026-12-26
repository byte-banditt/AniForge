"""Offline fixtures only. No artistic approvals, network or creator files."""
from copy import deepcopy
from pathlib import Path

import pytest

from aniforge.app.direction import (answer, changes, compile_cut, identity, interview, plan,
                                     question, timeline, wings)
from aniforge.app.review import Review, read
from aniforge.app.store import Store
from aniforge.config import write_json
from aniforge.shared.job import build_job

LABEL = "OFFLINE TEST FIXTURE"


def start(tmp_path, prompt="Mira meets her brother on a rainy bridge.", folder="episode", series=None):
    store = Store(home=tmp_path)
    store.folder = tmp_path / folder
    if series:
        store.project.update(series=series)
    store.save()
    r = Review(tmp_path, store)
    data = interview(prompt, ["en-IN","hi-IN"])
    data.update(delegated=True)
    r.start(data,LABEL)
    return r


def reopen(r):
    return Review(r.home,Store(r.root.parent))


def test_interview_preserves_choices(tmp_path):
    sparse = interview("a secret",["en-IN"])
    assert question(sparse) == "cast"
    rich = interview("Mira in a raincoat smiles on a bridge.", ["en-IN"])
    assert question(rich) is None
    r = start(tmp_path)
    saved = read(r.root.parent/"project.json")
    d = deepcopy(r.data["interview"])
    d["delegated"] = False
    assert question(d) == "feeling"
    answer(d,"feeling","Suspicion")
    with pytest.raises(ValueError,match="Confirm"):
        answer(d,"feeling","Fear")
    r.save_interview(d)
    assert question(reopen(r).data["interview"]) == "design"
    rewrite = interview("Mira smiles",["en-IN"],previous=d)
    rewrite["delegated"] = True
    assert plan(rewrite)["choices"]["feeling"] == "Suspicion"
    assert read(r.root.parent/"project.json") == saved


def test_world_time_reorder_rejection_stale_and_sequel(tmp_path):
    r = start(tmp_path,"Rin at a city gate. Rin in the forest. Rin returns to the city gate. Rin smiles at the city gate.")
    stale = start(tmp_path,folder="stale",series=r.series)
    stale.prepare()
    p = r.prepare()
    gate = p["shots"][0]["place"]
    p["shots"][3]["story_time"] = 1
    p["shots"][1]["local"] = dict(weather="rain")
    p["events"] = [dict(place=gate,time=2,change=dict(damage=True,season="winter",objects={"crate":[1,1,.125]}))]
    def states(p, past=()):
        return {k:v["world"] for k,v in compile_cut(p,past)[1].items()}
    original = states(p)
    assert original["s03"]["damage"] and not original["s04"]["damage"]
    p["shots"].reverse()
    assert states(p)==original
    r.revise(p)
    r.approve_plan()
    assert not r.data["past"]
    r.record()
    with pytest.raises(ValueError,match="newer"):
        stale.approve_plan()
    sequel = start(tmp_path,"Rin at a city gate. Rin smiles.",folder="next",series=r.series)
    q = sequel.prepare()
    q["shots"][0]["story_time"] = 14
    proposed = deepcopy(q)
    proposed["events"].append(dict(place=gate,time=10,change=dict(damage=False)))
    assert not states(proposed,sequel.data["past"])["s01"]["damage"]
    assert states(q,reopen(sequel).data["past"])["s01"]["objects"]["crate"] == [1,1,.125]
    assert states(q,sequel.data["past"])["s01"]["damage"]


def test_bounded_repair():
    attempts = wings(6)
    assert attempts[0]["clearance"] < 0 < attempts[-1]["clearance"] and len(attempts)<=3
    with pytest.raises(ValueError,match="doorway frame"):
        wings(6,.15)
    with pytest.raises(ValueError,match="six wings"):
        wings(8)


class Offline:
    def run(self,folder,on_event):
        job = read(folder/"job.json")
        dest = folder/"out"/job["mode"]
        dest.mkdir(exist_ok=True,parents=True)
        if job["mode"] == "preview":
            for shot in job["shots"]:
                folder = dest / (shot["id"] + "-" + shot["key"][:10])
                folder.mkdir(exist_ok=True)
                count = shot["frames"]
                for frame in (1, count // 2 + 1, count):
                    (folder / f"{frame:04d}.png").write_bytes(b"offline panel")
        (dest/"film.mp4").write_bytes(str(job["frames"]).encode())
        on_event({"event":"film_done"})


def test_reviews_timing_reuse_and_approval(tmp_path,monkeypatch):
    monkeypatch.setattr("aniforge.app.review.draw_captions",lambda *a:None)
    r = start(tmp_path)
    p = r.prepare()
    p["shots"][0]["dialogue"] = "Provisional dialogue"
    r.revise(p)
    with pytest.raises(ValueError):
        r.render(Offline())
    r.approve_plan()
    r.render(Offline())
    assert read(r.root/"job/job.json")["shots"][0]["caption"]=="Provisional dialogue"
    r.record(assets=True)
    next_episode = start(tmp_path,folder="sequel",series=r.series)
    assert next_episode.prepare()["cast"] == p["cast"]
    with pytest.raises(ValueError):
        r.render(Offline(),True)
    r.approve_cut()
    r = reopen(r)
    final = r.render(Offline(),True)
    old = final.read_bytes()
    e = deepcopy(p)
    e["shots"][0]["frames"] += 12
    r.render(Offline(),proposal=e)
    assert changes(p,e) == [s["id"] for s in p["shots"]]
    assert r.data["plan"]==p
    r.confirm(False)
    assert r.data["plan"]==p
    r.render(Offline(),proposal=e)
    r.confirm(True)
    assert final.read_bytes()==old
    with pytest.raises(ValueError):
        r.render(Offline(),True)
    r.approve_plan()
    r.approve_cut()
    r.data["plan"]["shots"][0]["frames"] += 1
    with pytest.raises(ValueError):
        r.render(Offline(),True)
    assert list(timeline(e["shots"]))[1][0] == p["shots"][0]["frames"]+12


def test_stale_review_and_legacy(tmp_path):
    r = start(tmp_path)
    old = reopen(r)
    r.prepare()
    with pytest.raises(ValueError,match="changed"):
        old.prepare()
    folder = Path(__file__).parents[1]/"aniforge/shared/afterglow"
    before = (folder/"project.json").read_bytes()
    assert Store(folder).project["setting"]["name"] == "East crossing"
    assert (folder/"project.json").read_bytes() == before


def test_dependencies_and_limits(tmp_path):
    r = start(tmp_path,"Mira at a city gate. Kai in a forest. Mira returns to the city gate.")
    p = r.prepare()
    def keys():
        proj,notes = compile_cut(p)
        write_json(tmp_path/"project.json",proj)
        return [s["key"] for s in build_job(tmp_path,tmp_path/"job","final",directions=notes)["shots"]]
    a = keys()
    p["shots"][1]["local"].update(weather="rain")
    b = keys()
    assert a[0]==b[0] and a[1]!=b[1] and a[2]==b[2]
    p["cast"][1]["source"]["parts"]["hair_colour"] = "#f45232"
    c = keys()
    assert b[0]==c[0] and b[1]!=c[1] and b[2]==c[2]
    p["shots"][0]["camera"] = "orbit"
    d = keys()
    assert c[0]!=d[0] and c[1:]==d[1:]
    p["limit"] = 1
    with pytest.raises(ValueError,match="Split"):
        keys()


def test_retiming_and_linked_continuity(tmp_path):
    from aniforge.app.direction import continuity_notes,retime
    p = start(tmp_path, "Kai waits by a bridge. Kai glances at the horizon. Kai smiles.").prepare()
    length = sum(s["frames"] for s in p["shots"])
    alt = retime(p,0,p["shots"][0]["frames"]+12,True)
    assert sum(s["frames"] for s in alt["shots"]) == length
    assert alt["shots"][1]["frames"] == p["shots"][1]["frames"]-12
    alt["shots"][1]["story_time"] = 0
    assert "flashback" in continuity_notes(alt,[])[1]


def test_maker_fallback_and_requested_feature(tmp_path):
    from aniforge.app.direction import design_review
    r = start(tmp_path,'Rin in a forest. Rin smiles.')
    data = deepcopy(r.data["interview"])
    answer(data,"design","horns and tail with hologram")
    r.save_interview(data)
    p = r.prepare()
    assert len(p["cast"][0]["source"]["parts"]["sculpt"]) == 2
    assert "hologram" in design_review(p["cast"])[0]
    compile_cut(p)


def test_reopen_new_episode_and_tampered_board(tmp_path,monkeypatch):
    monkeypatch.setattr("aniforge.app.review.draw_captions",lambda *a:None)
    r = start(tmp_path,"Rin on a bridge. Rin smiles.")
    p = r.prepare()
    p["cast"][0]["source"]["parts"]["hair_colour"] = "#abcdef"
    r.revise(p)
    r.approve_plan()
    r.render(Offline())
    r.record(assets=True)
    r.approve_cut()
    store = r.sequel("Rin on a bridge. Rin waves.")
    second = Review(tmp_path,store)
    assert second.series == r.series
    second.save_interview(dict(second.data["interview"],delegated=True))
    assert second.prepare()["cast"][0]["source"]["parts"]["hair_colour"] == "#abcdef"
    r.media(r.data["board"]).write_bytes(b"changed")
    with pytest.raises(ValueError,match="Rebuild"):
        r.render(Offline(),True)


def test_manual_offline_and_private(monkeypatch):
    from aniforge.app.direction import manual_reference
    requested = []
    class Unavailable:
        def __init__(self,host,timeout):
            assert host == "docs.blender.org" and timeout <= 3

        def request(self,method,path,headers):
            requested.append((method,path))
            raise OSError("offline fixture")

        def close(self):
            pass
    monkeypatch.setattr("http.client.HTTPSConnection",Unavailable)
    assert "unavailable" in manual_reference()
    assert requested == [("GET","/manual/en/latest/animation/constraints/transform/limit_rotation.html")]


def test_missing_movie_and_cancelled_draft(tmp_path, monkeypatch):
    monkeypatch.setattr("aniforge.app.review.draw_captions",lambda *a:None)
    r = start(tmp_path)
    r.prepare()
    r.approve_plan()
    r.render(Offline())
    r.approve_cut()
    old = r.render(Offline(), True)
    class Cancelled:
        def run(self, folder, on_event):
            pass
    with pytest.raises(ValueError, match="No complete movie"):
        r.render(Cancelled(),True)
    assert old.read_bytes() and reopen(r).data == r.data


def test_panel_replacement_blocks_production(tmp_path, monkeypatch):
    monkeypatch.setattr("aniforge.app.review.draw_captions", lambda *a: None)
    review = start(tmp_path)
    review.prepare()
    review.approve_plan()
    review.render(Offline())
    review.approve_cut()
    panel = next((review.root / "job/out/preview").glob("*/0001.png"))
    panel.write_bytes(b"different drawing")
    with pytest.raises(ValueError, match="Storyboard changed"):
        reopen(review).render(Offline(), True)


def test_retailor_approved_design_in_isolated_episode(tmp_path, monkeypatch):
    monkeypatch.setattr("aniforge.app.review.draw_captions", lambda *a: None)
    first = start(tmp_path, "Rin wears a scarf at a bridge. Rin smiles.")
    original = first.prepare()
    first.approve_plan()
    first.render(Offline())
    first.record(assets=True)
    second = start(tmp_path, "Rin wears a raincoat with six wings. Rin smiles.", "next", first.series)
    draft = second.prepare()
    new = draft["cast"][0]
    old = original["cast"][0]
    assert new["id"] == old["id"] and new["source"]["parts"]["jaw"] == old["source"]["parts"]["jaw"]
    controls = compile_cut(draft)[1]["s01"]["wardrobe"][new["id"]]
    assert controls["coat"] and controls["tests"][-1]["clearance"] > 0
    assert first.data["plan"] == original
    later = start(tmp_path, "Rin smiles.", "later", first.series)
    assert later.prepare()["cast"] == original["cast"]


def test_named_partner_and_unsupported_wings(tmp_path):
    draft = start(tmp_path, "Rin waits. Tao catches Jun. Jun smiles.").prepare()
    assert draft["shots"][1]["visible"] == [identity("Tao"), identity("Jun")]
    other = start(tmp_path, "Rin has eight wings and a scarf.", "other").prepare()
    with pytest.raises(ValueError, match="six wings"):
        compile_cut(other)

@pytest.mark.blender
def test_workshop_actor_in_low_memory_animatic(tmp_path, monkeypatch):
    from aniforge import config
    from aniforge.app import workshop
    from aniforge.app.blender import Blender
    from aniforge.shared import formats
    from test_workshop import plan as robot

    exe = Path(config.settings()["blender"])
    if not exe.is_file():
        pytest.skip("Blender is not installed")
    review = start(tmp_path, "Blue waves at a bridge.")
    project = workshop.with_character(formats.new_project(), None, "Blue", "Robot", {"type": "build", "plan": robot()})
    review.save_interview(dict(review.data["interview"], roles=project["characters"]))
    review.prepare()
    review.approve_plan()
    monkeypatch.setattr("aniforge.app.review.available_mb", lambda: 300)
    assert review.render(Blender(exe)).is_file()
    job = read(review.root / "job/job.json")
    assert all(s["detail"] == "light" for s in job["shots"])
    review.approve_cut()
    assert review.verify_board() == review.data["cut_ok"]

def test_prompt_damage_is_proposed_and_repair_uses_episode_time(tmp_path):
    review = start(tmp_path, "Ira sees the gate. Ira sees the broken gate. Ira smiles.")
    draft = review.prepare()
    place = draft["shots"][0]["place"]
    assert draft["events"] == [dict(place=place, time=2, change={"damage": True})]
    assert not review.data["past"]
    review.record()
    sequel = start(tmp_path, "Ira sees the repaired gate. Ira smiles.", "return", review.series)
    repair = sequel.prepare()
    assert repair["events"] == [dict(place=place, time=3, change={"damage": False})]
    assert sequel.data["past"][0]["change"]["damage"]
    assert not compile_cut(repair, sequel.data["past"])[1]["s01"]["world"]["damage"]


def test_unlimited_cut_survives_reopen_and_retiming(tmp_path, monkeypatch):
    monkeypatch.setattr("aniforge.app.review.draw_captions", lambda *a: None)
    review = start(tmp_path, "Rin walks on the bridge. " * 100 + "Rin smiles.")
    p = review.prepare()
    frames = sum(s["frames"] for s in p["shots"])
    assert len(p["shots"]) == 101 and frames > 60 * 24
    review.approve_plan()
    review.render(Offline())
    review.approve_cut()
    review = reopen(review)
    review.render(Offline(), True)
    assert review.data["last_final"]["frames"] == frames == review.data["board"]["frames"]
    job = read(review.root / "job/job.json")
    assert job["shots"][-1]["first_frame"] + job["shots"][-1]["frames"] == frames
    assert read(review.root / "source/project.json")["max_seconds"] is None
    store = Store(review.root / "source")
    store.change_shot("s01", seconds=7)
    store.lengthen_shot("s02", 4)
    assert Store(store.folder).project["max_seconds"] is None
    assert not store.problems()
    p["limit"] = 300
    project, _ = compile_cut(p)
    assert project["max_seconds"] == 300
    p["limit"] = 90
    with pytest.raises(ValueError, match="Split"):
        compile_cut(p)
    for limit in (-1, 0, True, float("inf"), "unlimited"):
        with pytest.raises(ValueError, match="positive"):
            compile_cut(dict(p, limit=limit))


def test_director_fitting_versions_and_constraints(tmp_path, monkeypatch):
    from aniforge.app import review
    monkeypatch.setattr(review, "draw_captions", lambda *a: None)
    r = start(tmp_path, "Mira turns in a raincoat.")
    p = r.prepare()
    actor = p["cast"][0]
    def spec():
        return compile_cut(p)[1]["s01"]["wardrobe"][actor["id"]]
    assert spec()["coat"]
    fitting = actor.pop("fitting")
    assert spec()["coat_ease_mm"] == fitting["coat_ease_mm"]
    for key, bad in (("spring", True), ("coat_ease_mm", 2), ("orbit_flatness", float("nan")), ("typo", 1)):
        actor["fitting"] = {key:bad}
        with pytest.raises(ValueError):
            spec()
    actor["fitting"] = dict(fitting, coat_ease_mm=38)
    assert spec()["coat_ease_mm"] == 38
    r.approve_plan()
    r.render(Offline())
    r.approve_cut()
    monkeypatch.setattr(review,"RENDER_VERSION",review.RENDER_VERSION+1)
    with pytest.raises(ValueError, match="plan"):
        r.render(Offline(),True)
    r.approve_plan()
    with pytest.raises(ValueError, match="Rebuild"):
        r.approve_cut()


def test_inspect_unsaved_revision_without_approval(tmp_path):
    from aniforge.app.review import VIEWS
    from aniforge.app.review_dialog import difference
    from PySide6.QtGui import QImage, QColor

    class Views:
        def run(self, flag, source, folder):
            assert flag == "--build"
            order = read(source)
            assert "story" not in order and "name" not in order
            image = QImage(3, 2, QImage.Format.Format_RGB32)
            image.fill(QColor("black"))
            image.setPixelColor(1, 0, QColor(order["director_wardrobe"]["coat_ease_mm"],0,0))
            for view in VIEWS:
                image.save(str(folder / (view + ".png")))
            (folder / "character.blend").touch()

    r = start(tmp_path,"Mira turns in a raincoat.")
    p = r.prepare()
    first, prior = r.inspect_actor(Views(),p,0)
    assert not prior
    p["cast"][0]["fitting"]["coat_ease_mm"] += 10
    second, prior = r.inspect_actor(Views(),p,0)
    assert prior == [first] and first != second
    assert r.inspect_actor(None,p,0) == (second,prior)
    diff, count = difference(QImage(str(first/"front.png")),QImage(str(second/"front.png")))
    assert count == 1 and diff.pixelColor(1,0).red() == 10
    with pytest.raises(ValueError):
        difference(diff,QImage())
    data = reopen(r).data
    assert data["plan"] != p and "plan_ok" not in data and "board" not in data


@pytest.mark.blender
def test_contact_and_face_checks_in_real_boards(tmp_path):
    from aniforge.config import settings
    from aniforge.app.blender import Blender
    exe = Path(settings()["blender"])
    if not exe.is_file():
        pytest.skip("Blender not installed")
    r = start(tmp_path, "Mira catches Kai.")
    data = deepcopy(r.data["interview"])
    data.update(answers={"cast":"Mira, Kai", "design":"auburn red scarf; male black blue belt"})
    r.save_interview(data)
    p = r.prepare()
    assert p["shots"][0]["performance"] == "catch"
    r.approve_plan()
    r.render(Blender(exe))
    folder = r.root/"job"/"out"/"preview"/r.data["board"]["shots"][0]
    checks = read(folder/"checks.json")
    assert (folder/"take.blend").is_file()
    assert len(checks["projected"]) == 2*p["shots"][0]["frames"]
    assert not any(x["overlap_faces"] for x in checks["contact"])
    assert max(x["nearest_mm"] for x in checks["contact"][-5:]) < 2
