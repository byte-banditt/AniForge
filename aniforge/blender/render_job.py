"""The renderer. The app starts it inside Blender, on both systems:

    blender --background --factory-startup --disable-autoexec --python-exit-code 1 --python render_job.py -- JOB_DIR
    ... --python render_job.py -- --character CHARACTER.json PICTURE.png

aniforge/shared/CONTRACT.md says what goes in and what comes out.
"""

import json
import re
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "shared"))
sys.dont_write_bytecode = True

from formats import check_setting, check_parts  # noqa: E402
from film import make_film, pictures  # noqa: E402
from shoot import Shot, Studio  # noqa: E402


def tell(**event):
    print("ANIFORGE " + json.dumps(event, ensure_ascii=False), flush=True)


def read_job(folder):
    try:
        job = json.loads((folder / "job.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ValueError(f"There is no job.json in {folder}.") from None
    if job.get("format") != "aniforge.job" or job.get("version") != 1:
        raise ValueError("This job was made by another version of AniForge.")
    problems = check_setting(job["setting"]) if "setting" in job else []
    for character in job["characters"]:
        if character["source"]["type"] == "maker":
            problems.extend(check_parts(character["source"]["parts"]))
    if problems:
        raise ValueError("\n".join(problems))
    for shot in job["shots"]:  # these become names of folders
        if not re.fullmatch(r"[\w-]{1,64}", shot["id"]) or not re.fullmatch(r"[0-9a-f]{64}", shot["key"]):
            raise ValueError("The job file is damaged. Start the render again from the app.")
        for file in (shot["mouth"], shot["audio"] and shot["audio"]["file"]):
            if file and not ((folder / file).resolve().is_relative_to(folder) and (folder / file).is_file()):
                raise ValueError(f"{shot['id']}: the file {file} is missing from the job folder.")
    return job


def render_frames(studio, shot, catalogue, place):
    """Every finished frame is kept, so a stopped render goes on where it was."""
    place.mkdir(parents=True, exist_ok=True)
    scene, count = Shot(studio, shot, catalogue), shot["frames"]
    try:
        for number in range(count):
            scene.frame(number)  # also for finished frames, because hair and cloth depend on the frames before
            target = place / f"{number + 1:04d}.png"
            if not target.exists():
                save(studio, target)
            if number % 4 == 3 or number + 1 == count:
                tell(event="shot", shot=shot["id"], frame=number + 1, frames=count)
    finally:
        scene.remove()
    (place / "done.json").write_text(json.dumps({"frames": count}) + "\n", encoding="utf-8")


def render_still(studio, shot, catalogue, target):
    scene = Shot(studio, shot, catalogue)
    try:
        frame = shot["frames"] // 2
        for action in shot["actions"]:
            move = catalogue["moves"][action["move"]]
            if move["kind"] == "gesture":
                # A short gesture may already have ended at the middle of the shot.
                frame = min(shot["frames"] - 1, round((action["start"] + move["seconds"] * .42) * studio.scene.render.fps))
                break
        for number in range(frame + 1):
            scene.frame(number)
        save(studio, target)
    finally:
        scene.remove()


def save(studio, target):
    """A picture gets its real name only when it is complete."""
    part = target.with_name("part.png")
    studio.picture(part)
    part.replace(target)


def render_job(folder):
    folder = folder.resolve()
    job = read_job(folder)
    catalogue = json.loads((HERE.parent / "shared" / "catalogue.json").read_text(encoding="utf-8"))
    out, still, studio = folder / "out" / job["mode"], job["mode"] == "still", None
    out.mkdir(parents=True, exist_ok=True)
    if not still:
        pictures(job, folder)  # tell the user about missing captions now, not after the last frame
    place = {shot["id"]: out / f"{shot['id']}-{shot['key'][:10]}" for shot in job["shots"]}
    for shot in job["shots"]:
        if shot["id"] not in job["render"]:
            continue
        target = place[shot["id"]].with_suffix(".png") if still else place[shot["id"]]
        ready = target.exists() if still else (target / "done.json").exists()
        if not ready:
            studio = studio or Studio(job, folder)
            (render_still if still else render_frames)(studio, shot, catalogue, target)
        tell(event="shot_done", shot=shot["id"], reused=ready)
    if not still and all((one / "done.json").exists() for one in place.values()):
        make_film(job, folder, place, out / "film.mp4")
        tell(event="film_done", file=f"out/{job['mode']}/film.mp4")


def render_character(order, target):
    character = json.loads(order.read_text(encoding="utf-8"))
    if character.get("setting") and check_setting(character["setting"]):
        raise ValueError("Invalid location.")
    if character["source"]["type"] == "maker" and check_parts(character["source"]["parts"]):
        raise ValueError("Invalid design.")
    studio = Studio({"setting": character.get("setting"), "mode": "final", "resolution": [720, 900], "fps": 24, "characters": [character], "style": character.get("style", "cel")}, order.resolve().parent)
    studio.portrait(character["id"])
    save(studio, target.resolve())


def main(arguments):
    try:
        if len(arguments) == 3 and arguments[0] == "--character":
            render_character(Path(arguments[1]), Path(arguments[2]))
        elif len(arguments) == 1:
            render_job(Path(arguments[0]))
        else:
            raise ValueError("Use: render_job.py -- JOB_DIR, or -- --character CHARACTER.json PICTURE.png")
    except (ValueError, OSError) as problem:
        traceback.print_exc()
        tell(event="error", message=str(problem))
        sys.exit(1)
    except Exception as problem:
        traceback.print_exc()
        tell(event="error", message=f"The renderer stopped because of a fault in its code: {type(problem).__name__}: {problem}")
        sys.exit(1)


main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
