"""The open project: changes, undo and saving. No window code in here."""

import copy
import json
import math
import shutil
import uuid
from pathlib import Path

from ..config import write_json
from ..shared import formats
from ..shared.formats import FPS
from ..shared.job import build_job
from ..voice.takes import MAX_TAKES, said

HOME = Path.home() / "AniForge"
KEEP_UNDO = 100


class Store:
    def __init__(self, folder=None):
        self.folder = Path(folder) if folder else None
        self.project = json.loads((self.folder / "project.json").read_text(encoding="utf-8")) if folder else formats.new_project(seed=uuid.uuid4().int % 2**31)
        if self.project.get("format") != "aniforge.project" or self.project.get("version") != 1:
            raise ValueError("This folder does not hold an AniForge project.")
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
            self.folder = _free_folder(home or HOME, self.project["title"])
            self.folder.mkdir(parents=True)
        return self.folder

    def save(self):
        write_json(self.place() / "project.json", self.project)

    def apply(self, project):
        """Replace the project with a changed copy, save it, and remember the old one."""
        if project == self.project:
            return False
        self._undo = [*self._undo[-KEEP_UNDO:], self.project]
        self._redo.clear()
        self.project = project
        self.save()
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
        shots = [{**s, **values} if s["id"] == shot_id else s for s in self.project["shots"]]
        return self.apply({**self.project, "shots": shots})

    def change_character(self, character_id, **values):
        people = [{**c, **values} if c["id"] == character_id else c for c in self.project["characters"]]
        return self.apply({**self.project, "characters": people})

    def add_take(self, line_id, take):
        """The new version is used at once. Only the last three are listed. Files stay, so undo always works."""
        def update(line):
            if line["id"] != line_id:
                return line
            current = [t for t in line.get("takes", []) if t.get("said") == said(line)]
            fits = take["said"] == said(line)  # the words may have changed while the voice was being made
            return {**line, "takes": [*current[-(MAX_TAKES - 1):], take], "take": take["id"]} if fits else line
        return self.apply({**self.project, "lines": [update(line) for line in self.project["lines"]]})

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

    def build(self, mode, shots=None):
        return build_job(self.place(), self.job_folder, mode, shots)

    def finished(self, job):
        """IDs of the shots whose pictures for exactly this version are already on disk."""
        out = self.job_folder / job["output"] / job["mode"]
        done = lambda s: (out / f"{s['id']}-{s['key'][:10]}.png" if job["mode"] == "still" else out / f"{s['id']}-{s['key'][:10]}" / "done.json").exists()
        return {s["id"] for s in job["shots"] if done(s)}

    def still(self, shot_id):
        """The newest still of a shot, or None. It may show an older version of the shot."""
        folder = self.folder and self.folder / "render/out/still"
        pictures = sorted(folder.glob(f"{shot_id}-*.png"), key=lambda p: p.stat().st_mtime) if folder and folder.is_dir() else []
        return pictures[-1] if pictures else None


def _free_folder(home, title):
    plain = "".join(c if c.isascii() and c.isalnum() else "-" for c in title.lower()).strip("-")
    plain = "-".join(filter(None, plain.split("-")))[:40] or "film"
    number, folder = 1, Path(home) / plain
    while folder.exists():
        number += 1
        folder = Path(home) / f"{plain}-{number}"
    return folder
