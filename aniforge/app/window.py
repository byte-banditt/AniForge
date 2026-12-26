"""The main window: the menu, the screens, and the one place where slow work is started."""

from pathlib import Path

from PySide6.QtCore import QSize
from PySide6.QtGui import QAction, QIcon, QKeySequence
from PySide6.QtWidgets import (QButtonGroup, QInputDialog, QFileDialog, QFrame, QHBoxLayout, QMainWindow, QMessageBox, QProgressBar, QPushButton, QStackedWidget, QVBoxLayout,
                               QWidget)

from .. import config
from ..sarvam.budget import Ledger
from ..sarvam.client import Sarvam
from ..sarvam.voices import Flash, load_voice_model
from ..shared.formats import LANGUAGES
from ..shared import formats
from ..shared.job import available_mb
from . import series
from .blender import Blender, BlenderError
from .captions import draw_captions
from .characters import CharactersPage
from .export import ExportPage
from .idea import IdeaPage
from .settings import SettingsPage
from .scene import BurningButton, Wipe, calm
from .shots import ShotsPage
from .steps import done, next_step, problem_shot
from .store import HOME, Store, recent
from .ui import STYLE, button, label, step_icon
from .work import Worker

SAMPLES = Path(formats.__file__).parent


class Window(QMainWindow):
    def __init__(self, store=None, home=None):
        super().__init__()
        self.store, self.home, self._sarvam = store or Store(home=home), home or HOME, None
        self.worker = Worker(self)
        self.worker.changed.connect(self.refresh)
        self.setStyleSheet(STYLE)
        self.resize(1280, 820)
        self.setMinimumSize(1090, 640)

        self.pages = {"Idea": IdeaPage(self), "Characters": CharactersPage(self), "Shots": ShotsPage(self), "Export": ExportPage(self), "Settings": SettingsPage(self)}
        self.stack, self.tabs, side = QStackedWidget(), QButtonGroup(self), QVBoxLayout()
        side.setContentsMargins(12, 20, 12, 16)
        side.setSpacing(5)
        side.addWidget(label("AniForge", "title"))
        side.addSpacing(6)
        self.project_name, self.saved = label("", "strong"), label("", "soft")
        side.addWidget(self.project_name)
        side.addWidget(self.saved)
        side.addSpacing(14)
        self.buttons = {}
        for number, (name, page) in enumerate(self.pages.items(), 1):
            self.stack.addWidget(page)
            tab = QPushButton(name)
            tab.setCheckable(True)
            tab.setIconSize(QSize(22, 22))
            tab.setShortcut(QKeySequence(f"Ctrl+{number}"))
            tab.clicked.connect(lambda _, name=name: self.show_page(name))
            self.tabs.addButton(tab)
            self.buttons[name] = tab
            if name == "Settings":
                side.addStretch(1)
            side.addWidget(tab)
        self.credits = label("", "soft")
        side.addWidget(self.credits)
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(196)
        sidebar.setLayout(side)

        # The bar at the bottom. Its burning button always does the next step, whatever screen is open.
        self.step_text, self.message, self.bar, self._step = label("", "strong"), label("", "soft"), QProgressBar(), None
        self.next_button, self.stop_button = BurningButton(self.do_next), button("Stop", self.worker.stop)
        self.bar.setTextVisible(False)
        self.bar.setFixedWidth(220)
        self.bar.setAccessibleName("Progress")
        words = QVBoxLayout()
        words.setSpacing(2)
        words.addWidget(self.step_text)
        words.addWidget(self.message)
        footer = QFrame()
        footer.setObjectName("footer")
        foot = QHBoxLayout(footer)
        foot.setContentsMargins(28, 6, 18, 6)
        foot.setSpacing(14)
        foot.addLayout(words, 1)
        for widget in (self.bar, self.stop_button, self.next_button):
            foot.addWidget(widget)
        footer.setMinimumHeight(78)
        self.wipe = Wipe(self.stack)
        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)
        right.addWidget(self.stack, 1)
        right.addWidget(footer)
        whole = QHBoxLayout()
        whole.setContentsMargins(0, 0, 0, 0)
        whole.setSpacing(0)
        whole.addWidget(sidebar)
        whole.addLayout(right, 1)
        center = QWidget()
        center.setLayout(whole)
        self.setCentralWidget(center)
        self._menus()
        self.show_page("Idea")

    def _menus(self):
        def action(menu, text, slot, key=None):
            made = QAction(text, self)
            made.triggered.connect(lambda: slot())
            if key:
                made.setShortcut(key)
            menu.addAction(made)
            return made

        file, edit = self.menuBar().addMenu("File"), self.menuBar().addMenu("Edit")
        action(file, "New project", self.new_project, QKeySequence.StandardKey.New)
        action(file, "Open project...", self.open_dialog, QKeySequence.StandardKey.Open)
        action(file, "Approve episode version…", self.approve_episode)
        action(file, "Open approved version as draft…", lambda: self.from_series(False))
        action(file, "New episode from series…", lambda: self.from_series(True))
        self.recent_menu = file.addMenu("Open recent")
        self.recent_menu.aboutToShow.connect(self.fill_recent)
        file.addSeparator()
        action(file, "Open the sample project", lambda: self.open_store(lambda: Store.copy_of(SAMPLES / "sample_project", self.home)))
        action(file, "Open The Last Gate", self.open_example)
        action(file, "Open Afterglow", lambda: self.open_store(lambda: Store.copy_of(SAMPLES / "afterglow", self.home)))
        self.undo_action = action(edit, "Undo", lambda: self.step(self.store.undo), QKeySequence.StandardKey.Undo)
        self.redo_action = action(edit, "Redo", lambda: self.step(self.store.redo), QKeySequence.StandardKey.Redo)

    # --- projects ---

    def new_project(self):
        self.open_store(lambda: Store(home=self.home))

    def open_dialog(self):
        folder = QFileDialog.getExistingDirectory(self, "Open a project folder", str(self.home if self.home.is_dir() else Path.home()))
        if folder:
            self.open_store(lambda: Store(folder))

    def recent(self):
        """The projects in the home folder, without the open one."""
        return [(title, folder) for title, folder in recent(self.home) if folder != self.store.folder]

    def fill_recent(self):
        self.recent_menu.clear()
        for title, folder in self.recent():
            self.recent_menu.addAction(title, lambda folder=folder: self.open_store(lambda: Store(folder))).setToolTip(str(folder))
        if self.recent_menu.isEmpty():
            self.recent_menu.addAction("No other projects yet").setEnabled(False)

    def approve_episode(self):
        if self.worker.busy:
            return self.say_busy()
        self.keep()
        if QMessageBox.question(self, "Approve episode", "Save the current cast, designs, voices and approved history as a new local version? Pending suggestions are excluded.") != QMessageBox.StandardButton.Yes:
            return
        try:
            snapshot = series.approve(self.home, self.store)
        except (ValueError, OSError, series.sqlite3.Error) as error:
            return self.fail(error)
        self.refresh()
        message = f"Episode {snapshot['episode']} saved as series version {snapshot['revision']}."
        if snapshot.get("review_shots"):
            message += " Review later shots for continuity — " + ", ".join(snapshot["review_shots"])
        self.say(message)

    def from_series(self, sequel):
        if self.worker.busy:
            return self.say_busy()
        try:
            records = series.versions(self.home)
            if not records:
                return self.say("Approve an episode first to start a local series.")
            choices = {f"{title} · {s[:8]} · Episode {e} · v{r}": (s, r) for s, r, e, title in records}
            choice, ok = QInputDialog.getItem(self, "Local series", "Approved episode", list(choices), 0, False)
            if ok:
                self.open_store(lambda: series.open_version(self.home, *choices[choice], sequel=sequel))
        except (OSError, series.sqlite3.Error) as error:
            self.fail(error)

    def open_example(self):
        """Our own film, as a copy. It opens without a key."""
        self.open_store(lambda: Store.copy_of(SAMPLES / "last_gate", self.home))

    def open_store(self, make):
        if self.worker.busy:
            return self.say_busy()
        self.keep()
        try:
            store = make()
        except (OSError, ValueError) as error:
            return self.fail(f"This project could not be opened. {error}")
        self.store = store
        self.pages["Characters"].missing.clear()
        self.pages["Export"].forget()
        self.say("")
        self.refresh()

    def keep(self):
        """Save what is still being typed in the open project. Then no text box holds on to words of another project."""
        page = self.stack.currentWidget()
        if page is self.pages["Idea"]:
            page.keep()
        elif page is self.pages["Shots"]:
            page.commit()
        if self.focusWidget():
            self.focusWidget().clearFocus()

    def step(self, undo_or_redo):
        self.keep()
        undo_or_redo()
        self.say("Undone." if undo_or_redo == self.store.undo else "Redone.")
        self.refresh()

    # --- shared by the screens ---

    @property
    def voice(self):
        return self.voice_model()

    def voice_model(self):
        try:
            return load_voice_model(config.settings()["voice_model"])
        except (ValueError, KeyError, OSError):
            return Flash()

    def languages(self):
        """[(code, name)] that the voice model can speak. A story in another language would stop at its first voice."""
        voices = self.voice_model().voices
        return [(code, name) for code, name in LANGUAGES.items() if voices.get(code)]

    def has_blender(self):
        return Path(config.settings()["blender"]).is_file()

    def sarvam(self):
        if not self._sarvam:
            self._sarvam = Sarvam()
        return self._sarvam

    def forget_sarvam(self):
        self._sarvam = None

    def blender(self):
        return Blender(config.settings()["blender"])

    def run(self, text, task, done, failed=None, stop=None):
        """Start slow work. `failed` runs in addition to showing the reason."""
        def fail(error):
            if failed:
                failed()
            self.fail(error)

        self.say("")
        if not self.worker.start(text, task, done, fail, stop):
            self.say_busy()
            return False
        return True

    def start_render(self, mode, shots, text, done, event=lambda event, job: None, always=lambda: None):
        """Build the job and let Blender work on it."""
        store, blender, project = self.store, self.blender(), self.store.project

        def task(tell):
            job = store.build(mode, shots, memory=available_mb())
            draw_captions(job, store.job_folder)
            try:
                blender.run(store.job_folder, on_event=lambda e: tell(lambda e: event(e, job), e))
            except BlenderError as error:
                if mode == "final":
                    saved = " The previous final is still available." if store.film("final") else ""
                    raise BlenderError(f"Final render failed.{saved} {error}") from error
                if job["mode"] != "preview" or not any(word in str(error).lower() for word in ("memory", "allocation", "vram")):
                    raise
                job = store.build("still", shots, memory=0)
                blender.run(store.job_folder)
            return job

        def finished(job):
            store.remember_made(project, job)
            always()
            if mode == "preview" and job["mode"] == "still":
                self.show_page("Shots")
                self.say("Low memory. Showing storyboard stills with the complete cast.")
            else:
                done()
            self.refresh()

        if not self.run(text, task, finished, always, blender.stop):
            always()

    # --- the next step ---

    def next_step(self):
        return next_step(self.store, bool(self._sarvam or config.api_key()), self.has_blender())

    def do_next(self):
        self.keep()
        step = self.next_step()
        self.show_page(step.page)
        if step.name == "script":
            self.pages["Idea"].start()
        elif step.name == "characters":
            self.pages["Characters"].make_all()
        elif step.name in ("problem", "lengthen"):
            self.pages["Shots"].select(problem_shot(self.store.project, self.store.problems()[0]))
            if step.name == "lengthen":
                self.pages["Shots"].make_longer()
        elif step.name == "voices":
            self.pages["Export"].speak_all()
        elif step.name == "preview":
            self.pages["Export"].render_film("preview")
        elif step.name == "watch":
            self.pages["Export"].play()

    def show_next(self):
        step, busy, finished = self.next_step(), self.worker.busy, done(self.store)
        here = self.stack.currentWidget() is self.pages[step.page]
        self.step_text.setText(step.text)
        self.step_text.setVisible(not busy)
        self.message.setVisible(bool(self.message.text()))
        if self._step != (step.name, busy):  # something is over, and something new can be done
            self._step = (step.name, busy)
            self.next_button.flare()
        self.next_button.setText(step.button)
        self.next_button.updateGeometry()
        # A button that would only open the screen that is open already is no help.
        self.next_button.setVisible(not busy and not (here and step.name in ("settings", "watch")))
        self.bar.setVisible(busy)
        self.stop_button.setVisible(self.worker.can_stop)
        for number, (name, tab) in enumerate(self.buttons.items(), 1):
            if name == "Settings":
                state = "next" if step.page == name else ""
                tab.setIcon(step_icon("!", state) if state else QIcon())
            else:
                state = "done" if finished[name] else "next" if step.page == name else ""
                tab.setIcon(step_icon(number, state))
            tab.setToolTip({"done": "Done", "next": "The next step is here"}.get(state, ""))

    def show_page(self, name):
        if self.isVisible() and self.stack.currentWidget() is not self.pages[name] and not calm():
            self.wipe.hide()  # otherwise a stroke that is still moving would be part of the picture
            old = self.stack.grab()
            self.stack.setCurrentWidget(self.pages[name])
            self.wipe.start(old)
        self.stack.setCurrentWidget(self.pages[name])
        self.buttons[name].setChecked(True)
        self.refresh()

    def say(self, text):
        self.message.setText(text)
        self.message.setVisible(bool(text))

    def progress(self, text):
        self.worker.label = text
        self.say(f"{text}...")  # refresh() removes a message with dots when the work is over

    def say_busy(self):
        self.say(f"{self.worker.label}. Wait until this is finished.")

    def fail(self, error):
        box = QMessageBox(QMessageBox.Icon.Warning, "AniForge", "", QMessageBox.StandardButton.Ok, self)
        box.setText(str(error))
        box.open()

    def show_state(self):
        self.project_name.setText(self.store.project["title"])
        self.saved.setText("Saved automatically" if self.store.folder else "Nothing to save yet")
        self.setWindowTitle(f"{self.store.project['title']} - AniForge")
        self.undo_action.setEnabled(self.store.can_undo)
        self.redo_action.setEnabled(self.store.can_redo)
        self.show_next()

    def refresh(self):
        if not self.worker.busy:
            self.bar.setRange(0, 0)  # the next task shows only that something is going on, until it can count
        usage, voice = Ledger().summary(), self.voice
        note = f"{usage['spent']:.2f} credits counted"
        if usage["unpriced_characters"]:
            note += f"\n+ {usage['unpriced_characters']} unpriced characters"
        if voice.credits is None:
            note += "\nAccount billed. Speech excluded from local limit."
        self.credits.setText(f"{getattr(voice, 'display_name', voice.name)}\n{note}")
        if self.worker.busy:
            self.say(f"{self.worker.label}...")
        elif self.message.text().endswith("..."):
            self.say("")
        self.show_state()
        self.stack.currentWidget().refresh()

    def closeEvent(self, event):
        self.keep()
        self.worker.stop()
        super().closeEvent(event)
