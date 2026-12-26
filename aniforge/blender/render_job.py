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

from design import check_design  # noqa: E402
from formats import check_setting, check_parts, check_build  # noqa: E402
from film import make_film, pictures  # noqa: E402
from moves import VERSION  # noqa: E402
from shoot import Shot, Studio, featured  # noqa: E402


def tell(**event):
    print("ANIFORGE " + json.dumps(event, ensure_ascii=False), flush=True)


def read_job(folder):
    try:
        job = json.loads((folder / "job.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ValueError(f"There is no job.json in {folder}.") from None
    if job.get("format") != "aniforge.job" or job.get("version") != 1:
        raise ValueError("This job was made by another version of AniForge.")
    if job.get("mode") not in ("still", "preview", "final"):
        raise ValueError("Unknown render mode.")
    problems = check_setting(job["setting"]) if "setting" in job else []
    for character in job["characters"]:
        if character["source"]["type"] == "vrm":
            path = (folder / character["source"]["file"]).resolve()
            if not path.is_relative_to(folder) or path.suffix.lower() != ".vrm" or not path.is_file():
                raise ValueError("A model is missing or outside the job.")
        if character["source"]["type"] == "maker":
            problems.extend(check_parts(character["source"]["parts"]))
        elif character["source"]["type"] == "build":
            problems.extend(check_build(character["source"].get("plan")))
        elif character["source"]["type"] == "design":
            problems.extend(check_design(character["source"].get("design")))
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
    performance = None
    if "direction_notes" in shot:
        from performance import Performance
        performance = Performance(scene)
    try:
        for number in range(count):
            if performance:
                studio.scene.frame_set(number + 1)
            scene.frame(number)  # also for finished frames, because hair and cloth depend on the frames before
            if performance:
                performance.frame(number)
            if shot.get("board") and number not in (0, count // 2, count - 1):
                continue
            target = place / f"{number + 1:04d}.png"
            if not target.exists():
                save(studio, target)
            if number % 4 == 3 or number + 1 == count:
                tell(event="shot", shot=shot["id"], frame=number + 1, frames=count)
        if performance:
            performance.save(place)
    finally:
        scene.remove()
    (place / "done.json").write_text(json.dumps({"frames": count, "moves": VERSION}) + "\n", encoding="utf-8")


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


def outdated(place):
    """A draft drawn with older moves is drawn again. A final film keeps its pictures, because somebody has approved them."""
    done = place / "done.json"
    if not done.exists() or json.loads(done.read_text(encoding="utf-8")).get("moves") == VERSION:
        return False
    done.unlink()
    for picture in place.glob("[0-9][0-9][0-9][0-9].png"):
        picture.unlink()
    return True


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
        if job["mode"] == "preview" and outdated(target):
            ready = False
        if ready and not still and "direction_notes" in shot:
            count = shot["frames"]
            numbers = (1, count//2 + 1, count) if shot["board"] else range(1, count + 1)
            ready = (target / "take.blend").is_file() and (target / "checks.json").is_file() and all((target / f"{i:04d}.png").is_file() for i in numbers)
        if not ready:
            cast = {c["id"]: c for c in job["characters"]}
            visible = shot.get("visible", list(cast))
            gesture = any(catalogue["moves"][a["move"]]["kind"] == "gesture" for a in shot["actions"])
            important = featured(shot)
            rain = bool({"rain", "rain_slow"}.intersection(shot["effects"]))
            notes = shot.get("direction_notes")
            signature = (shot["id"] if notes else None, visible, rain, shot.get("cinematic"), shot.get("look"), shot.get("eye_patches"),
                         gesture or bool(job.get("setting")), shot.get("detail"), important if shot.get("detail") else None)
            if studio is None or studio.signature != signature:
                if studio is not None:
                    import bpy
                    bpy.ops.wm.read_factory_settings(use_empty=False)
                setting = notes["world"]["set"] if notes else job.get("setting")
                if setting:
                    issues = check_setting(setting)
                    if issues:
                        raise ValueError(issues[0])
                studio = Studio(dict(job, setting=setting, style=shot.get("look", job.get("style", "cel")), characters=[cast[i] for i in visible], shots=[shot]), folder)
                studio.signature = signature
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
    if character["source"]["type"] == "design" and check_design(character["source"].get("design")):
        raise ValueError("Invalid design.")
    studio = Studio({"setting": character.get("setting"), "mode": "final", "resolution": [720, 900], "fps": 24, "characters": [character], "style": character.get("style", "cel")}, order.resolve().parent)
    studio.portrait(character["id"])
    save(studio, target.resolve())


def build_views(order, folder):
    """Only a fresh plan can produce a rig. No scripts or files from model output are opened."""
    character = json.loads(order.read_text(encoding="utf-8"))
    maker = character["source"].get("type") == "maker"
    if maker:
        if check_parts(character["source"].get("parts")):
            raise ValueError("Invalid fitted character.")
    elif character["source"].get("type") == "design":
        if check_design(character["source"].get("design")):
            raise ValueError("Invalid design.")
    elif character["source"].get("type") != "build" or check_build(character["source"].get("plan")):
        raise ValueError("Invalid character construction plan.")
    folder.mkdir(parents=True, exist_ok=True)
    fitting = character.get("director_wardrobe") if maker else None
    shots = [dict(cinematic=True, actions=[], direction_notes=dict(wardrobe={character["id"]:fitting}))] if fitting else []
    studio = Studio({"mode": "still", "resolution": [600, 600], "fps": 24, "turntable": True, "shots":shots,
                     "characters": [character], "style": character.get("style", "cel")}, folder)
    views = [("front", 0), ("side", 90), ("back", 180), ("angle", 32)]
    if fitting:
        from performance import wardrobe
        wardrobe(studio.people[character["id"]], fitting)
        views.append(("reverse", -90))
    for name, angle in views:
        studio.portrait(character["id"], angle)
        save(studio, folder / f"{name}.png")
    if fitting:
        for name, angle in (("face",0),("turn",45),("profile",80)):
            studio.close_portrait(character["id"],angle)
            save(studio,folder / f"{name}.png")
        studio.camera.data.dof.use_dof = False
    import bpy
    studio.portrait(character["id"], 0)
    studio.scene.render.filepath = "//renders/"
    actor = studio.people[character["id"]]
    if maker:
        actor.expression_keys()
    rig = actor.armature
    rig.show_in_front = not maker
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.wm.save_as_mainfile(filepath=str(folder / "character.blend"), compress=True)


def main(arguments):
    try:
        if len(arguments) == 3 and arguments[0] == "--build":
            build_views(Path(arguments[1]).resolve(), Path(arguments[2]).resolve())
        elif len(arguments) == 3 and arguments[0] == "--character":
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
