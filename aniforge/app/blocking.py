"""Per-shot blocking. Display order can change without moving an actor."""
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QDoubleSpinBox, QCheckBox, QTableWidget, QVBoxLayout
from ..shared import formats
from .ui import choose, combo, label, row


def coordinate(value, limit):
    field = QDoubleSpinBox()
    field.setRange(-limit, limit)
    field.setValue(value)
    field.setSingleStep(.1 if limit == 50 else 5)
    return field


class Blocking(QDialog):
    def __init__(self, parent, project, shot):
        super().__init__(parent)
        self.project, self.shot = project, shot
        self.setWindowTitle("Stage this shot")
        self.resize(760, 510)
        layout = QVBoxLayout(self)
        people = [(c["id"], c["name"]) for c in project["characters"]]
        visible = formats.visible_ids(shot, project["characters"])
        self.cinematic = combo([(None, "Use look default"), (True, "On"), (False, "Off")])
        choose(self.cinematic, shot.get("cinematic"))
        layout.addWidget(row(label("Lens depth of field"), self.cinematic, stretch=self.cinematic))
        self.style = combo([(None, "Project look"), *((k, v["label"]) for k, v in formats.CATALOGUE["styles"].items())])
        choose(self.style, shot.get("look"))
        layout.addWidget(row(label("Shot look"), self.style, stretch=self.style))
        self.focus = combo([(None, "Automatic"), ("@letter", "Letter"), *people])
        choose(self.focus, shot.get("focus_on"))
        layout.addWidget(row(label("Camera follows"), self.focus, stretch=self.focus))
        from ..shared.continuity import time_of
        self.time = coordinate(time_of(project, shot), 999999)
        layout.addWidget(row(label("Story time · smaller values are earlier"), self.time))
        self.giver, self.receiver = combo([(None, "No exchange"), *people]), combo([(None, "Choose partner"), *people])
        for box, name in ((self.giver, "giver"), (self.receiver, "receiver")):
            choose(box, (shot.get("exchange") or {}).get(name))
        layout.addWidget(row(label("Switch letters"), self.giver, self.receiver))
        table = QTableWidget(len(people), 6)
        table.setHorizontalHeaderLabels(["Visible actor", "X (m)", "Depth (m)", "Facing (°)", "Looks at", "Expression"])
        self.fields = {}
        order = [*visible, *(i for i, _ in people if i not in visible)]
        for n, actor in enumerate(order):
            toggle = QCheckBox(dict(people)[actor])
            toggle.setChecked(actor in visible)
            mark = shot.get("marks", {}).get(actor, {})
            count = len(visible)
            x = (n - (count - 1) / 2) * (1.7 if count == 2 else .92)
            yaw = (90 if x < 0 else -90) if count == 2 else (22 if x <= 0 else -22)
            look = combo([(None, "Forward"), *((i, name) for i, name in people if i != actor)])
            choose(look, mark.get("look"))
            expression = combo([(None, "Automatic"), *((key, value["label"]) for key, value in formats.CATALOGUE["directions"].items())])
            choose(expression, shot.get("expressions", {}).get(actor))
            fields = (toggle, coordinate(mark.get("x", x), 50), coordinate(mark.get("y", 0), 50),
                      coordinate(mark.get("yaw", yaw), 360), look, expression)
            self.fields[actor] = fields
            for column, field in enumerate(fields):
                table.setCellWidget(n, column, field)
        table.horizontalHeader().setStretchLastSection(True)
        table.setColumnWidth(0, 175)
        layout.addWidget(table)
        self.problem = label("", "warning")
        layout.addWidget(self.problem)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def accept(self):
        marks = {actor: dict(x=x.value(), y=y.value(), yaw=yaw.value(), look=look.currentData())
                 for actor, (toggle, x, y, yaw, look, _) in self.fields.items() if toggle.isChecked()}
        values = dict(story_time=self.time.value(), visible=list(marks), marks=marks, focus_on=self.focus.currentData())
        if self.style.currentData():
            values["look"] = self.style.currentData()
        values["expressions"] = {i: fields[-1].currentData() for i, fields in self.fields.items()
                                      if i in marks and fields[-1].currentData()}
        values["exchange"] = dict(giver=self.giver.currentData(), receiver=self.receiver.currentData()) if self.giver.currentData() else None
        updated = {**self.shot, **values}
        if self.cinematic.currentData() is None:
            updated.pop("cinematic", None)
        else:
            updated["cinematic"] = self.cinematic.currentData()
        if not self.style.currentData():
            updated.pop("look", None)
        shots = [updated if s["id"] == self.shot["id"] else s for s in self.project["shots"]]
        problems = formats.check_project(dict(self.project, shots=shots))
        if problems:
            return self.problem.setText(problems[0])
        self.project = dict(self.project, shots=shots)
        super().accept()
