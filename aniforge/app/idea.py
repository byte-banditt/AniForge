"""Screen 1: speak or type an idea. Sarvam 105B writes the script and the shots."""

from PySide6.QtWidgets import QMessageBox, QProgressBar, QSpinBox

from .. import config
from ..sarvam import director
from ..shared.formats import CATALOGUE, DEFAULT_STYLE
from .recorder import MAX_SECONDS, Recorder
from .ui import Page, Panel, TextBox, button, choose, combo, form, label, offer, row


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
        self.write = button("Write the script", self.start, main=True)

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
        column.addWidget(idea)

        self.script = Panel()
        self.title, self.lines = label("", "heading"), label()
        self.script.add(self.title, self.lines, row(button("Go to characters", lambda: app.show_page("Characters"))))
        column.addWidget(self.script)
        column.addStretch(1)

    def offer_languages(self):
        offer(self.first, self.app.languages())
        offer(self.second, [("", "No second character"), *self.app.languages()])

    def restyle(self):
        self.app.store.apply({**self.app.store.project, "style": self.style.currentData()})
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
            return self.app.fail("Describe the scene first.")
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
        if not self.text.hasFocus():
            self.text.show_text(project["idea"])
        choose(self.style, project.get("style", DEFAULT_STYLE))
        names = {c["id"]: c["name"] for c in project["characters"]}
        self.script.setVisible(bool(project["lines"]))
        self.title.setText(project["title"])
        self.lines.setText("\n\n".join(
            f"{names.get(l['who'], l['who'])}, {CATALOGUE['directions'].get(l['direction'], {}).get('label', '?').lower()}:  {l['text']}\n{l['meaning']}" for l in project["lines"]))
        self.write.setEnabled(not self.app.worker.busy)
