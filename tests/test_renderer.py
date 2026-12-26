"""The real renderer in the real Blender, on a film of two short shots."""

import itertools
import json
import shutil
import struct
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from aniforge import config
from aniforge.app.blender import Blender, BlenderError, command
from aniforge.shared.formats import CATALOGUE
from aniforge.shared.job import build_job

HERE = Path(__file__).parent
SAMPLE = HERE.parent / "aniforge/shared/sample_project"
BLENDER = Path(config.settings()["blender"])
pytestmark = [pytest.mark.blender, pytest.mark.skipif(not BLENDER.is_file(), reason="Blender is not installed")]


@pytest.fixture(scope="module")
def qt():
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


class Film:
    def __init__(self, place):
        self.place, self.job_folder = place, place / "render"
        shutil.copytree(SAMPLE, place)
        self.project = json.loads((place / "project.json").read_text(encoding="utf-8"))
        self.project["shots"] = [shot for shot in self.project["shots"] if shot["id"] in ("shot_03", "shot_08")]
        self.project["lines"] = [line for line in self.project["lines"] if line["id"] == "line_02"]
        self.project["shots"][0]["seconds"], self.project["shots"][1]["seconds"] = 2.25, 1.5
        self.project["shots"][1]["effects"].append("title_card")

    def render(self, mode="preview", captions=True):
        from aniforge.app.captions import draw_captions
        (self.place / "project.json").write_text(json.dumps(self.project), encoding="utf-8")
        job = build_job(self.place, self.job_folder, mode)
        if captions:
            draw_captions(job, self.job_folder)
        events = []
        Blender(BLENDER).run(self.job_folder, on_event=events.append)
        return job, {e["shot"]: e["reused"] for e in events if e["event"] == "shot_done"}, events

    def frames(self, shot):
        return sorted((self.job_folder / "out/preview" / f"{shot['id']}-{shot['key'][:10]}").glob("0*.png"))


@pytest.fixture(scope="module")
def film(qt, tmp_path_factory):
    return Film(tmp_path_factory.mktemp("film") / "project")


def test_a_film_has_every_frame_sound_and_length(film):
    with pytest.raises(BlenderError, match="caption pictures are missing"):
        film.render(captions=False)
    job, reused, events = film.render()
    assert reused == {"shot_03": False, "shot_08": False} and events[-1] == {"event": "film_done", "file": "out/preview/film.mp4"}
    assert [len(film.frames(shot)) for shot in job["shots"]] == [54, 36]
    assert not any(word in film.frames(job["shots"][0])[0].read_bytes() for word in (b"Date", b"RenderTime", b"File"))
    data = (film.job_folder / "out/preview/film.mp4").read_bytes()
    assert b"avc1" in data and b"mp4a" in data  # H.264 and AAC
    header = data.index(b"mvhd") + 4
    scale, length = struct.unpack(">II", data[header + 12:header + 20])
    assert length / scale == pytest.approx(90 / 24, abs=.05)


def test_only_the_changed_shot_is_made_again_and_the_rest_stays_identical(film):
    film.render()  # already there when the whole file runs
    job, reused, _ = film.render()
    assert reused == {"shot_03": True, "shot_08": True}
    kick, times = film.frames(job["shots"][1]), [f.stat().st_mtime_ns for f in film.frames(job["shots"][1])]
    film.project["shots"][0]["camera"] = "close_up"
    changed, reused, _ = film.render()
    assert reused == {"shot_03": False, "shot_08": True} and changed["shots"][0]["key"] != job["shots"][0]["key"]
    assert [f.stat().st_mtime_ns for f in kick] == times


def test_a_stopped_render_goes_on_and_gives_the_same_pictures(film):
    job, _, _ = film.render()
    pictures = film.frames(job["shots"][1])
    before = [f.read_bytes() for f in pictures]
    assert len(set(before)) > 20
    for one in pictures[7:]:
        one.unlink()
    (pictures[0].parent / "done.json").unlink()
    kept = pictures[0].stat().st_mtime_ns
    _, reused, _ = film.render()
    assert reused == {"shot_03": True, "shot_08": False} and pictures[0].stat().st_mtime_ns == kept
    assert [f.read_bytes() for f in pictures] == before


def test_a_draft_with_older_moves_is_drawn_again_and_a_final_film_is_not(film):
    job, _, _ = film.render()
    pictures = film.frames(job["shots"][1])
    done, kept = pictures[0].parent / "done.json", [f.read_bytes() for f in pictures]
    done.write_text(json.dumps({"frames": 36}), encoding="utf-8")
    pictures[3].write_bytes(b"an old pose")
    _, reused, _ = film.render()
    assert reused == {"shot_03": True, "shot_08": False} and [f.read_bytes() for f in film.frames(job["shots"][1])] == kept
    final = build_job(film.place, film.job_folder, "final")
    for shot, draft in zip(final["shots"], job["shots"]):
        place = film.job_folder / "out/final" / f"{shot['id']}-{shot['key'][:10]}"
        shutil.copytree(film.frames(draft)[0].parent, place)
        (place / "done.json").write_text(json.dumps({"frames": shot["frames"]}), encoding="utf-8")
    _, reused, _ = film.render("final")
    shutil.rmtree(film.job_folder / "out/final")
    assert reused == {"shot_03": True, "shot_08": True}


def test_the_check_for_the_other_computer_finds_a_changed_picture(film, tmp_path):
    job, _, _ = film.render()
    made, other = film.job_folder / "out/preview", tmp_path / "other"
    for shot in job["shots"]:
        for picture in film.frames(shot)[::18]:
            (other / picture.parent.name).mkdir(parents=True, exist_ok=True)
            shutil.copy(picture, other / picture.parent.name)
    shutil.copy(made / "film.mp4", other)

    def check():
        done = subprocess.run(command(BLENDER, HERE.parent / "tools/same_job.py", film.job_folder, other, tmp_path / "result"), capture_output=True, timeout=60)
        return done.returncode, (tmp_path / "result/result.txt").read_text(encoding="utf-8")
    code, said = check()
    assert code == 0 and "SAME JOB, SAME FILM" in said and "5 of 5 pictures compared, 5 without a visible difference" in said, said
    kick = film.frames(job["shots"][1])
    shutil.copy(kick[20], other / kick[18].parent.name / kick[18].name)  # the pose of two frames later
    code, said = check()
    assert code == 1 and "PROBLEM Look" in said and kick[18].name in said and (tmp_path / "result/difference_1.png").is_file(), said


def test_a_film_is_checked_against_a_smaller_preview(film, tmp_path):
    """As the final 1080p film is on the other computer."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage
    job, _, _ = film.render()
    other = tmp_path / "other"

    def put(picture, name):
        (other / picture.parent.name).mkdir(parents=True, exist_ok=True)
        assert QImage(str(picture)).scaled(320, 180, mode=Qt.TransformationMode.SmoothTransformation).save(str(other / picture.parent.name / name))

    def check():
        done = subprocess.run(command(BLENDER, HERE.parent / "tools/same_job.py", film.job_folder, other, tmp_path / "result"), capture_output=True, timeout=60)
        return done.returncode, (tmp_path / "result/result.txt").read_text(encoding="utf-8")
    for shot in job["shots"]:
        for picture in film.frames(shot)[::18]:
            put(picture, picture.name)
    shutil.copy(film.job_folder / "out/preview/film.mp4", other)
    code, said = check()
    assert code == 0 and "5 of 5 pictures compared" in said and "(allowed: 5.0%)" in said, said
    kick = film.frames(job["shots"][1])
    put(kick[24], kick[18].name)
    code, said = check()
    assert code == 1 and "PROBLEM Look" in said and kick[18].name in said, said


def test_every_style_draws_a_character_in_its_own_way(qt, tmp_path):
    from PySide6.QtGui import QImage
    character = json.loads((SAMPLE / "project.json").read_text(encoding="utf-8"))["characters"][0]

    def draw(style):
        place = tmp_path / str(style)  # three run at once, and each needs a folder of its own
        place.mkdir()
        order = place / "order.json"
        order.write_text(json.dumps({**character, **({"style": style} if style else {})}), encoding="utf-8")
        Blender(BLENDER).run("--character", order, place / "picture.png")
        return QImage(str(place / "picture.png"))
    with ThreadPoolExecutor(3) as pool:
        plain, *drawn = pool.map(draw, [None, *CATALOGUE["styles"]])
    assert drawn[0] == plain and all(one != other for one, other in itertools.combinations(drawn, 2))
    manga = drawn[list(CATALOGUE["styles"]).index("manga")]
    assert all(manga.pixelColor(x, y).hslSaturation() == 0 for x in range(0, 720, 30) for y in range(0, 900, 30))
    with pytest.raises(BlenderError, match="'oil' is not known"):
        draw("oil")


@pytest.mark.parametrize("fighters", ["made", "imported", "woman", "boy", "walkers", "birds", "others"])
def test_every_blow_touches_and_every_camera_move_and_effect_works(fighters):
    done = subprocess.run(command(BLENDER, HERE / "probe_shots.py", fighters), capture_output=True, text=True, timeout=150)
    assert "CHECKED 0 problems" in done.stdout, "\n".join(line for line in done.stdout.splitlines() if "PROBLEM" in line or "Error" in line)


def test_imported_characters_of_both_versions(qt, tmp_path):
    from PySide6.QtGui import QImage
    subprocess.run(command(BLENDER, HERE / "make_vrm.py", tmp_path), check=True, capture_output=True, timeout=60)

    def draw(file):
        (tmp_path / "one.json").write_text(json.dumps({"id": "one", "name": "One", "source": {"type": "vrm", "file": file}}))
        Blender(BLENDER).run("--character", tmp_path / "one.json", tmp_path / "one.png")
        return QImage(str(tmp_path / "one.png"))
    new, old = draw("new.vrm"), draw("old.vrm")
    assert (new.width(), new.height()) == (720, 900)
    spots = [(x, y) for x in range(270, 450, 3) for y in range(160, 300, 3)]
    skin = [sum(p.red() > 150 and p.red() > p.blue() + 40 for p in (one.pixelColor(*spot) for spot in spots)) for one in (new, old)]
    assert skin[0] > 150 and skin[1] == pytest.approx(skin[0], rel=.1)  # version 0 is turned round, so both show the face
    assert len({new.pixel(*spot) for spot in spots}) > 30

    data = (tmp_path / "new.vrm").read_bytes()
    size = struct.unpack("<I", data[12:16])[0]
    content = json.loads(data[20:20 + size])
    for name, change, reason in (("bones", lambda c: c["extensions"]["VRMC_vrm"]["humanoid"]["humanBones"].pop("leftHand"), "no usable bone for: leftHand"),
                                 ("outside", lambda c: c.update(images=[{"uri": "../../secret.png"}]), "files outside of itself"),
                                 ("empty", lambda c: c.pop("extensions"), "no VRM character")):
        broken = json.loads(json.dumps(content))
        change(broken)
        raw = json.dumps(broken).encode()
        raw += b" " * (-len(raw) % 4)
        (tmp_path / f"{name}.vrm").write_bytes(data[:8] + struct.pack("<III", 20 + len(raw) + len(data) - 20 - size, len(raw), 0x4E4F534A) + raw + data[20 + size:])
        with pytest.raises(BlenderError, match=reason):
            draw(f"{name}.vrm")
