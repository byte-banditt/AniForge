"""Approved series versions live outside autosaved drafts. Each revision is immutable."""
import json
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from uuid import uuid4

from ..shared import formats, continuity
from ..shared.job import _inside, digest
from .store import Store


@contextmanager
def database(home):
    root = Path(home) / ".studio"
    root.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(root / "library.sqlite")) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS versions (
            series TEXT, revision INTEGER, episode INTEGER, title TEXT, data TEXT,
            PRIMARY KEY(series, revision))""")
        db.execute("CREATE TABLE IF NOT EXISTS assets (hash TEXT PRIMARY KEY, data BLOB)")
        yield db


def versions(home):
    with database(home) as db:
        return db.execute("SELECT series,revision,episode,title FROM versions ORDER BY rowid DESC").fetchall()


def _files(project):
    for actor in project["characters"]:
        if actor.get("audition"):
            yield actor["audition"]["file"]
        source = actor.get("source") or {}
        if source.get("type") == "vrm":
            yield source["file"]
    for line in project["lines"]:
        for take in [*line.get("takes", []), *line.get("previous_takes", [])]:
            yield take["file"]
            yield take["mouth"]


def absent_cast(home, project):
    """Latest approved design for each absent actor, as of this draft's base version."""
    actors = {}
    present = {actor["id"] for actor in project["characters"]}
    with database(home) as db:
        records = db.execute("SELECT data FROM versions WHERE series=? AND revision<=? ORDER BY revision DESC",
                             (project["series"], project["revision"]))
        for row in records:
            record = json.loads(row[0])
            for actor in record["project"]["characters"]:
                key = actor["id"]
                if key not in present and key not in actors:
                    actors[key] = (actor, record["assets"])
    return actors


def recall(home, store, key):
    project = store.project
    actor, assets = absent_cast(home, project)[key]
    source = actor["source"]
    if source["type"] == "vrm":
        asset = assets[source["file"]]
        with database(home) as db:
            data = db.execute("SELECT data FROM assets WHERE hash=?", (asset,)).fetchone()
        if not data or digest(data[0]) != asset:
            raise ValueError("The archived actor file is missing or damaged.")
        name = f"characters/{uuid4().hex}.vrm"
        target = (store.place() / name).resolve()
        if not target.is_relative_to(store.place().resolve()):
            raise ValueError("Unsafe asset folder.")
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as file:
            file.write(data[0])
        actor = dict(actor, source=dict(source, file=name))
    shots = [dict(s, visible=formats.visible_ids(s, project["characters"])) for s in project["shots"]]
    store.apply(dict(project, characters=[*project["characters"], actor], shots=shots))


def approve(home, store):
    project = store.project
    problems = formats.check_project(project)
    if problems or any(not c.get("source") for c in project["characters"]):
        raise ValueError(problems[0] if problems else "Complete the designs before approving this episode.")
    series = project.get("series") or uuid4().hex
    episode = project.get("episode", 1)
    base = project.get("revision", 0)
    with database(home) as db:
        db.execute("BEGIN IMMEDIATE")
        if Store(store.folder).project != project:
            raise ValueError("The draft changed on disk. Reopen it before approving.")
        latest = db.execute("SELECT MAX(revision) FROM versions WHERE series=?", (series,)).fetchone()[0] or 0
        if latest != base:
            raise ValueError("A newer series version exists. Open it before approving changes.")
        snapshot = dict(project, series=series, episode=episode, revision=base + 1)
        snapshot.pop("proposals", None)
        snapshot["characters"] = [{k: v for k, v in c.items() if k != "audition"} for c in project["characters"]]
        if latest:
            data = db.execute("SELECT data FROM versions WHERE series=? AND revision=?", (series, latest)).fetchone()[0]
            original = json.loads(data)["project"]
            if episode not in (original["episode"], original["episode"] + 1):
                raise ValueError("The episode no longer follows the latest version.")
            if original.get("history", []) != project.get("history", []):
                raise ValueError("The approved history changed outside the review process.")
        elif project.get("history"):
            raise ValueError("Only reviewed events can start a series history.")
        reserved = set(original.get("series_cast", [])) if latest else set()
        if latest:
            reserved.update(c["id"] for c in original["characters"])
        snapshot["series_cast"] = sorted(reserved | {c["id"] for c in snapshot["characters"]})
        history = continuity.approved(project)
        if history:
            snapshot["history"] = history
        changes = history[len(project.get("history", [])):]
        snapshot.pop("review_shots", None)
        if changes:
            snapshot["review_shots"] = [s["id"] for s in project["shots"]
                                        if any(continuity.time_of(project, s) > e["time"] for e in changes)]
        assets = {}
        for name in set(_files(snapshot)):
            data = _inside(store.place(), name).read_bytes()
            key = digest(data)
            db.execute("INSERT OR IGNORE INTO assets VALUES(?,?)", (key, data))
            assets[name] = key
        record = json.dumps(dict(project=snapshot, assets=assets), ensure_ascii=False, allow_nan=False)
        db.execute("INSERT INTO versions VALUES(?,?,?,?,?)",
                   (series, base + 1, episode, project["title"], record))
    store.apply(snapshot)
    return snapshot


def open_version(home, series, revision, *, sequel=False):
    """Restore into a new project, never over a working directory."""
    with database(home) as db:
        row = db.execute("SELECT data FROM versions WHERE series=? AND revision=?", (series, revision)).fetchone()
        if not row:
            raise ValueError("This episode is missing from the local library.")
        record = json.loads(row[0])
        project = record["project"]
        if sequel:
            latest = db.execute("SELECT MAX(revision) FROM versions WHERE series=?", (series,)).fetchone()[0]
            if latest != revision:
                raise ValueError("Start a sequel from the latest approved revision.")
            project = {**formats.new_project(f"Episode {project['episode'] + 1}", uuid4().int % 2**31),
                       **{k: project[k] for k in ("series", "revision", "series_cast", "characters", "style", "setting", "history") if k in project},
                       "episode": project["episode"] + 1}
        store = Store(home=home)
        for name in set(_files(project)):
            path = (store.place() / name).resolve()
            if not formats.SAFE_FILE.fullmatch(name) or not path.is_relative_to(store.place().resolve()):
                raise ValueError("Unsafe asset path.")
            key = record["assets"][name]
            data = db.execute("SELECT data FROM assets WHERE hash=?", (key,)).fetchone()
            if not data or digest(data[0]) != key:
                raise ValueError(f"Missing or damaged asset {name}.")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data[0])
        store.apply(project)
        store.name_folder()
        return store


def move_actor(project, actor_id, offset):
    cast = project["characters"].copy()
    index = next(i for i, actor in enumerate(cast) if actor["id"] == actor_id)
    if not 0 <= index + offset < len(cast):
        return project
    cast.insert(index + offset, cast.pop(index))
    shots = [dict(s, visible=formats.visible_ids(s, project["characters"])) for s in project["shots"]]
    return dict(project, characters=cast, shots=shots)
