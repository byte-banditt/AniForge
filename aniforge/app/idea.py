"""Screen 1: speak or type an idea. Sarvam 105B writes the script and the shots."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QLineEdit, QMessageBox, QProgressBar, QSpinBox, QWidget

from .. import config
from ..sarvam import director
from ..shared.formats import CATALOGUE, DEFAULT_STYLE
from .recorder import MAX_SECONDS, Recorder
from .store import Store
from .ui import Page, Panel, TextBox, button, choose, combo, form, label, offer, row

FIELD = 340  # a list of a few words does not need the whole width


class SpeakButton:
    """Record, then let Saaras write the words down. Used wherever the user can speak instead of type."""

    def __init__(self, app, use_text, text="Record"):
        self.app, self.use_text, self.text = app, use_text, text
        self.recorder = Recorder(app)
        self.button = button(text, self.press)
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
        super().__init__(app, "Idea")
        area, column = self.scrolling()
        self.outer.addWidget(area)

        self.text = TextBox(150, "A night guard at an old fort hears her lost brother return as an enemy...")
        self.text.setAccessibleName("Your idea")
        self.text.left.connect(self.keep)
        self.speak = SpeakButton(app, self.heard)
        self.first, self.second = combo([]), combo([])
        self.offer_languages()
        choose(self.first, "hi-IN")
        choose(self.second, "mr-IN")
        self.length = QSpinBox()
        self.length.setRange(15, 60)
        self.length.setValue(30)
        self.length.setSuffix(" seconds")
        self.style = combo([(name, style["label"]) for name, style in CATALOGUE["styles"].items()], self.restyle)
        self.write = button("Write a new script", self.start, tip="Replaces the lines and shots of this project")
        for field in (self.first, self.second, self.length, self.style):
            field.setFixedWidth(FIELD)

        idea = Panel("Describe the scene")
        idea.add(label("Speak in any Indian language or in English, or type. You can correct the text before going on. "
                       "Say the anime style too, for example soft pastel, dark 90s or black-and-white manga.", "soft"),
                 row(self.speak.button, self.speak.meter), self.text)
        fields = form()
        fields.addRow("First character speaks", self.first)
        fields.addRow("Second character speaks", self.second)
        fields.addRow("Film length, at most", self.length)
        fields.addRow("Anime style", self.style)
        idea.box.addLayout(fields)
        idea.add(row(self.write))

        self.others = Panel("Or open a film")
        self.projects = QWidget()
        self.others.add(self.projects)
        self.shown = self.spoken = None

        self.script = Panel("Script")
        self.title = QLineEdit()
        self.title.editingFinished.connect(self.rename)
        name = form()
        name.addRow("Title", self.title)
        self.script.box.addLayout(name)
        self.lines = QWidget()
        self.script.add(self.lines, label("You can change every line on the Shots screen.", "soft"))
        for panel in (idea, self.script, self.others):
            column.addWidget(panel)
        column.addStretch(1)

    def offer_languages(self):
        offer(self.first, self.app.languages())
        offer(self.second, [("", "No second character"), *self.app.languages()])

    def restyle(self):
        self.app.store.apply({**self.app.store.project, "style": self.style.currentData()})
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
                self, "Replace the script?", "A new script replaces the lines and shots of this project. You can undo it.") != QMessageBox.StandardButton.Yes:
            return
        languages = [code for code in (self.first.currentData(), self.second.currentData()) if code]
        seconds = float(self.length.value())

        def write(tell):
            try:
                return director.write_script(self.app.sarvam(), idea, seconds, languages), None
            except director.PlanError as error:
                if "shots" not in (error.plan or {}):  # it failed before there was a film to correct
                    raise RuntimeError("Sarvam 105B could not turn this idea into a script. Try again, or describe it differently.") from None
                return error.plan, error

        def done(answer):
            script, error = answer
            project = director.apply_script(self.app.store.project, script, idea)
            self.app.store.apply({**project, "max_seconds": seconds, "main_film": False})
            self.app.store.name_folder()
            self.app.refresh()
            chosen = f" The style closest to your description is {CATALOGUE['styles'][script['style']]['label']}." if script.get("style") else ""
            self.app.say(("The script is ready." if not error else "The script needs a few corrections. They are listed on the Shots screen.") + chosen)

        self.app.run("Sarvam 105B is writing the script", write, done)

    def refresh(self):
        self.offer_languages()
        project = self.app.store.project
        spoken = [c["language"] for c in project["characters"]]
        if spoken and spoken != self.spoken:  # as in the open film, until the user chooses something else for a new script
            choose(self.first, spoken[0])
            choose(self.second, spoken[1] if len(spoken) > 1 else "")
        elif self.spoken and not spoken:
            choose(self.first, "hi-IN")
            choose(self.second, "mr-IN")
        self.spoken = spoken
        if not self.text.hasFocus():
            self.text.show_text(project["idea"])
        choose(self.style, project.get("style", DEFAULT_STYLE))
        names = {c["id"]: c["name"] for c in project["characters"]}
        self.script.setVisible(bool(project["shots"]))
        if not self.title.hasFocus():
            self.title.setText(project["title"])
        self.lines = self._replaced(self.script, self.lines, [
            (names.get(l["who"], l["who"]), CATALOGUE["directions"].get(l["direction"], {}).get("label", "?"), l["text"], l["meaning"]) for l in project["lines"]])
        self.write.setVisible(bool(project["shots"]))
        self.write.setEnabled(not self.app.worker.busy)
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
            films = [button(title, lambda folder=folder: self.app.open_store(lambda: Store(folder)), tip=str(folder)) for title, folder in found]
            for number, film in enumerate([*films, button("Example: The Last Gate", self.app.open_example, tip="Our own film, as a copy. Works without an API key")]):
                grid.addWidget(film, number // 3, number % 3)
            for column in range(3):
                grid.setColumnStretch(column, 1)
            self.others.box.replaceWidget(self.projects, holder)
            self.projects.hide()
            self.projects.deleteLater()
            self.projects = holder
