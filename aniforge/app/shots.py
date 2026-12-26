"""Screen 3: the storyboard. Every line and every shot can be changed here."""

from PySide6.QtCore import QSignalBlocker, Qt, QUrl
from PySide6.QtGui import QIcon, QImage, QPixmap
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import QCheckBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QGridLayout, QHBoxLayout, QLineEdit, QMessageBox, QVBoxLayout, QWidget

from .. import config
from ..sarvam import director
from ..shared import formats
from ..shared.formats import CATALOGUE, full_shot
from ..voice.takes import make_take, said
from .build import image_png
from .idea import SpeakButton
from .scene import Theatre
from .steps import in_words
from .timeline import Timeline, clips
from .blocking import Blocking
from .story import Story
from . import techniques
from .ui import ICONS, Page, Panel, TextBox, button, choose, combo, form, label, row, set_slider, slider

INSPECTOR = 424  # width of the fields beside the picture


def review_image(store, shot_id):
    picture, fresh = store.picture(shot_id)
    if not picture or not fresh or not store.folder:
        raise ValueError("Draw this shot first to review the current picture.")
    path = picture.resolve()
    root = (store.folder / "render" / "out").resolve()
    if not root.is_relative_to(store.folder.resolve()) or not path.is_relative_to(root) or path.suffix.lower() != ".png":
        raise ValueError("Choose a rendered PNG from this project.")
    image = QImage(str(path), "PNG")
    return image_png(image)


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
        super().__init__(app, None)
        self.tools = row(button("Add a shot", self.add_shot), button("Delete", self.delete_shot, tip="Deletes the chosen shot. Undo brings it back"),
                         button("Draw all pictures", lambda: self.stills(None), tip="Blender draws one picture for each shot. It takes a few seconds"))
        title = label("Shots", "title", wrap=False)
        self.outer.addWidget(row(title, self.tools, stretch=title))
        self.selected, self._filling = None, False
        self.problems = label("", "warning")
        self.outer.addWidget(self.problems)
        self.empty = label("The shots come from the script. Write one on the Idea screen first, or open a sample from the File menu.", "soft")
        self.outer.addWidget(self.empty)

        self.list = Timeline()
        self.list.picked.connect(self.pick)
        self.list.resized.connect(self.stretch)
        self.list.opened.connect(self.play_from)
        self.stage = Theatre()
        self.stage.player.positionChanged.connect(self.follow)
        self.stage.player.playbackStateChanged.connect(lambda _: self.show_playing())
        self.old = label("", "soft")
        self.watch = button("Play from here", self.play_or_pause, icon="play")
        self.draw_one = button("Draw this shot", lambda: self.stills([self.selected]))
        left = QVBoxLayout()
        left.setSpacing(10)
        left.addWidget(self.stage, 1)
        left.addWidget(row(self.watch, self.draw_one, self.old, stretch=self.old))
        area, self.column = self.scrolling()
        area.setMinimumWidth(INSPECTOR)
        top = QHBoxLayout()
        top.setSpacing(16)
        top.addLayout(left, 3)
        top.addWidget(area, 2)
        whole = QVBoxLayout()
        whole.setContentsMargins(0, 0, 0, 0)
        whole.setSpacing(12)
        whole.addLayout(top, 1)
        whole.addWidget(self.list)
        self.body = QWidget()
        self.body.setLayout(whole)
        self.outer.addWidget(self.body, 1)

        self.player, self.output = QMediaPlayer(self), QAudioOutput(self)
        self.player.setAudioOutput(self.output)
        self._line_panel()
        self._ask_panel()
        self._picture_panel()
        self.column.addStretch(1)

    # --- building the editor ---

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
        self.archived = QVBoxLayout()
        self.line_panel.box.addLayout(self.archived)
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
        self.review = button("Review still", self.review_still, tip="Send one current picture to GLM after confirmation")
        panel.add(row(self.review))
        self.column.addWidget(panel)

    def review_still(self):
        self.commit()
        store, shot_id = self.app.store, self.selected
        project = store.project
        try:
            image = review_image(store, shot_id)
        except (ValueError, OSError) as error:
            return self.app.fail(str(error))
        dialog = QMessageBox(self)
        dialog.setWindowTitle("Review still")
        dialog.setText("Send this picture to Sarvam GLM for feedback? This uses credits. No script or audio is sent.")
        preview = QPixmap()
        preview.loadFromData(image)
        dialog.setIconPixmap(preview.scaledToWidth(280, Qt.TransformationMode.SmoothTransformation))
        dialog.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel)
        dialog.setDefaultButton(QMessageBox.StandardButton.Cancel)
        if dialog.exec() != QMessageBox.StandardButton.Yes:
            return

        def done(review):
            if self.app.store.project is not project or self.selected != shot_id:
                return self.app.say("Shot changed. The review was discarded.")
            message = QMessageBox(self)
            message.setWindowTitle("GLM still review")
            message.setTextFormat(Qt.TextFormat.PlainText)
            message.setText(f"{review['observation']}\n\n{review['suggestion']}\n\nCopy the suggestion into the change field?")
            message.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if message.exec() == QMessageBox.StandardButton.Yes:
                self.wish.setText(review["suggestion"])

        self.app.run("Reviewing the still", lambda tell: director.review_still(self.app.sarvam(), image), done)

    def _picture_panel(self):
        panel = Panel("Picture")
        panel.add(row(button("Save technique…", lambda: techniques.library(self, True)),
                      button("Use technique…", lambda: techniques.library(self, False))))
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
        panel.add(button("Story continuity…", self.story), button("Cast, positions and camera…", self.blocking), label("Action", "heading"))
        self.actions = QVBoxLayout()
        self.actions.setSpacing(6)
        panel.box.addLayout(self.actions)
        panel.add(row(button("Add an action", self.add_action)), label("Effects", "heading"))
        grid, self.effects = QGridLayout(), {}
        for number, (key, text) in enumerate(names("effects")):
            self.effects[key] = QCheckBox(text)
            self.effects[key].clicked.connect(lambda _: self.push_shot())
            grid.addWidget(self.effects[key], number // 2, number % 2)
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
            self.stage.player.pause()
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

    def story(self):
        self.commit()
        Story(self).exec()
        self.app.refresh()

    def blocking(self):
        self.commit()
        dialog = Blocking(self, self.app.store.project, self.shot)
        if dialog.exec():
            self.after(self.app.store.apply(dialog.project))

    def add_action(self):
        people = formats.visible_ids(self.shot, self.app.store.project["characters"])
        self.after(self.app.store.change_shot(self.selected, actions=[*self.shot["actions"], {"who": people[0], "move": "guard", "start": 0, "target": None}]))

    def change_action(self, number, **values):
        actions = [dict(a) for a in self.shot["actions"]]
        actions[number].update(values)
        others = [i for i in formats.visible_ids(self.shot, self.app.store.project["characters"]) if i != actions[number]["who"]]
        attack = CATALOGUE["moves"].get(actions[number]["move"], {}).get("kind") == "attack"
        if actions[number].get("target") not in others or not attack:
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

        self.app.run("Planning the shot change", work, done)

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
        self.tools.setVisible(has)
        self.show_problems()
        if not has:
            return
        ids = [s["id"] for s in shots]
        if self.selected not in ids:
            self.selected = ids[0]
        self._filling = True
        try:
            self.list.put(clips(self.app.store), ids.index(self.selected))
        finally:
            self._filling = False
        self.fill()

    def show_problems(self):
        problems = self.app.store.problems()
        self.problems.setVisible(bool(problems))
        self.problems.setText("Before this film can be rendered:\n" + "\n".join(f"\u2022 {in_words(self.app.store.project, p)}" for p in problems[:6]) + (f"\nand {len(problems) - 6} more" if len(problems) > 6 else ""))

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

    # --- the picture, or the film itself when it is up to date ---

    def start_of(self, shot_id):
        """Where a shot starts in the film, in milliseconds."""
        shots = self.app.store.project["shots"]
        return round(1000 * sum(s["seconds"] for s in shots[:[s["id"] for s in shots].index(shot_id)]))

    def _fill_still(self, shot):
        picture, fresh = self.app.store.picture(shot["id"])
        ready = self.app.store.film_is_current() and not self.app.worker.busy
        if not (ready and self.stage.playing):
            self.stage.put(picture, "" if picture else "No picture of this shot yet")
            self.list.play_head(None)
        self.watch.setVisible(ready)
        self.draw_one.setText("Draw it again" if picture else "Draw this shot")
        self.draw_one.setVisible(not fresh)
        self.draw_one.setEnabled(not self.app.worker.busy)
        self.review.setVisible(config.settings().get("studio_models", True))
        self.review.setEnabled(bool(picture and fresh and not self.app.worker.busy))
        self.old.setText("" if fresh or not picture else "This picture is older than your last change.")

    def play_from(self, number):
        if self.watch.isVisible():
            self.list.setCurrentRow(number)
            self.stage.load(self.app.store.film(), self.start_of(self.selected))
            self.stage.player.play()

    def play_or_pause(self):
        self.stage.player.pause() if self.stage.playing else self.play_from(self.list.currentRow())

    def show_playing(self):
        self.watch.setText("Pause" if self.stage.playing else "Play from here")
        self.watch.setIcon(QIcon(str(ICONS / ("pause.svg" if self.stage.playing else "play.svg"))))

    def follow(self, milliseconds):
        if self.stage.film:
            self.list.play_head(milliseconds / 1000)

    def hideEvent(self, event):
        super().hideEvent(event)
        self.stage.player.pause()

    def stretch(self, number, seconds):
        """The end of a shot was dragged on the film strip."""
        self.commit()
        self.selected = self.app.store.project["shots"][number]["id"]
        self.after(self.app.store.change_shot(self.selected, seconds=seconds))

    def _fill_actions(self, shot, project):
        _clear(self.actions)
        people = [(c["id"], c["name"]) for c in project["characters"] if c["id"] in formats.visible_ids(shot, project["characters"])]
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
            start.setMaximumWidth(92)
            remove = button("\u00d7", lambda n=number: self.remove_action(n), tip="Remove this move")
            remove.setAccessibleName(f"Remove action {number + 1}")
            remove.setFixedWidth(36)
            self.actions.addWidget(row(who, move, start, remove, stretch=move))
            if CATALOGUE["moves"].get(action["move"], {}).get("kind") == "attack":
                partner = combo([(i, name) for i, name in people if i != action["who"]])
                choose(partner, action.get("target"))
                partner.activated.connect(lambda _, n=number, w=partner: self.change_action(n, target=w.currentData()))
                self.actions.addWidget(row(label("Target"), partner, stretch=partner))

    def _fill_takes(self, line):
        _clear(self.takes)
        _clear(self.archived)
        current = [t for t in line.get("takes", []) if t.get("said", said(line)) == said(line)]
        for number, take in enumerate(current, 1):
            check = take.get("check") or {}
            verdict = {True: "words match", False: "check the words: Saaras heard “%s”" % check.get("heard"), None: "words not checked"}[check.get("ok")]
            used = take["id"] == line.get("take")
            text = label(f"Version {number}, {take['seconds']:.1f} s, {verdict}", "warning" if check.get("ok") is False else "soft")
            use = button("In use" if used else "Use this", lambda t=take: self.after(self.app.store.use_take(line["id"], t["id"])))
            use.setEnabled(not used)
            self.takes.addWidget(row(button("Play", lambda t=take: self.play(t)), text, use, stretch=text))
        for take in [*line.get("previous_takes", []), *(t for t in line.get("takes", []) if t not in current)]:
            language = take.get("cast", {}).get("language", "")
            self.archived.addWidget(button(f"Play earlier recording · {language} · {take['id']}", lambda t=take: self.play(t)))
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
