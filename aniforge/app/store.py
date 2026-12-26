"""The open project: changes, undo and saving. No window code in here."""

import copy
import json
import math
import re
import shutil
import uuid
from pathlib import Path

from ..config import write_json
from ..shared import formats, continuity
from ..shared.formats import COLOUR, FPS, SAFE_FILE, is_id, is_number
from ..shared.job import build_job, design_inputs, digest
from ..voice.takes import MAX_TAKES, casting_key, saved_voice, said

HOME = Path.home() / "AniForge"
KEEP_UNDO = 100


def _text(value):
    return isinstance(value, str)


def _number(value):
    return is_number(value) and abs(value) < 1e6


def _file(value):
    return _text(value) and SAFE_FILE.fullmatch(value) is not None


def _colour(value):
    return _text(value) and COLOUR.fullmatch(value) is not None


# What a project file must look like before any screen shows it. "?" marks a field that may be missing,
# and (shape,) one that may be null.
# IDs become file names, so a project from somebody else must not smuggle a path in here.
# Everything else, such as an unknown move or a shot that is too long, opens and is listed for the user to correct.
_MENU = formats.CATALOGUE["parts"]
_PARTS = {"portrait?": formats.valid_portrait, "sculpt?": lambda value: not formats.check_sculpt(value), "body?": _text, "hair?": _text, "outfit?": _text, "pieces?": [_text],
          **{f"{name}?": _number for name in _MENU["sliders"]}, **{f"{name}?": _colour for name in _MENU["colours"]}}
_SOURCE = {"type": _text, "plan?": lambda p: not formats.check_build(p), "parts?": _PARTS, "file?": _file, "name?": (_text,), "licence?": [[_text]], "missing_faces?": [_text]}
_TAKE = {"id": _text, "file": _file, "mouth": _file, "seconds": _number, "check?": ({},)}
_ACTION = {"who": is_id, "move": _text, "start": _number, "target?": (is_id,)}
_CAST = {"key": _text, "speaker": _text, "pitch": lambda n: _number(n) and -.25 <= n <= .25,
         "pace": lambda n: _number(n) and .75 <= n <= 1.25, "language?": _text, "model?": _text}
PROJECT = {
    "history?": [continuity.valid],
    "proposals?": [{"event": continuity.valid, "basis": _text, "accepted": lambda b: type(b) is bool}],
    "series_cast?": [is_id],
    "series?": lambda value: _text(value) and bool(re.fullmatch("[0-9a-f]{32}", value)),
    "episode?": lambda value: type(value) is int and value > 0,
    "revision?": lambda value: type(value) is int and value >= 0,
    "title": _text, "seed": lambda value: type(value) is int, "max_seconds": _number, "idea": _text, "style?": _text, "setting?": lambda s: not formats.check_setting(s),
    "characters": [{"id": is_id, "name": _text, "language": _text, "description?": _text, "voices?": {}, "voice_brief?": _text,
                    "cast?": _CAST, "casts?": lambda d: isinstance(d, dict) and all(_wrong(v, _CAST) is None for v in d.values()),
                    "audition?": {"file": _file, "cast": _CAST, "brief": _text},
                    "rejected_voices?": lambda d: isinstance(d, dict) and all(_wrong(v, [_text]) is None for v in d.values()), "source?": (_SOURCE,)}],
    "lines": [{"id": is_id, "who": is_id, "direction": _text, "sound": (_text,), "text": _text, "meaning": _text,
               "takes?": [_TAKE], "previous_takes?": [_TAKE], "take?": (_text,)}],
    "shots": [{"id": is_id, "seconds": _number, "camera": _text, "line?": (is_id,), "line_start?": _number, "strength?": _number,
               "visible?": [is_id], "marks?": lambda marks: isinstance(marks, dict) and all(
                   is_id(i) and _wrong(m, {"x": _number, "y": _number, "yaw": _number, "look?": (is_id,)}) is None
                   for i, m in marks.items()),
               "cinematic?": lambda value: type(value) is bool, "look?": _text, "expressions?": {},
               "exchange?": ({"giver": is_id, "receiver": is_id},), "focus_on?": (_text,), "story_time?": _number,
               "actions?": [_ACTION], "effects?": [_text]}],
}


def _wrong(value, shape):
    """The place of the first thing that does not fit the shape, or None if everything fits."""
    if isinstance(shape, tuple):
        return None if value is None else _wrong(value, shape[0])
    if isinstance(shape, dict):
        if not isinstance(value, dict):
            return ()
        missing = next((name for name in shape if not name.endswith("?") and name not in value), None)
        if missing:
            return (missing,)
        parts = [(name.rstrip("?"), value[name.rstrip("?")], inner) for name, inner in shape.items() if name.rstrip("?") in value]
    elif isinstance(shape, list):
        if not isinstance(value, list):
            return ()
        parts = [(number, item, shape[0]) for number, item in enumerate(value, 1)]
    else:
        return None if shape(value) else ()
    return next(((name, *place) for name, item, inner in parts if (place := _wrong(item, inner)) is not None), None)


def _read(folder):
    try:
        project = json.loads((folder / "project.json").read_text(encoding="utf-8"))
    except (ValueError, RecursionError):
        raise ValueError("Its project.json is damaged.") from None
    if not isinstance(project, dict) or project.get("format") != "aniforge.project" or project.get("version") != 1:
        raise ValueError("This folder does not hold an AniForge project.")
    place = _wrong(project, PROJECT)
    if place is not None:
        raise ValueError(f"Its project.json is damaged at: {', '.join(map(str, place))}.")
    return project


def recent(home=None, most=6):
    """The user's projects, the latest first, as (title, folder). A damaged one is left out."""
    found = []
    for file in (home or HOME).glob("*/project.json"):
        try:
            found.append((file.stat().st_mtime, json.loads(file.read_text(encoding="utf-8"))["title"], file.parent))
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            continue
    return [(str(title), folder) for _, title, folder in sorted(found, key=lambda item: item[0], reverse=True)[:most]]


class Store:
    def __init__(self, folder=None, home=None):
        """A new project gets its folder in `home` when there is something to save."""
        self.folder, self.home = Path(folder) if folder else None, home
        self.project = _read(self.folder) if folder else formats.new_project(seed=uuid.uuid4().int % 2**31)
        self._undo, self._redo = [], []

    @classmethod
    def copy_of(cls, source, home=None):
        """Samples are opened as a copy, so the originals never change."""
        target = _free_folder(home or HOME, Path(source).name)
        shutil.copytree(source, target)
        return cls(target)

    def place(self, home=None):
        """The project folder. A new project gets one with its first change."""
        if self.folder is None:
            self.folder = _free_folder(home or self.home or HOME, self.project["title"])
            self.folder.mkdir(parents=True)
        return self.folder

    def name_folder(self):
        """The folder of a new project is made before the project has a title. This gives it the title's name later."""
        if self.folder and re.fullmatch(r"untitled(-\d+)?", self.folder.name):
            try:
                self.folder = self.folder.rename(_free_folder(self.folder.parent, self.project["title"]))
            except OSError:
                pass  # Windows does not rename a folder that is in use. The old name works as well.

    def save(self):
        write_json(self.place() / "project.json", self.project)

    def apply(self, project):
        """Replace the project with a changed copy, save it, and remember the old one."""
        invalid = _wrong(project, PROJECT)
        if invalid is not None:
            raise ValueError(f"Cannot save invalid project data at {', '.join(map(str, invalid))}.")
        if project.get("proposals") and any(p["basis"] != continuity.basis(project) for p in project["proposals"]):
            project = {**project, "proposals": []}
        if project == self.project:
            return False
        write_json(self.place() / "project.json", project)
        self._undo = [*self._undo[-KEEP_UNDO:], self.project]
        self._redo.clear()
        self.project = project
        return True

    def _step(self, source, target):
        if source:
            target.append(self.project)
            self.project = source.pop()
            self.save()

    def undo(self):
        self._step(self._undo, self._redo)

    def redo(self):
        self._step(self._redo, self._undo)

    can_undo = property(lambda self: bool(self._undo))
    can_redo = property(lambda self: bool(self._redo))

    # --- reading ---

    def shot(self, shot_id):
        return next((s for s in self.project["shots"] if s["id"] == shot_id), None)

    def line(self, line_id):
        return next((l for l in self.project["lines"] if l["id"] == line_id), None)

    def problems(self):
        return formats.check_project(self.project) if self.project["shots"] else []

    def lines_without_voice(self):
        return [line["id"] for line in self.project["lines"] if not formats.chosen_take(line)]

    # --- changes ---

    def change_shot(self, shot_id, **values):
        """A film that the user makes longer by hand may be longer than the script was allowed to be."""
        shots = [{**s, **values} if s["id"] == shot_id else s for s in self.project["shots"]]
        total = round(sum(s["seconds"] for s in shots), 4)
        return self.apply({**self.project, "shots": shots, "max_seconds": max(self.project["max_seconds"], total) if "seconds" in values else self.project["max_seconds"]})

    def change_character(self, character_id, **values):
        people = [{**c, **values} if c["id"] == character_id else c for c in self.project["characters"]]
        old = next(c for c in self.project["characters"] if c["id"] == character_id)
        project = {**self.project, "characters": people}
        if any(k in values and old.get(k, "") != values[k] for k in ("language", "voice_brief")):
            for person in people:
                if person["id"] == character_id:
                    person.pop("audition", None)
            def switch(line):
                if line["who"] != character_id:
                    return line
                archived = [*line.get("previous_takes", []), *line.get("takes", [])]
                return {**line, "take": None, "takes": [], "previous_takes": archived}
            project["lines"] = [switch(line) for line in project["lines"]]
        return self.apply(project)

    def add_take(self, line_id, take):
        """The new version is used at once. Only the last three are listed. Files stay, so undo always works."""
        def update(line):
            if line["id"] != line_id:
                return line
            current = [t for t in line.get("takes", []) if t.get("said") == said(line)]
            fits = take["said"] == said(line)  # the words may have changed while the voice was being made
            if not fits:
                return line
            keep = current[-(MAX_TAKES - 1):]
            archive = [*line.get("previous_takes", []), *(t for t in line.get("takes", []) if t not in keep)]
            return {**line, "takes": [*keep, take], "take": take["id"], "previous_takes": archive}
        people = self.project["characters"]
        if "cast" in take:
            line = self.line(line_id)
            if not line or take["said"] != said(line):
                return False
            person = next(c for c in people if c["id"] == line["who"])
            if casting_key(person, take["model"]) != take["cast"]["key"]:
                return False
            saved = saved_voice(person, take["model"])
            if take.get("voice_brief", "") != person.get("voice_brief", "") or saved and saved["speaker"] != take["cast"]["speaker"]:
                return False
            casts = {**person.get("casts", {}), take["cast"]["key"]: take["cast"]}
            people = [{**c, "cast": take["cast"], "casts": casts} if c == person else c for c in people]
        return self.apply({**self.project, "characters": people, "lines": [update(line) for line in self.project["lines"]]})

    def use_take(self, line_id, take_id):
        lines = [{**l, "take": take_id} if l["id"] == line_id else l for l in self.project["lines"]]
        return self.apply({**self.project, "lines": lines})

    def lengthen_shot(self, shot_id, needed):
        """Long enough for the speech and a short breath after it."""
        seconds = min(formats.MAX_SHOT, math.ceil((needed + 0.25) * FPS) / FPS)
        extra = seconds - self.shot(shot_id)["seconds"]
        total = sum(s["seconds"] for s in self.project["shots"]) + extra
        project = copy.deepcopy(self.project)
        next(s for s in project["shots"] if s["id"] == shot_id)["seconds"] = round(seconds, 4)
        project["max_seconds"] = max(project["max_seconds"], round(total, 4))
        return self.apply(project)

    # --- rendering ---

    @property
    def job_folder(self):
        return self.place() / "render"

    def build(self, mode, shots=None, *, memory=None):
        return build_job(self.place(), self.job_folder, mode, shots, memory=memory)

    def finished(self, job):
        """IDs of the shots whose pictures for exactly this version are already on disk."""
        out = self.job_folder / job["output"] / job["mode"]
        done = lambda s: (out / f"{s['id']}-{s['key'][:10]}.png" if job["mode"] == "still" else out / f"{s['id']}-{s['key'][:10]}" / "done.json").exists()
        return {s["id"] for s in job["shots"] if done(s)}

    # What was drawn from which version of the project, so that the app can tell when a picture or the film is old.

    def _marks(self):
        try:
            marks = json.loads((self.folder / "render/made.json").read_text(encoding="utf-8"))
            return {"film": dict(marks["film"]), "shots": {shot: {"mark": str(m["mark"]), "file": str(m["file"])} for shot, m in marks.get("shots", {}).items()}}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return {"film": {}, "shots": {}}

    @staticmethod
    def _mark(project, shot_id=None):
        """A short name for everything that changes the film, or one shot of it."""
        shots = [s for s in project["shots"] if shot_id in (None, s["id"])]
        lines = [l for l in project["lines"] if shot_id is None or any(s.get("line") == l["id"] for s in shots)]
        cast = {c["id"]: c for c in project["characters"]}
        design = [[continuity.actor_for_shot(project, shot, {"id": i, "source": cast.get(i, {}).get("source")})
                   for i in formats.visible_ids(shot, project["characters"])] for shot in shots]
        style = project.get("style", formats.DEFAULT_STYLE) if any("look" not in s for s in shots) else formats.DEFAULT_STYLE
        return digest([project["title"] if shot_id is None else "", style, project["seed"],
                       shots, lines, design, *design_inputs({**project, "shots": shots})])[:16]

    def remember_made(self, project, job):
        """`project` is what Blender was given. The user may have gone on changing it since then."""
        marks, out = self._marks(), f"{job['output']}/{job['mode']}"
        for shot in job["shots"]:
            if "render" in job and shot["id"] not in job["render"]:
                continue
            place = f"{out}/{shot['id']}-{shot['key'][:10]}"
            marks["shots"][shot["id"]] = {"mark": self._mark(project, shot["id"]), "file": f"{place}.png" if job["mode"] == "still" else f"{place}/{shot['frames'] // 2 + 1:04}.png"}
        if job["mode"] != "still" and ("render" not in job or len(self.finished(job)) == len(job["shots"])):
            marks["film"][job["mode"]] = self._mark(project)
        write_json(self.job_folder / "made.json", marks)

    def film(self, mode=None):
        """The newest finished film, also from an earlier day, or None."""
        films = [self.folder / "render/out" / mode / "film.mp4" for mode in ([mode] if mode else ("preview", "final"))] if self.folder else []
        return max((f for f in films if f.is_file()), key=lambda f: f.stat().st_mtime, default=None)

    def film_is_current(self, mode=None):
        film = self.film(mode)
        return film is not None and self._marks()["film"].get(film.parent.name) == self._mark(self.project)

    def picture(self, shot_id):
        """(the last picture that was drawn of a shot or None, it shows the shot as it is now). The film counts too: its middle picture is taken."""
        render = self.folder / "render" if self.folder else None
        made = self._marks()["shots"].get(shot_id) if render else None
        if made and (render / made["file"]).is_file() and (render / made["file"]).resolve().is_relative_to(render.resolve()):
            return render / made["file"], made["mark"] == self._mark(self.project, shot_id)
        if not render:
            return None, False
        films = [frames[len(frames) // 2] for frames in (sorted(f.glob("*.png")) for f in render.glob(f"out/*/{shot_id}-*/")) if frames]
        return max([*render.glob(f"out/still/{shot_id}-*.png"), *films], key=lambda p: p.stat().st_mtime, default=None), self.film_is_current()


def poster(folder):
    """A picture for a film in a list, or None."""
    folder = Path(folder)
    found = [*folder.glob("render/out/still/*.png"), *folder.glob("render/out/*/*/0024.png"), *folder.glob("characters/*.png")]
    return found[0] if found else None


def _free_folder(home, title):
    plain = "".join(c if c.isascii() and c.isalnum() else "-" for c in title.lower()).strip("-")
    plain = "-".join(filter(None, plain.split("-")))[:40] or "film"
    number, folder = 1, Path(home) / plain
    while folder.exists():
        number += 1
        folder = Path(home) / f"{plain}-{number}"
    return folder
