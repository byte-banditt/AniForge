"""Turns a project folder into a job folder: the line between the two laptops.

    python -m aniforge.shared.job PROJECT_DIR JOB_DIR [--mode final] [--shots shot_01 shot_02]

The job folder is complete on its own, so it can be copied to the other laptop.
Rebuilding a job keeps JOB_DIR/out, so finished shots are reused.
CONTRACT.md describes what the renderer must do with it.
"""

import argparse
import ctypes
import os
import hashlib
import json
import shutil
import wave
from pathlib import Path

from . import continuity
from .formats import CATALOGUE, DEFAULT_STYLE, FPS, check_project, chosen_take, full_shot, shot_frames, visible_ids

MODES = {"still": (640, 360), "preview": (640, 360), "final": (1920, 1080)}


class JobError(ValueError):
    """The project cannot be rendered yet. The message lists every reason."""


def load_project(folder):
    return json.loads((Path(folder) / "project.json").read_text(encoding="utf-8"))


def design_inputs(project):
    """The app's freshness check and the renderer cache share the same design revision."""
    if "setting" in project:
        return ["location-v2", project["setting"]]
    if any(CATALOGUE["moves"].get(a["move"], {}).get("kind") == "gesture"
           for shot in project["shots"] for a in shot.get("actions", [])):
        return ["articulated-hands"]
    return []


def digest(data):
    if not isinstance(data, bytes):
        data = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(data).hexdigest()


def wav_seconds(path):
    with wave.open(str(path), "rb") as audio:
        return audio.getnframes() / audio.getframerate()


def _inside(folder, name):
    """A file named in project.json, refused if it points outside the project folder."""
    path = (Path(folder) / name).resolve()
    if not path.is_relative_to(Path(folder).resolve()) or not path.is_file():
        raise JobError(f"Missing file: {name}")
    return path


def _copy_in(source, job_dir, kind):
    """Copy under a name made from the content, so a changed file never hides behind an old name."""
    data = source.read_bytes()
    name = f"{kind}/{source.stem}-{digest(data)[:10]}{source.suffix.lower()}"
    target = job_dir / name
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return name


def focus(shot, line, characters):
    """Who the camera looks at: the speaker, else whoever acts first, else everyone."""
    if shot.get("focus_on"):
        return [shot["exchange"]["giver"] if shot["focus_on"] == "@letter" else shot["focus_on"]]
    if line:
        return [line["who"]]
    if shot["camera"] == "pull_back_slow" and "visible" in shot:
        return [c["id"] for c in characters]
    if shot["actions"]:
        first = min(shot["actions"], key=lambda action: action["start"])
        return [first["who"]] + ([first["target"]] if first.get("target") else [])
    return [character["id"] for character in characters]


def available_mb():
    if os.name == "nt":
        class Memory(ctypes.Structure):
            _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32),
                        ("total", ctypes.c_uint64), ("available", ctypes.c_uint64), ("unused", ctypes.c_uint64 * 5)]
        status = Memory()
        status.length = ctypes.sizeof(status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return status.available // 1048576
    elif hasattr(os, "sysconf") and "SC_AVPHYS_PAGES" in os.sysconf_names:
        return os.sysconf("SC_AVPHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") // 1048576
    return 4096


def preview_detail(count, memory):
    if memory < 384 + 60 * count:
        return "storyboard"
    if count >= 8 or memory < 1024 + 250 * count:
        return "light"
    return "full"


def build_job(project_dir, job_dir, mode="preview", shots=None, *, memory=None, directions=None, board=False):
    project_dir, job_dir = Path(project_dir), Path(job_dir)
    project = load_project(project_dir)
    problems = check_project(project)
    if problems:
        raise JobError("\n".join(problems))
    if mode not in MODES:
        raise JobError(f"Unknown mode {mode!r}.")
    wanted = [shot["id"] for shot in project["shots"]] if shots is None else list(shots)
    unknown = set(wanted) - {shot["id"] for shot in project["shots"]}
    if unknown:
        raise JobError(f"Unknown shot(s): {', '.join(sorted(unknown))}")

    required = {i for shot in project["shots"] for i in visible_ids(shot, project["characters"])}
    missing = [c["id"] for c in project["characters"] if c["id"] in required and not c.get("source")]
    if missing:
        raise JobError(f"{', '.join(missing)} has not been made or imported yet.")
    detail = {}
    if mode in ("preview", "still"):
        memory = 4096 if memory is None else memory
        detail = {s["id"]: preview_detail(len(visible_ids(s, project["characters"])), memory) for s in project["shots"]}
        if board:
            # A timed board needs a movie even at the lowest preview budget.
            detail = {key: "light" if value == "storyboard" else value for key, value in detail.items()}
        elif mode == "preview" and any(detail[i] == "storyboard" for i in wanted):
            mode = "still"
    # Inputs are rebuilt each time. Only out/ holds finished work, and it is kept.
    for kind in ("audio", "mouth", "characters"):
        shutil.rmtree(job_dir / kind, ignore_errors=True)

    characters = []
    for character in project["characters"]:
        if character["id"] not in required:
            continue
        source = dict(character["source"])
        if source["type"] == "vrm":
            source["file"] = _copy_in(_inside(project_dir, source["file"]), job_dir, "characters")
        characters.append({"id": character["id"], "name": character["name"], "source": source})

    lines = {line["id"]: line for line in project["lines"]}
    style = project.get("style", DEFAULT_STYLE)
    cast = {c["id"]: c for c in characters}
    job_shots, first_frame = [], 0
    for shot in map(full_shot, project["shots"]):
        line = lines.get(shot["line"])
        take = chosen_take(line) if line else None
        if line and not take and mode != "still":
            raise JobError(f"{line['id']} has no voice yet.")
        visible = [continuity.actor_for_shot(project, shot, cast[i]) for i in visible_ids(shot, characters)]
        entry = {**shot, "frames": shot_frames(shot), "focus": focus(shot, line, visible),
                 "direction": line["direction"] if line else None,
                 # Each shot has its own seed, so changing one never moves the rain in another.
                 "seed": int(digest([project["seed"], shot["id"]])[:8], 16)}
        if directions is not None:
            entry["direction_notes"] = directions[shot["id"]]
            entry["board"] = board
        patches = {c["id"]: c["eye_patch"] for c in visible if "eye_patch" in c}
        if patches:
            entry["eye_patches"] = patches
        if shot.get("cinematic") and {"rain", "rain_slow"}.intersection(shot["effects"]):
            entry["wet_surface_version"] = 1
        if shot.get("exchange"):
            entry["exchange_version"] = 3 if shot.get("cinematic") else 2
        if line and shot.get("focus_on"):
            entry["speaker"] = line["who"]
        if take:
            audio, mouth = _inside(project_dir, take["file"]), _inside(project_dir, take["mouth"])
            entry["mouth"] = _copy_in(mouth, job_dir, "mouth")
            sound = {"file": _copy_in(audio, job_dir, "audio"), "seconds": round(wav_seconds(audio), 4)}
        else:
            entry["mouth"] = sound = None
        # The key covers everything that changes the pictures. Same key: the finished frames are reused.
        if detail.get(shot["id"], "full") != "full":
            entry["detail"] = detail[shot["id"]]
        inputs = design_inputs({**project, "shots": [shot]})
        # An explicit shot look already lives in the entry and overrides the project look.
        styled = [] if "look" in shot or style == DEFAULT_STYLE else [style]
        def frame_key(candidate):
            return digest([1, mode, MODES[mode], CATALOGUE["version"], visible, candidate, *styled, *inputs])

        # A change in free RAM alone should not discard finished previews. Prefer full
        # detail when both exist. A new shot still gets the current hardware budget.
        if mode == "preview":
            for level in ("full", "light"):
                candidate = dict(entry)
                candidate.pop("detail", None)
                if level == "light":
                    candidate["detail"] = level
                cached = job_dir / "out" / mode / f"{shot['id']}-{frame_key(candidate)[:10]}"
                if (cached / "done.json").is_file():
                    entry = candidate
                    break
        entry["key"] = frame_key(entry)
        entry.update(first_frame=first_frame, audio=sound, caption=line["text"] if line else entry.get("direction_notes", {}).get("dialogue") or None)
        first_frame += entry["frames"]
        job_shots.append(entry)

    job = {"format": "aniforge.job", "version": 1, "title": project["title"], "mode": mode, "style": style, "fps": FPS,
           "resolution": list(MODES[mode]), "frames": first_frame, "characters": characters,
           "shots": job_shots, "render": wanted, "output": "out"}
    if "setting" in project:
        job["setting"] = project["setting"]
    job_dir.mkdir(parents=True, exist_ok=True)
    (job_dir / "job.json").write_text(json.dumps(job, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return job


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build a job folder from a project folder.")
    parser.add_argument("project_dir")
    parser.add_argument("job_dir")
    parser.add_argument("--mode", choices=MODES, default="preview")
    parser.add_argument("--shots", nargs="+")
    options = parser.parse_args()
    try:
        built = build_job(options.project_dir, options.job_dir, options.mode, options.shots)
    except JobError as error:
        raise SystemExit(f"Cannot build the job:\n{error}")
    print(f"{len(built['render'])} shot(s), {built['frames']} frames in the film, mode {built['mode']}.")
