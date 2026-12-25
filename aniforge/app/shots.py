"""Screen 3: the storyboard. Every line and every shot can be changed here."""

from PySide6.QtCore import QSignalBlocker, QSize, Qt, QUrl
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QGridLayout, QHBoxLayout, QLineEdit, QListWidget,
                               QListWidgetItem, QVBoxLayout, QWidget)

from ..sarvam import director
from ..shared import formats
from ..shared.formats import CATALOGUE, chosen_take, full_shot
from ..voice.takes import make_take, said
from .idea import SpeakButton
from .steps import in_words
from .ui import Page, Panel, TextBox, button, choose, combo, form, label, row, set_slider, slider

THUMB = QSize(160, 90)
BIG = 370  # width of the picture above the editor. The smallest window still has room for it


def names(group):
    return [(key, item["label"]) for key, item in CATALOGUE[group].items()]


def title_of(group, key):
    return CATALOGUE[group].get(key, {}).get("label", str(key))


def spin(low, high, changed):
    made = QDoubleSpinBox()
    made.setRange(low, high)
    made.setSingleStep(0.25)
    made.setSuffix(" s")
    made.setKeyboardTracking(False)
    made.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    made.wheelEvent = lambda event: event.ignore()
    made.valueChanged.connect(lambda _: changed())
    return made


def set_spin(widget, value):
    with QSignalBlocker(widget):
        widget.setValue(value)


def describe(project, shot, line):
    """One shot in words, as (label, value) pairs. Used to show what a proposed change would do."""
    people = {c["id"]: c["name"] for c in project["characters"]}
    actions = [f"{people.get(a['who'], a['who'])}: {title_of('moves', a['move'])} at {a['start']:g} s" for a in shot["actions"]]
    said_as = [("Words", line["text"]), ("Direction", title_of("directions", line["direction"])),
               ("Sound", title_of("sounds", line["sound"]) if line["sound"] else "None")] if line else []
    return [*said_as, ("Length", f"{shot['seconds']:g} s"), ("Camera", title_of("cameras", shot["camera"])), ("Strength", f"{shot['strength']:.0%}"),
            ("Action", ", ".join(actions) or "None"), ("Effects", ", ".join(title_of("effects", e) for e in shot["effects"]) or "None")]


class ShotsPage(Page):
    def __init__(self, app):
        super().__init__(app, "Shots")
        self.selected, self._filling = None, False
        self.problems = label("", "warning")
        self.outer.addWidget(self.problems)
        self.empty = label("The shots come from the script. Write one on the Idea screen first, or open a sample from the File menu.", "soft")
        self.outer.addWidget(self.empty)

        self.list = QListWidget()
        self.list.setIconSize(THUMB)
        self.list.setMinimumWidth(300)
        self.list.setMaximumWidth(400)
        self.list.setWordWrap(True)
        self.list.setSpacing(2)
        self.list.setAccessibleName("Storyboard")
        self.list.currentRowChanged.connect(self.pick)
        side = QVBoxLayout()
        side.addWidget(self.list)
        side.addWidget(row(button("Add a shot", self.add_shot), button("Delete", self.delete_shot, tip="Deletes the chosen shot. Undo brings it back"),
                           button("Draw all pictures", lambda: self.stills(None), tip="Blender draws one picture for each shot. It takes a few seconds")))
        area, self.column = self.scrolling()
        body = QHBoxLayout()
        body.setSpacing(16)
        body.addLayout(side, 2)
        body.addWidget(area, 3)
        self.body = QWidget()
        self.body.setLayout(body)
        body.setContentsMargins(0, 0, 0, 0)
        self.outer.addWidget(self.body, 1)

        self.player, self.output = QMediaPlayer(self), QAudioOutput(self)
        self.player.setAudioOutput(self.output)
        self._still_panel()
        self._line_panel()
        self._ask_panel()
        self._picture_panel()
        self.column.addStretch(1)

    # --- building the editor ---

    def _still_panel(self):
        self.still_panel = Panel()
        self.big, self.old = label("", "soft"), label("", "soft")
        self.big.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.draw_one = button("Draw this shot", lambda: self.stills([self.selected]))
        self.still_panel.add(self.big, row(self.draw_one, self.old, stretch=self.old))
        self.column.addWidget(self.still_panel)

    def _line_panel(self):
        self.line_panel = Panel("Line")
        self.words = TextBox(72, speech=True)
        self.words.setAccessibleName("Words of the line")
        self.words.left.connect(self.push_line)
        self.meaning = QLineEdit()
        self.meaning.editingFinished.connect(self.push_line)
        self.who = combo([], self.push_line)
        self.direction = combo(names("directions"), self.push_direction)
        self.sound = combo([(None, "None"), *names("sounds")], self.push_line)
        fields = form()
        fields.addRow("Speaker", self.who)
        fields.addRow("Direction", self.direction)
        fields.addRow("Sound", self.sound)
        fields.addRow("Meaning", self.meaning)
        self.line_panel.add(self.words)
        self.line_panel.box.addLayout(fields)
        self.make = button("Make a new version", self.retake)
        self.takes = QVBoxLayout()
        self.takes.setSpacing(6)
        self.line_panel.add(row(self.make))
        self.line_panel.box.addLayout(self.takes)
        self.too_long = label("", "warning")
        self.lengthen = button("Make the shot longer", self.make_longer)
        self.line_panel.add(self.too_long, row(self.lengthen))
        self.column.addWidget(self.line_panel)

    def _ask_panel(self):
        panel = Panel("Ask Sarvam for a change")
        self.wish = QLineEdit()
        self.wish.setPlaceholderText("Make this shot angrier")
        self.wish.setAccessibleName("The change you want")
        self.wish.returnPressed.connect(self.ask)
        self.speak = SpeakButton(self.app, self.wish.setText, "Speak")
        self.propose = button("Propose", self.ask)
        panel.add(label("You see the change before anything happens.", "soft"), row(self.wish, self.speak.button, self.propose, stretch=self.wish), self.speak.meter)
        self.column.addWidget(panel)

    def _picture_panel(self):
        panel = Panel("Picture")
        self.camera = combo(names("cameras"), self.push_shot)
        self.seconds = spin(formats.MIN_SHOT, formats.MAX_SHOT, self.push_shot)
        self.line_start = spin(0, formats.MAX_SHOT, self.push_shot)
        self.strength = slider(0, 1, self.push_shot)
        fields = form()
        fields.addRow("Camera", self.camera)
        fields.addRow("Length", self.seconds)
        fields.addRow("Line starts at", self.line_start)
        fields.addRow("Strength", self.strength)
        self.strength.setToolTip("How strongly the line is acted")
        self.start_row = (fields, self.line_start)
        panel.box.addLayout(fields)
        panel.add(label("Action", "heading"))
        self.actions = QVBoxLayout()
        self.actions.setSpacing(6)
        panel.box.addLayout(self.actions)
        panel.add(row(button("Add an action", self.add_action)), label("Effects", "heading"))
        grid, self.effects = QGridLayout(), {}
        for number, (key, text) in enumerate(names("effects")):
            self.effects[key] = QCheckBox(text)
            self.effects[key].clicked.connect(lambda _: self.push_shot())
            grid.addWidget(self.effects[key], number // 3, number % 3)
        panel.box.addLayout(grid)
        self.column.addWidget(panel)

    # --- the shot being edited ---

    @property
    def shot(self):
        found = self.app.store.shot(self.selected)
        return full_shot(found) if found else None

    @property
    def line(self):
        return self.app.store.line(self.shot["line"]) if self.shot and self.shot["line"] else None

    def pick(self, number):
        shots = self.app.store.project["shots"]
        if 0 <= number < len(shots) and not self._filling:
            self.commit()
            self.selected = shots[number]["id"]
            self.fill()

    def select(self, shot_id):
        """Open one shot from somewhere else in the app."""
        ids = [s["id"] for s in self.app.store.project["shots"]]
        if shot_id in ids:
            self.list.setCurrentRow(ids.index(shot_id))

    def commit(self):
        """Text that is still being typed is saved before anything else happens."""
        if self.line and self.words.hasFocus():
            self.push_line()

    def after(self, changed):
        if changed:
            self.app.refresh()

    def push_shot(self):
        if self._filling or not self.shot:
            return
        self.after(self.app.store.change_shot(
            self.selected, camera=self.camera.currentData(), seconds=round(self.seconds.value(), 4), line_start=round(self.line_start.value(), 4),
            strength=self.strength.value() / 100, effects=[k for k, box in self.effects.items() if box.isChecked()]))

    def push_line(self):
        if self._filling or not self.line:
            return
        text = self.words.toPlainText().strip() or self.line["text"]
        project = director.change_line(self.app.store.project, self.line["id"], text=text, meaning=self.meaning.text().strip(), who=self.who.currentData(),
                                       direction=self.direction.currentData(), sound=self.sound.currentData())
        self.after(self.app.store.apply(project))

    def push_direction(self):
        """One choice sets the voice, face, body and camera together. The camera can be changed again afterwards."""
        if self._filling or not self.line:
            return
        new, old = CATALOGUE["directions"][self.direction.currentData()], CATALOGUE["directions"].get(self.line["direction"], {"effects": []})
        project = director.change_line(self.app.store.project, self.line["id"], direction=self.direction.currentData())
        effects = [e for e in self.shot["effects"] if e not in old["effects"]]
        effects += [e for e in new["effects"] if e not in effects]
        project["shots"] = [{**s, "camera": new["camera"], "effects": effects} if s["id"] == self.selected else s for s in project["shots"]]
        self.after(self.app.store.apply(project))

    def add_action(self):
        people = [c["id"] for c in self.app.store.project["characters"]]
        self.after(self.app.store.change_shot(self.selected, actions=[*self.shot["actions"], {"who": people[0], "move": "guard", "start": 0, "target": None}]))

    def change_action(self, number, **values):
        actions = [dict(a) for a in self.shot["actions"]]
        actions[number].update(values)
        others = [c["id"] for c in self.app.store.project["characters"] if c["id"] != actions[number]["who"]]
        attack = CATALOGUE["moves"].get(actions[number]["move"], {}).get("kind") == "attack"
        actions[number]["target"] = others[0] if attack and others else None
        self.after(self.app.store.change_shot(self.selected, actions=actions))

    def move_action(self, number, start):
        """Saved without redrawing, so the field keeps the focus while the user steps through values."""
        actions = [{**a, "start": start} if n == number else a for n, a in enumerate(self.shot["actions"])]
        self.app.store.change_shot(self.selected, actions=actions)
        self.app.show_state()
        self.show_problems()

    def remove_action(self, number):
        self.after(self.app.store.change_shot(self.selected, actions=[a for n, a in enumerate(self.shot["actions"]) if n != number]))

    def add_shot(self):
        project = self.app.store.project
        if not project["characters"]:
            return self.app.fail("Write a script first.")
        taken, number = {s["id"] for s in project["shots"]}, 1
        while f"shot_{number:02}" in taken:
            number += 1
        new = {**full_shot({}), "id": f"shot_{number:02}", "seconds": 2.0, "camera": "wide_two"}
        at = next((n + 1 for n, s in enumerate(project["shots"]) if s["id"] == self.selected), len(project["shots"]))
        self.selected = new["id"]
        total = sum(s["seconds"] for s in project["shots"]) + new["seconds"]
        self.after(self.app.store.apply({**project, "shots": [*project["shots"][:at], new, *project["shots"][at:]], "max_seconds": max(project["max_seconds"], total)}))

    def delete_shot(self):
        project = self.app.store.project
        if not self.shot:
            return
        if len(project["shots"]) == 1:
            return self.app.fail("A film needs at least one shot.")
        line = self.shot["line"]
        gone, self.selected = self.selected, None
        self.app.store.apply({**project, "shots": [s for s in project["shots"] if s["id"] != gone], "lines": [l for l in project["lines"] if l["id"] != line]})
        self.app.refresh()
        self.app.say("Shot deleted" + (" together with its line" if line else "") + ". Undo brings it back.")

    # --- voice ---

    def retake(self):
        self.commit()
        store, line_id = self.app.store, self.line["id"]
        project, folder = store.project, store.place()

        def done(take):
            if not store.add_take(line_id, take):
                self.app.say("The line changed while its voice was being made, so that version was not used.")
            self.app.refresh()

        self.app.run("Making the voice", lambda tell: make_take(self.app.sarvam(), folder, project, line_id), done)

    def play(self, take):
        self.player.setSource(QUrl.fromLocalFile(str(self.app.store.place() / take["file"])))
        self.player.play()

    def make_longer(self):
        for shot, _, needed in formats.check_speech_fits(self.app.store.project):
            if shot == self.selected:
                self.after(self.app.store.lengthen_shot(shot, needed))

    # --- changes proposed by Sarvam ---

    def ask(self):
        self.commit()
        wish, shot_id, project = self.wish.text().strip(), self.selected, self.app.store.project
        if not wish or not shot_id:
            return self.app.fail("Write what should change in this shot.")

        def work(tell):
            try:
                return director.propose_edit(self.app.sarvam(), project, shot_id, wish)
            except director.PlanError as error:
                raise RuntimeError(f"This change did not work out:\n{error}") from None

        def done(edit):
            if self.app.store.project is not project:
                return self.app.fail("The project changed in the meantime. Ask again.")
            if self.approve(project, edit):
                self.app.store.apply(director.apply_edit(project, edit))
                self.wish.clear()
                self.app.refresh()

        self.app.run("Sarvam 105B is thinking about the change", work, done)

    def approve(self, project, edit):
        old = full_shot(next(s for s in project["shots"] if s["id"] == edit["shot"]["id"]))
        line = next((l for l in project["lines"] if l["id"] == old["line"]), None)
        before, after = describe(project, old, line), describe(project, edit["shot"], {**line, **edit["new_line"]} if edit["new_line"] else line)
        window = QDialog(self)
        window.setWindowTitle("Apply this change?")
        window.setMinimumWidth(560)
        layout = QVBoxLayout(window)
        layout.addWidget(label(edit["summary"], "heading"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        for column, text in enumerate(("", "Now", "New")):
            grid.addWidget(label(text, "soft"), 0, column)
        for number, ((name, was), (_, becomes)) in enumerate([p for p in zip(before, after) if p[0] != p[1]], 1):
            for column, text in enumerate((name, was, becomes)):
                grid.addWidget(label(text), number, column)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(2, 1)
        layout.addLayout(grid)
        if edit["new_line"] and line.get("take"):
            layout.addWidget(label("This line will need a new voice.", "warning"))
        choices = QDialogButtonBox()
        choices.addButton("Apply", QDialogButtonBox.ButtonRole.AcceptRole).setProperty("role", "main")
        choices.addButton("Discard", QDialogButtonBox.ButtonRole.RejectRole)
        choices.accepted.connect(window.accept)
        choices.rejected.connect(window.reject)
        layout.addWidget(choices)
        return window.exec() == QDialog.DialogCode.Accepted

    def stills(self, shots):
        self.commit()
        self.app.start_render("still", shots, "Blender is drawing stills", lambda: None)

    # --- showing the project ---

    def refresh(self):
        project = self.app.store.project
        shots, has = project["shots"], bool(project["shots"])
        self.empty.setVisible(not has)
        self.body.setVisible(has)
        self.show_problems()
        if not has:
            return
        ids = [s["id"] for s in shots]
        if self.selected not in ids:
            self.selected = ids[0]
        people = {c["id"]: c["name"] for c in project["characters"]}
        self._filling = True
        try:
            self.list.clear()
            for number, shot in enumerate(map(full_shot, shots), 1):
                line = self.app.store.line(shot["line"]) if shot["line"] else None
                if line:
                    text = f"{people.get(line['who'], line['who'])}, {title_of('directions', line['direction']).lower()}\n{line['text']}"
                    text += "" if chosen_take(line) else "\nNo voice yet"
                else:
                    text = "\n".join(f"{people.get(a['who'], a['who'])}: {title_of('moves', a['move']).lower()}" for a in shot["actions"][:3]) or "Nobody moves"
                item = QListWidgetItem(self.thumb(shot), f"{number}.  {round(shot['seconds'], 1):g} s\n{text}")
                item.setData(Qt.ItemDataRole.UserRole, shot["id"])
                self.list.addItem(item)
            self.list.setCurrentRow(ids.index(self.selected))
        finally:
            self._filling = False
        self.fill()

    def show_problems(self):
        problems = self.app.store.problems()
        self.problems.setVisible(bool(problems))
        self.problems.setText("Before this film can be rendered:\n" + "\n".join(f"\u2022 {in_words(self.app.store.project, p)}" for p in problems[:6]) + (f"\nand {len(problems) - 6} more" if len(problems) > 6 else ""))

    def thumb(self, shot):
        still = self.app.store.still(shot["id"])
        picture = QPixmap(str(still)) if still else QPixmap()
        if picture.isNull():
            picture = QPixmap(THUMB)
            picture.fill(QColor("#2a2e39"))
            painter = QPainter(picture)
            painter.setPen(QColor("#a3a6b1"))
            painter.drawText(picture.rect(), Qt.AlignmentFlag.AlignCenter, title_of("cameras", shot["camera"]))
            painter.end()
        picture = picture.scaled(THUMB, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        icon = QIcon(picture)
        icon.addPixmap(picture, QIcon.Mode.Selected)  # otherwise Qt tints the selected picture blue
        return icon

    def fill(self):
        shot, line, project = self.shot, self.line, self.app.store.project
        self._filling = True
        try:
            self._fill_still(shot)
            choose(self.camera, shot["camera"])
            set_spin(self.seconds, shot["seconds"])
            set_spin(self.line_start, shot["line_start"])
            set_slider(self.strength, shot["strength"])
            fields, field = self.start_row
            fields.setRowVisible(field, line is not None)
            for key, box in self.effects.items():
                box.setChecked(key in shot["effects"])
            self._fill_actions(shot, project)
            self.line_panel.setVisible(line is not None)
            if line:
                if not self.words.hasFocus():
                    self.words.show_text(line["text"])
                if not self.meaning.hasFocus():
                    self.meaning.setText(line["meaning"])
                self.who.clear()
                for person in project["characters"]:
                    self.who.addItem(person["name"], person["id"])
                choose(self.who, line["who"])
                choose(self.direction, line["direction"])
                choose(self.sound, line["sound"])
                self._fill_takes(line)
        finally:
            self._filling = False
        self.make.setEnabled(not self.app.worker.busy)
        self.propose.setEnabled(not self.app.worker.busy)

    def _fill_still(self, shot):
        still = self.app.store.still(shot["id"])
        picture = QPixmap(str(still)) if still else QPixmap()
        if picture.isNull():
            self.big.setPixmap(QPixmap())
            self.big.setText("No picture of this shot yet")
            self.big.setFixedHeight(60)
        else:
            wide = BIG * self.devicePixelRatioF()
            picture = picture.scaledToWidth(round(wide), Qt.TransformationMode.SmoothTransformation)
            picture.setDevicePixelRatio(self.devicePixelRatioF())
            self.big.setPixmap(picture)
            self.big.setFixedHeight(round(picture.deviceIndependentSize().height()))
        fresh = still is not None and self.app.store.still_is_current(shot["id"])
        self.draw_one.setText("Draw this shot" if picture.isNull() else "Draw it again")
        self.draw_one.setEnabled(not self.app.worker.busy)
        self.old.setText("" if picture.isNull() else "This picture is up to date." if fresh else "This picture is older than your last change.")

    def _fill_actions(self, shot, project):
        _clear(self.actions)
        people = [(c["id"], c["name"]) for c in project["characters"]]
        for number, action in enumerate(shot["actions"]):
            who = combo(people)
            choose(who, action["who"])
            who.activated.connect(lambda _, n=number, w=who: self.change_action(n, who=w.currentData()))
            move = combo(names("moves"))
            choose(move, action["move"])
            move.activated.connect(lambda _, n=number, m=move: self.change_action(n, move=m.currentData()))
            start = spin(0, formats.MAX_SHOT, lambda: None)
            set_spin(start, action["start"])
            start.valueChanged.connect(lambda value, n=number: self.move_action(n, round(value, 4)))
            for widget, name in ((who, "Who"), (move, "Move"), (start, "Start")):
                widget.setAccessibleName(f"{name}, action {number + 1}")
            self.actions.addWidget(row(who, move, start, button("Remove", lambda n=number: self.remove_action(n)), stretch=move))

    def _fill_takes(self, line):
        _clear(self.takes)
        current = [t for t in line.get("takes", []) if t.get("said", said(line)) == said(line)]
        for number, take in enumerate(current, 1):
            check = take.get("check") or {}
            verdict = {True: "words match", False: "check the words: Saaras heard “%s”" % check.get("heard"), None: "words not checked"}[check.get("ok")]
            used = take["id"] == line.get("take")
            text = label(f"Version {number}, {take['seconds']:.1f} s, {verdict}", "warning" if check.get("ok") is False else "soft")
            use = button("In use" if used else "Use this", lambda t=take: self.after(self.app.store.use_take(line["id"], t["id"])))
            use.setEnabled(not used)
            self.takes.addWidget(row(button("Play", lambda t=take: self.play(t)), text, use, stretch=text))
        self.make.setText("Make a new version" if current else "Make the voice")
        short = next((need for shot, _, need in formats.check_speech_fits(self.app.store.project) if shot == self.selected), None)
        self.too_long.setVisible(short is not None)
        self.lengthen.setVisible(short is not None)
        if short is not None:
            self.too_long.setText(f"This version needs {short:.1f} s, but the shot is {round(self.shot['seconds'], 1):g} s long. Use another version, or make the shot longer.")


def _clear(layout):
    while layout.count():
        widget = layout.takeAt(0).widget()
        if widget:
            widget.hide()
            widget.deleteLater()
