"""Private choreography. Reconstruct only permitted controls, never serialize the source shot."""
import json
from pathlib import Path

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout, QInputDialog, QVBoxLayout

from ..shared import formats
from ..shared.job import digest
from ..config import write_json
from .ui import combo, label


def remap(shot, mapping):
    shot = formats.full_shot(shot)
    def role(i):
        return mapping[i] if i is not None else None

    result = {k: shot[k] for k in ("seconds", "camera", "strength", "cinematic", "look") if k in shot}
    result["visible"] = [role(i) for i in shot["visible"]]
    result["effects"] = [e for e in shot["effects"] if e != "title_card"]
    result["actions"] = [dict(who=role(a["who"]), move=a["move"], start=a["start"], target=role(a.get("target")))
                         for a in shot["actions"]]
    result["marks"] = {role(i): dict(x=m["x"], y=m["y"], yaw=m["yaw"], look=role(m.get("look")))
                       for i, m in shot.get("marks", {}).items()}
    result["expressions"] = {role(i): value for i, value in shot.get("expressions", {}).items()}
    result["focus_on"] = "@letter" if shot.get("focus_on") == "@letter" else role(shot.get("focus_on"))
    exchange = shot.get("exchange")
    result["exchange"] = {k: role(exchange[k]) for k in ("giver", "receiver")} if exchange else None
    return result


def save(home, project, shot, correction=None):
    errors = formats.check_project(dict(project, shots=[shot if s["id"] == shot["id"] else s for s in project["shots"]]))
    if errors:
        raise ValueError(errors[0])
    if not any(s["id"] == shot["id"] for s in project["shots"]):
        raise ValueError("Select a shot in the current project.")
    visible = formats.visible_ids(shot, project["characters"])
    roles = {key: f"role_{n}" for n, key in enumerate(visible, 1)}
    controls = remap(dict(shot, visible=visible, look=shot.get("look", project.get("style", "cel"))), roles)
    data = {"controls": controls}
    if correction:
        if correction not in ("sleeves", "cuffs", "hem", "flare"):
            raise ValueError("Choose a tailoring control.")
        actor = next(c for c in project["characters"] if c["id"] == visible[0])
        value = (actor.get("source") or {}).get("parts", {}).get(correction)
        if not formats.is_number(value):
            raise ValueError("Choose a maker actor with this tailoring control.")
        data["tailoring"] = {correction: value}
    path = Path(home) / ".studio" / "techniques" / f"{digest(data)}.json"
    write_json(path, data)
    return path


def apply(project, target, data, actors):
    controls = data["controls"]
    if len(set(actors)) != len(actors) or len(actors) != len(controls["visible"]):
        raise ValueError("Assign a different actor to every role.")
    values = remap(controls, dict(zip(controls["visible"], actors)))
    shots = [{**s, **values} if s["id"] == target else s for s in project["shots"]]
    updated = dict(project, shots=shots)
    if "tailoring" in data:
        changes = data["tailoring"]
        if set(changes) - {"sleeves", "cuffs", "hem", "flare"}:
            raise ValueError("Unsupported tailoring correction.")
        actor = next(c for c in project["characters"] if c["id"] == actors[0])
        source = actor.get("source") or {}
        if source.get("type") != "maker":
            raise ValueError("The first role needs an editable maker costume.")
        revised = dict(actor, source={**source, "parts": {**source["parts"], **changes}})
        updated["characters"] = [revised if c is actor else c for c in project["characters"]]
    problems = formats.check_project(updated)
    if problems:
        raise ValueError(problems[0])
    return updated


def library(page, saving):
    store, home = page.app.store, page.app.home
    project = store.project
    try:
        if saving:
            option, ok = QInputDialog.getItem(page, "Approve local technique",
                "Save generic roles, movement, timing, expression, camera and look. Optional first-role tailoring",
                ["None", "sleeves", "cuffs", "hem", "flare"], 0, False)
            if ok:
                save(home, project, page.shot, None if option == "None" else option)
                page.app.say("Technique saved in the private studio library.")
            return
        paths = sorted((Path(home) / ".studio" / "techniques").glob("*.json"))
        choices = {}
        for path in paths:
            data = json.loads(path.read_text(encoding="utf-8"))
            if digest(data) != path.stem:
                raise ValueError("The technique file changed. Save it again from the source project.")
            controls = data["controls"]
            moves = ", ".join(a["move"] for a in controls["actions"]) or "Still"
            choices[f"{moves} · {controls['camera']} · {controls['seconds']} s · {path.stem[:6]}"] = data
        if not choices:
            return page.app.say("Save a technique on Shots first.")
        name, ok = QInputDialog.getItem(page, "Studio library", "Technique", list(choices), 0, False)
        if not ok:
            return
        data = choices[name]
        dialog = QDialog(page)
        dialog.setWindowTitle("Assign local actors")
        layout = QVBoxLayout(dialog)
        layout.addWidget(label(name))
        form = QFormLayout()
        layout.addLayout(form)
        actors = [(c["id"], c["name"]) for c in project["characters"]]
        boxes = []
        for n, role in enumerate(data["controls"]["visible"]):
            field = combo(actors)
            field.setCurrentIndex(n)
            boxes.append(field)
            form.addRow(f"Role {n + 1}", field)
        if data.get("tailoring"):
            layout.addWidget(label(f"Updates the first actor’s costume across this episode · {data['tailoring']}"))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Apply | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Apply).clicked.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec():
            store.apply(apply(project, page.selected, data, [b.currentData() for b in boxes]))
            page.app.refresh()
    except (OSError, ValueError, TypeError, KeyError, StopIteration) as error:
        page.app.fail(str(error))
