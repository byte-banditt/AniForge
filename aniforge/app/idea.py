"""Screen 1: speak or type an idea. Sarvam writes the script and plans the shots."""

import sqlite3

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QCheckBox, QGridLayout, QHBoxLayout, QLineEdit, QInputDialog, QMessageBox, QProgressBar, QSpinBox, QVBoxLayout, QWidget

from .. import config
from ..sarvam import designer, director
from ..shared.formats import CATALOGUE, DEFAULT_STYLE, FPS
from .recorder import MAX_SECONDS, Recorder
from .scene import ART, Hero, PictureCard, PictureChoice
from .store import Store, poster
from . import series
from .ui import Page, Panel, TextBox, button, choose, combo, form, label, offer, row


class SpeakButton:
    """Record, then let Saaras write the words down. Used wherever the user can speak instead of type."""

    def __init__(self, app, use_text, text="Record", icon=None):
        self.app, self.use_text, self.text = app, use_text, text
        self.recorder = Recorder(app)
        self.button = button(text, self.press, icon=icon)
        self.meter = QProgressBar()
        self.meter.setTextVisible(False)
        self.meter.setAccessibleName("Loudness of the recording")
        self.meter.hide()
        self.recorder.level.connect(self._level)
        self.recorder.full.connect(self.press)

    def _level(self, seconds, loudness):
        self.meter.setValue(round(100 * loudness))
        self.button.setText(f"Stop ({seconds:.0f} of {MAX_SECONDS} s)")

    def press(self):
        try:
            if not self.recorder.recording:
                if self.app.worker.busy:
                    return self.app.say_busy()
                self.recorder.start()
                self.meter.show()
                self.button.setText("Stop")
                return
            self.meter.hide()
            self.button.setText(self.text)
            path = self.recorder.stop(config.LOCAL / "recording.wav")
        except RuntimeError as error:
            return self.app.fail(error)

        def listen(tell):
            try:
                return self.app.sarvam().listen(path)[0]
            finally:
                path.unlink(missing_ok=True)

        self.app.run("Saaras is listening", listen, self.use_text)


class IdeaPage(Page):
    def __init__(self, app):
        super().__init__(app, None)
        self.outer.setContentsMargins(0, 0, 0, 0)
        area, page = self.scrolling()
        page.setContentsMargins(0, 0, 0, 24)
        self.outer.addWidget(area)

        self.hero = Hero()
        self.headline = label("", "hero")
        self.help = label("Any Indian language, or English. Say the look too, for example soft pastel, dark 90s or black-and-white manga.")
        self.text = TextBox(92, "A night guard at an old fort hears her lost brother return as an enemy...")
        self.text.setAccessibleName("Your idea")
        self.text.left.connect(self.keep)
        self.speak = SpeakButton(app, self.heard, icon="mic")
        front = QVBoxLayout(self.hero)
        front.setContentsMargins(28, 22, 28, 18)
        front.setSpacing(10)
        front.addStretch(1)
        for widget in (self.headline, self.help, self.text, row(self.speak.button, self.speak.meter)):
            front.addWidget(widget)
        page.addWidget(self.hero)

        column = QVBoxLayout()
        column.setContentsMargins(28, 4, 18, 0)
        column.setSpacing(16)
        page.addLayout(column)

        self.cast_rows = QVBoxLayout()
        self.cast_inputs = []
        self.cast_key = None
        column.addWidget(label("Cast and languages", "heading"))
        column.addLayout(self.cast_rows)
        self.recall = button("Recall series actor", self.recall_actor)
        column.addWidget(row(button("Add role", lambda: self.add_role("hi-IN")), self.recall))
        self.automatic = QCheckBox("Unlimited length · time the film from the story")
        self.automatic.setChecked(True)
        self.manual = QCheckBox("If rig checks fail, consult the public Blender Manual using a fixed technical URL")
        self.manual.setToolTip("No story, project or design is sent.")
        self.direct = button("Direct locally", self.open_director)
        self.resume = button("Resume review", lambda: self.open_director(True))
        column.addWidget(label("Director · offline", "heading"))
        column.addWidget(row(self.direct, self.resume))
        column.addWidget(self.manual)
        self.length = QSpinBox()
        self.length.setRange(1, 2_147_483_647)
        self.length.setDisabled(self.automatic.isChecked())
        self.automatic.toggled.connect(self.length.setDisabled)
        self.length.setValue(30)
        self.length.setSuffix(" seconds")
        self.style = PictureChoice([(name, style["label"], ART / f"{name}.jpg") for name, style in CATALOGUE["styles"].items()])
        self.style.picked.connect(self.restyle)
        self.write = button("Write a new script", self.start, tip="Replaces the lines and shots of this project")
        column.addWidget(label("Base look", "heading"))
        column.addWidget(self.style)
        self.auto_style = QCheckBox("Choose the base look from my idea")
        self.auto_style.setToolTip("Describe the palette, lighting, outlines and movement in your idea. Click a look to lock it.")
        column.addWidget(self.auto_style)
        column.addWidget(self.automatic)
        fields = QHBoxLayout()
        fields.setSpacing(16)
        for text, field in (("Film length, at most", self.length),):
            name, pair = label(text, "soft", wrap=False), QVBoxLayout()
            name.setBuddy(field)
            pair.setSpacing(5)
            pair.addWidget(name)
            pair.addWidget(field)
            fields.addLayout(pair, 1)
        fields.addWidget(self.write, 0, Qt.AlignmentFlag.AlignBottom)
        column.addLayout(fields)
        self.silent = QCheckBox("Silent film · tell the story through movement, without voice calls")
        column.addWidget(self.silent)
        self.keep_builds = QCheckBox("Keep the selected actors, designs and voices when rewriting")
        column.addWidget(self.keep_builds)
        self.track_events = QCheckBox("Suggest story changes after writing · uses additional credits")
        column.addWidget(self.track_events)

        self.others = QWidget()
        films = QVBoxLayout(self.others)
        films.setContentsMargins(0, 0, 0, 0)
        films.setSpacing(10)
        self.projects = QWidget()
        films.addWidget(label("Open a film", "heading"))
        films.addWidget(self.projects)
        self.shown = self.spoken = None

        self.script = Panel("Script")
        self.title = QLineEdit()
        self.title.editingFinished.connect(self.rename)
        name = form()
        name.addRow("Title", self.title)
        self.script.box.addLayout(name)
        self.location = TextBox(68, "Describe a new place, light and landmarks. Keep the cast and script.")
        self.location.setAccessibleName("Location direction")
        self.location_store = self.script_mode = None
        self.redesign = button("Redesign location", self.rebuild_location)
        self.place_name = label("", "strong")
        self.script.add(self.place_name, self.location, row(self.redesign))
        self.lines = QWidget()
        self.script_hint = label("", "soft")
        self.script.add(self.lines, self.script_hint)
        column.addWidget(self.script)
        column.addWidget(self.others)
        column.addStretch(1)

    def begin_direction(self, label="Creator", rewrite=False):
        from .direction import interview
        from .review import Review
        prompt = self.text.toPlainText().strip()
        if not prompt:
            raise ValueError("Describe a scene first.")
        cast = {c["id"]: c for c in self.app.store.project["characters"]}
        data = interview(prompt, [box.currentData() for _,box,_ in self.cast_inputs],
                         None if self.auto_style.isChecked() else self.style.value(),
                         None if self.automatic.isChecked() else self.length.value(),
                         [cast[k] for k,_,_ in self.cast_inputs if k in cast] if self.keep_builds.isChecked() else [])
        self.keep()
        review = Review(self.app.home, self.app.store)
        if rewrite and review.data:
            data["answers"] = dict(review.data["interview"]["answers"])
        data["manual"] = self.manual.isChecked()
        review.start(data, label)
        return review

    def open_director(self, resume=False):
        from .review import Review
        from .review_dialog import DirectorDialog
        try:
            if resume:
                review = Review(self.app.home, self.app.store)
            else:
                folder = self.app.store.folder
                if folder and (folder / ".director" / "draft.json").is_file():
                    if QMessageBox.question(self, "Restart interview?", "Rewrite from Idea with your answers? This replaces the working draft. Saved cuts stay available.") != QMessageBox.StandardButton.Yes:
                        return
                review = self.begin_direction(rewrite=True)
            DirectorDialog(self.app, review).exec()
        except (ValueError, OSError, RuntimeError, sqlite3.Error, KeyError, TypeError, AttributeError) as error:
            self.app.fail(error)
        self.app.refresh()

    def rebuild_location(self):
        description = self.location.toPlainText().strip()
        if not description:
            return self.app.fail("Describe the new location first.")
        store = self.app.store

        def done(setting):
            store.apply({**store.project, "setting": setting})
            self.app.refresh()
            self.app.say("Location updated. Render a still on Shots to see it.")

        self.app.run("Designing the location", lambda tell: director.redesign_location(self.app.sarvam(), description), done)

    def recall_actor(self):
        try:
            absent = series.absent_cast(self.app.home, self.app.store.project)
            if not absent:
                return self.app.say("All previously approved actors are already here.")
            choices = {f"{actor['name']} · {key}": key for key, (actor, _) in absent.items()}
            name, ok = QInputDialog.getItem(self, "Series cast", "Restore design and voice", list(choices), 0, False)
            if ok:
                series.recall(self.app.home, self.app.store, choices[name])
                self.app.refresh()
        except (ValueError, KeyError, OSError, series.sqlite3.Error) as error:
            self.app.fail(error)

    def add_role(self, language, actor=None):
        box = combo(self.app.languages())
        box.setAccessibleName(f"Language for role {len(self.cast_inputs) + 1}")
        choose(box, language)
        identity = actor["id"] if actor else None
        name = label(actor["name"] if actor else "New role")
        up = button("Move up", lambda: self.reorder(identity))
        up.setVisible(bool(actor))
        remove = button("Omit", lambda: self.remove_role(box))
        controls = row(name, box, up, remove, stretch=name)
        self.cast_rows.addWidget(controls)
        self.cast_inputs.append((identity, box, controls))

    def remove_role(self, box):
        if len(self.cast_inputs) < 2:
            return self.app.say("Keep at least one role.")
        item = next(item for item in self.cast_inputs if item[1] is box)
        self.cast_inputs.remove(item)
        item[2].hide()
        item[2].deleteLater()

    def reorder(self, identity):
        store = self.app.store
        index = next(i for i, item in enumerate(self.cast_inputs) if item[0] == identity)
        if index == 0:
            return
        prior = self.cast_inputs[index - 1][0]
        ids = [c["id"] for c in store.project["characters"]]
        store.apply(series.move_actor(store.project, identity, ids.index(prior) - ids.index(identity)))
        cast = store.project["characters"]
        self.cast_key = (store, [(c["id"], c["language"], c["name"]) for c in cast])
        item = self.cast_inputs.pop(index)
        self.cast_inputs.insert(index - 1, item)
        self.cast_rows.insertWidget(index - 1, item[2])
        self.app.refresh()

    def offer_languages(self):
        cast = self.app.store.project["characters"]
        key = (self.app.store, [(c["id"], c["language"], c["name"]) for c in cast])
        if key != self.cast_key:
            self.cast_key = key
            for _, _, controls in self.cast_inputs:
                controls.hide()
                controls.deleteLater()
            self.cast_inputs.clear()
            for actor in cast:
                self.add_role(actor["language"], actor)
            if not cast:
                self.add_role("hi-IN")
                self.add_role("mr-IN")
        for _, box, _ in self.cast_inputs:
            offer(box, self.app.languages())
        self.first = self.cast_inputs[0][1]
        self.second = self.cast_inputs[1][1] if len(self.cast_inputs) > 1 else None

    def restyle(self):
        self.auto_style.setChecked(False)
        self.app.store.apply({**self.app.store.project, "style": self.style.value()})
        self.app.refresh()

    def rename(self):
        title = self.title.text().strip()
        if title and title != self.app.store.project["title"]:
            self.app.store.apply({**self.app.store.project, "title": title})
        self.app.refresh()

    def heard(self, text):
        self.text.show_text(f"{self.text.toPlainText().rstrip()} {text}".strip())
        self.keep()

    def keep(self):
        idea = self.text.toPlainText().strip()
        if idea != self.app.store.project["idea"]:
            self.app.store.apply({**self.app.store.project, "idea": idea})
            self.app.refresh()

    def start(self):
        idea = self.text.toPlainText().strip()
        if not idea:
            self.text.setFocus()
            return self.app.say("Describe the scene first: who is there, and what happens?")
        self.keep()
        if self.app.store.project["shots"] and QMessageBox.question(
                self, "Replace the script?", "A new script replaces the generated cast, location, lines and shots. Imported characters with matching IDs stay. Workshop roles follow your selection. You can undo it.") != QMessageBox.StandardButton.Yes:
            return
        languages = [box.currentData() for _, box, _ in self.cast_inputs]
        original = self.app.store.project
        track = self.track_events.isChecked()
        seconds = None if self.automatic.isChecked() else self.length.value()

        chosen_style = None if self.auto_style.isChecked() else self.style.value()
        brief = idea if not chosen_style else f"{idea}\nRequired visual style: {chosen_style}."
        options = {"silent": True} if self.silent.isChecked() else {}
        if original.get("history") or original.get("series"):
            options["episode"] = original
        cast = self.app.store.project["characters"]
        if self.keep_builds.isChecked():
            by_id = {c["id"]: c for c in cast}
            roles = {i: by_id[key] for i, (key, _, _) in enumerate(self.cast_inputs) if key in by_id}
            if roles:
                options["roles"] = roles
        existing = {c["id"]: c.get("source") for c in cast}
        missing = {}

        def write(tell):
            try:
                script = director.write_script(self.app.sarvam(), brief, seconds, languages, **options)
            except director.PlanError as error:
                if "shots" not in (error.plan or {}):  # it failed before there was a film to correct
                    raise RuntimeError("Sarvam 105B could not turn this idea into a script. Try again, or describe it differently.") from None
                return error.plan, error
            for actor in script["characters"]:
                if actor.get("source") or (existing.get(actor["id"]) or {}).get("type") == "vrm":
                    continue
                tell(self.app.progress, f"Designing {actor['name']}")
                try:
                    answer = designer.design_character(self.app.sarvam(), actor["description"])
                except (RuntimeError, ValueError) as problem:
                    return script, RuntimeError(str(problem))
                actor["source"] = {"type": "design", "design": answer["design"]}
                missing[actor["id"]] = answer["not_available"]
            if "setting" in script:
                designs = [actor["source"]["design"] for actor in script["characters"] if (actor.get("source") or {}).get("type") == "design"]
                script["setting"] = director.stand_out(script["setting"], [d["colours"]["main"] for d in designs if d["stance"] != "person"])
            if track:
                draft = director.apply_script(original, script, idea)
                draft.pop("proposals", None)
                try:
                    tracked = director.track_events(self.app.sarvam(), draft)
                    script["proposals"] = tracked["proposals"]
                except (ValueError, RuntimeError) as error:
                    return script, RuntimeError(f"Event tracking failed. {error}")
            return script, None

        def done(answer):
            if self.app.store.project is not original:
                return self.app.fail("The project changed while writing. Generate again to use the latest cast.")
            script, error = answer
            if chosen_style:
                script = {**script, "style": chosen_style}
            project = director.apply_script(self.app.store.project, script, idea)
            if "proposals" in script:
                project["proposals"] = script["proposals"]
            self.app.store.apply({**project, "max_seconds": seconds, "main_film": False})
            self.app.store.name_folder()
            self.app.pages["Characters"].missing = missing
            self.app.refresh()
            if error and not isinstance(error, director.PlanError):
                return self.app.fail(f"Script saved. Finish the designs on Characters. {error}")
            chosen = f" Base look: {CATALOGUE['styles'][script['style']]['label']}." if script.get("style") else ""
            if script.get("proposals"):
                chosen += " Review suggestions in Shots → Story continuity."
            self.app.say(("The script is ready." if not error else "The script needs a few corrections. They are listed on the Shots screen.") + chosen)

        self.app.run("Planning the script, location and shots", write, done)

    def refresh(self):
        self.offer_languages()
        if self.location_store is not self.app.store:
            self.location.show_text("")
            self.location_store = self.app.store
            limit = self.app.store.project["max_seconds"]
            self.automatic.setChecked(limit is None)
            self.length.setValue(30 if limit is None else max(1, min(self.length.maximum(), round(limit))))
            self.auto_style.setChecked(True)
            self.manual.setChecked(False)
            self.keep_builds.setChecked(True)
            self.track_events.setChecked(False)
            self.script_mode = None
        project = self.app.store.project
        mode = bool(project["shots"] and not project["lines"])
        if mode != self.script_mode:
            self.silent.setChecked(mode)
            self.script_mode = mode
        self.recall.setVisible(bool(project.get("series")))
        self.keep_builds.setVisible(bool(project["characters"]))
        if not self.text.hasFocus():
            self.text.show_text(project["idea"])
        self.style.choose(project.get("style", DEFAULT_STYLE))
        names = {c["id"]: c["name"] for c in project["characters"]}
        self.redesign.setEnabled(not self.app.worker.busy)
        setting = project.get("setting", {})
        art = setting.get("art")
        details = f"   ·   {len(setting['layers'])} layers   ·   {FPS // art['hold']} poses/s" if art else ""
        self.place_name.setTextFormat(Qt.TextFormat.PlainText)
        self.place_name.setText(setting.get("name", "") + details)
        written = bool(project["shots"])
        self.headline.setTextFormat(Qt.TextFormat.PlainText if written else Qt.TextFormat.RichText)  # a title may come from a model or a file
        self.headline.setText(project["title"] if written else '<p style="line-height: 78%">Speak a scene.<br>Watch it become anime.</p>')
        self.help.setVisible(not written)
        self.hero.setFixedHeight(300 if written else 380)
        self.hero.feature(next((picture for picture in (self.app.store.picture(s["id"])[0] for s in project["shots"]) if picture), None))
        self.script.setVisible(written)
        if not self.title.hasFocus():
            self.title.setText(project["title"])
        self.script_hint.setText("You can change every line on the Shots screen." if project["lines"] else
                                 "Silent film. Edit the gestures and cameras on the Shots screen.")
        self.lines = self._replaced(self.script, self.lines, [
            (names.get(l["who"], l["who"]), CATALOGUE["directions"].get(l["direction"], {}).get("label", "?"), l["text"], l["meaning"]) for l in project["lines"]])
        self.write.setVisible(bool(project["shots"] or project["characters"]))
        self.direct.setEnabled(not self.app.worker.busy)
        self.resume.setEnabled(not self.app.worker.busy)
        folder = self.app.store.folder
        self.resume.setVisible(bool(folder and (folder / ".director" / "draft.json").is_file()))
        self.write.setEnabled(not self.app.worker.busy)
        for field in (self.silent, self.auto_style, self.style, self.keep_builds, self.track_events, self.recall):
            field.setEnabled(not self.app.worker.busy)
        self.show_projects(new=not project["shots"] and not project["idea"])

    @staticmethod
    def _replaced(panel, old, lines):
        """The script as a table: who speaks and how, and the words above their meaning."""
        table = QWidget()
        grid = QGridLayout(table)
        grid.setContentsMargins(0, 4, 0, 4)
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(2)
        grid.setColumnStretch(1, 1)
        for number, (who, direction, text, meaning) in enumerate(lines):
            for part, (left, right) in enumerate(((label(who, "strong"), label(text, "strong")), (label(direction, "soft"), label(meaning, "soft")))):
                grid.addWidget(left, number * 3 + part, 0, Qt.AlignmentFlag.AlignTop)
                grid.addWidget(right, number * 3 + part, 1)
            grid.setRowMinimumHeight(number * 3 + 2, 8)
        panel.box.replaceWidget(old, table)
        old.hide()
        old.deleteLater()
        return table

    def show_projects(self, new):
        """Only while the project is empty: a way back to the films that are there already, and an example."""
        found = self.app.recent() if new else []
        self.others.setVisible(new)
        if new and found != self.shown:
            self.shown, holder = found, QWidget()
            grid = QGridLayout(holder)
            grid.setContentsMargins(0, 0, 0, 0)
            grid.setSpacing(8)
            films = [(title, lambda folder=folder: self.app.open_store(lambda: Store(folder)), str(folder), poster(folder)) for title, folder in found]
            example = ("Example: The Last Gate", self.app.open_example, "Our own film, as a copy. Works without an API key", ART / "gate.jpg")
            for number, (title, start, tip, picture) in enumerate([example, *films]):
                film = PictureCard(picture, title, QSize(220, 112))
                film.setToolTip(tip)
                film.clicked.connect(lambda _, start=start: start())
                grid.addWidget(film, number // 4, number % 4)
            for column in range(4):
                grid.setColumnStretch(column, 1)
            self.others.layout().replaceWidget(self.projects, holder)
            self.projects.hide()
            self.projects.deleteLater()
            self.projects = holder
