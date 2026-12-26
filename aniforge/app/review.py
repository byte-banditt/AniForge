"""Private director drafts, immutable approval evidence and local production."""
import hashlib
import json
import shutil
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from PySide6.QtCore import QLockFile

from ..config import write_json
from ..shared.formats import is_id
from ..shared.job import available_mb, build_job, digest
from .captions import draw_captions
from .direction import RENDER_VERSION, changes, compile_cut, designs, identity, plan
from .series import database
from .store import Store

VIEWS = ("front", "side", "back", "reverse", "angle", "face", "turn", "profile")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def movie_digest(path):
    with path.open("rb") as movie:
        return hashlib.file_digest(movie, "sha256").hexdigest()


def latest(db, series):
    db.execute("""CREATE TABLE IF NOT EXISTS direction (
        series TEXT, revision INTEGER, data TEXT, PRIMARY KEY(series, revision))""")
    row = db.execute("SELECT data FROM direction WHERE series=? ORDER BY revision DESC LIMIT 1", (series,)).fetchone()
    return json.loads(row[0]) if row else dict(revision=0, past=[], library={})


class Review:
    def __init__(self, home, store):
        self.home = home
        self.series = store.project.get("series")
        self.root = store.place() / ".director"
        if not self.root.resolve().is_relative_to(store.folder.resolve()):
            raise ValueError("Unsafe director folder.")
        self.root.mkdir(exist_ok=True)
        for path in self.root.rglob("*"):
            if path.is_symlink() or getattr(path,"is_junction",lambda:False)():
                raise ValueError("Director folders must contain local files only.")
        self.file = self.root / "draft.json"
        self.data = read(self.file) if self.file.exists() else {}
        self.series = self.data.get("series") or self.series or uuid4().hex
        self.basis = digest(self.data)

    @contextmanager
    def writing(self):
        lock = QLockFile(str(self.root / "draft.lock"))
        lock.setStaleLockTime(0)
        if not lock.tryLock(0):
            raise ValueError("Director is busy in another window.")
        try:
            stored = read(self.file) if self.file.exists() else {}
            if self.basis != digest(stored):
                raise ValueError("Draft changed. Reopen it before continuing.")
            try:
                yield
                write_json(self.file, self.data)
                self.basis = digest(self.data)
            except Exception:
                self.data = stored
                raise
        finally:
            lock.unlock()

    def start(self, interview, label="Creator"):
        with self.writing(), database(self.home) as db:
            previous = self.data.get("last_final")
            snapshot = latest(db,self.series)
            self.data = dict(series=self.series, interview=interview, review_by=label,
                             base=snapshot["revision"], past=snapshot["past"])
            if previous:
                self.data["last_final"] = previous

    def sequel(self, prompt):
        from .direction import interview
        self.check()
        self.verify_board()
        previous = self.data["interview"]
        new = interview(prompt,previous["languages"],previous["style"])
        store = Store(home=self.home)
        store.apply(dict(store.project, title=prompt[:55], idea=prompt))
        store.name_folder()
        review = Review(self.home,store)
        review.series = self.series
        review.start(new,self.data["review_by"])
        return store

    def save_interview(self, interview):
        with self.writing():
            self.data["interview"] = deepcopy(interview)
            for key in ("plan", "plan_ok", "board", "cut_ok", "proposal"):
                self.data.pop(key, None)

    def prepare(self):
        with database(self.home) as db:
            library = latest(db,self.series)["library"]
        result = plan(self.data["interview"], library)
        # A sequel begins after the most recent reviewed change. Individual beats
        # remain editable, so an earlier story time can still be a flashback.
        offset = max((e["time"] for e in self.data["past"]),default=0)
        for shot in result["shots"]:
            shot["story_time"] += offset
        for event in result["events"]:
            event["time"] += offset
        self.revise(result)
        return result

    def revise(self, new):
        with self.writing():
            self.data["plan"] = deepcopy(new)
            for key in ("plan_ok", "board", "cut_ok", "proposal"):
                self.data.pop(key, None)

    def inspect_actor(self, blender, draft, index):
        """Build an isolated fitting from the editor without altering any approval."""
        project, _ = compile_cut(draft, self.data["past"])
        actor = project["characters"][index]
        if actor["source"]["type"] != "maker":
            raise ValueError("Use the Character Workshop for constructed actors.")
        order = dict(id=actor["id"], source=actor["source"], style=project["style"],
                     director_wardrobe=designs([actor])[actor["id"]])
        parent = self.root / "fittings" / digest([RENDER_VERSION,actor["id"],project["style"]])
        target = parent / digest(order)
        with self.writing():
            parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                with TemporaryDirectory(dir=parent) as temp:
                    folder = Path(temp) / "views"
                    write_json(folder / "order.json", order)
                    blender.run("--build", folder / "order.json", folder)
                    if not all((folder / file).is_file() for file in ["character.blend", *(v+".png" for v in VIEWS)]):
                        raise ValueError("Incomplete fitting. Try rendering the views again.")
                    folder.rename(target)
            older = sorted((p for p in parent.iterdir() if p != target and (p/"order.json").is_file()),
                           key=lambda p:p.stat().st_mtime, reverse=True)
        return target, older

    def check(self, approved=True):
        with database(self.home) as db:
            if latest(db,self.series)["revision"] != self.data["base"]:
                raise ValueError("A newer world version exists. Restart the interview to refresh it.")
        if approved and not self.plan_approved():
            raise ValueError("Approve the current production plan first.")

    def plan_approved(self):
        return self.data.get("plan_ok") == digest([RENDER_VERSION, self.data["plan"]])

    def approve_plan(self):
        with self.writing():
            self.check(False)
            compile_cut(self.data["plan"], self.data["past"])
            self.data["plan_ok"] = digest([RENDER_VERSION, self.data["plan"]])
            write_json(self.root / "plans" / self.data["plan_ok"] / "plan.json", self.data)

    def record(self, assets=False):
        """Explicit opt-in independent of both production gates."""
        with self.writing(), database(self.home) as db:
            db.execute("BEGIN IMMEDIATE")
            state = latest(db,self.series)
            if self.data["base"] != state["revision"]:
                raise ValueError("Stale world version.")
            plan = self.data["plan"]
            compile_cut(plan, state["past"])
            if assets:
                if not self.data.get("board") or not self.plan_approved():
                    raise ValueError("Inspect the current draft assets in the storyboard first.")
                self.verify_board()
                visible = {k for s in plan["shots"] for k in s["visible"]}
                if visible != {c["id"] for c in plan["cast"]} or set(plan["places"]) != {s["place"] for s in plan["shots"]}:
                    raise ValueError("Show each asset in a shot before approving reuse.")
                state["library"].update({identity(c["name"]): c for c in plan["cast"]})
                state["library"].update({"place/" + key: value for key, value in plan["places"].items()})
            else:
                if not plan["events"]:
                    raise ValueError("No permanent changes proposed.")
                state["past"].extend(plan["events"])
                self.data["past"] = state["past"]
                plan["events"] = []
                for k in ("plan_ok", "board", "cut_ok", "proposal"):
                    self.data.pop(k, None)
            state["revision"] += 1
            self.data["base"] = state["revision"]
            state["review_by"] = self.data["review_by"]
            db.execute("INSERT INTO direction VALUES(?,?,?)", (self.series,state["revision"],json.dumps(state)))

    def media(self, proof, final=False):
        key = proof["key"]
        if len(key) != 64 or any(c not in "0123456789abcdef" for c in key):
            raise ValueError("Invalid review ID.")
        return self.root / "cuts" / key / ("film.mp4" if final else "animatic.mp4")

    def panels(self, job):
        """Bind approval to the displayed drawings as well as the encoded cut."""
        hashes = []
        for shot in job["shots"]:
            if not is_id(shot["id"]) or not is_id("k" + shot["key"][:10]):
                raise ValueError("Invalid storyboard ID.")
            folder = self.root / "job" / "out" / "preview" / (shot["id"] + "-" + shot["key"][:10])
            count = shot["frames"]
            for frame in (1, count // 2 + 1, count):
                hashes.append(digest((folder / f"{frame:04d}.png").read_bytes()))
        return hashes

    def verify_board(self):
        proof = self.data.get("board")
        if (not proof or proof["key"] != digest([RENDER_VERSION, self.data["plan"], self.data["past"]])
                or movie_digest(self.media(proof)) != proof["movie"]):
            raise ValueError("Rebuild and review this storyboard and animatic.")
        job = read(self.media(proof).with_suffix(".json"))
        if (job["frames"] != proof["frames"] or proof["shots"] != [s["id"]+"-"+s["key"][:10] for s in job["shots"]]
                or proof.get("manifest") != digest(job) or proof.get("panels") != self.panels(job)):
            raise ValueError("Storyboard changed. Rebuild it before continuing.")
        return digest(proof)

    def approve_cut(self):
        with self.writing():
            self.check()
            if "proposal" in self.data:
                raise ValueError("Confirm or discard the preview first.")
            self.data["cut_ok"] = self.verify_board()
            write_json(self.media(self.data["board"]).with_name("approval.json"), self.data)

    def render(self, blender, final=False, proposal=None, progress=lambda e: None):
        with self.writing():
            self.check()
            original = self.data["plan"]
            plan = original if proposal is None else proposal
            if final:
                if proposal is not None or "proposal" in self.data or self.data.get("cut_ok") != self.verify_board():
                    raise ValueError("Approve the storyboard and animatic before production.")
            if proposal is not None:
                self.verify_board()
                if {k:v for k,v in original.items() if k != "shots"} != {k:v for k,v in plan.items() if k != "shots"}:
                    raise ValueError("Revise the production plan for cast, world or story changes.")
                affected = changes(original,plan,self.data["past"])
                if not affected:
                    raise ValueError("Edit a shot before previewing.")
            project, notes = compile_cut(plan,self.data["past"])
            key = digest([RENDER_VERSION,plan,self.data["past"]])
            mode = "final" if final else "preview"
            folder = self.root / "job"
            write_json(self.root / "source" / "project.json", project)
            job = build_job(self.root / "source", folder, mode, directions=notes, board=not final,
                            memory=available_mb() if not final else None)
            draw_captions(job,folder)
            finished = False
            def event(item):
                nonlocal finished
                if item.get("event") == "film_done":
                    finished = True
                progress(item)
            blender.run(folder,on_event=event)
            if not finished:
                raise ValueError("No complete movie was produced. Resume the render.")
            if digest(read(self.file)) != self.basis:
                raise ValueError("The draft changed during rendering. Refresh before continuing.")
            self.check()
            if final and self.data.get("cut_ok") != self.verify_board():
                raise ValueError("The approved cut changed during rendering.")
            out = folder / "out" / mode
            movie = out / "film.mp4"
            proof = dict(key=key, renderer=RENDER_VERSION, manifest=digest(job), movie=movie_digest(movie), frames=job["frames"],
                         shots=[s["id"]+"-"+s["key"][:10] for s in job["shots"]])
            if not final:
                proof["panels"] = self.panels(job)
            target = self.media(proof,final)
            target.parent.mkdir(parents=True,exist_ok=True)
            write_json(target.with_suffix(".json"),job)
            temporary = target.with_suffix(".part")
            shutil.copyfile(movie,temporary)
            temporary.replace(target)
            if final:
                self.data["last_final"] = proof
            elif proposal is not None:
                self.data["proposal"] = dict(plan=deepcopy(plan), affected=affected, board=proof,
                                             before=digest(original))
            else:
                self.data["board"] = proof
                self.data.pop("cut_ok",None)
                self.data.pop("proposal",None)
            return target

    def confirm(self, accept):
        with self.writing():
            proposal = self.data.pop("proposal")
            if accept:
                self.check()
                if proposal["before"] != digest(self.data["plan"]):
                    raise ValueError("Refresh the preview.")
                self.data.update(plan=proposal["plan"], board=proposal["board"])
                self.data.pop("cut_ok",None)
                self.data.pop("plan_ok",None)
                self.verify_board()
