"""The main window: the menu, the screens, and the one place where slow work is started."""

from pathlib import Path

from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QButtonGroup, QFileDialog, QHBoxLayout, QMainWindow, QMessageBox, QPushButton, QStackedWidget, QVBoxLayout, QWidget

from .. import config
from ..sarvam.budget import Ledger
from ..sarvam.client import Sarvam
from ..sarvam.voices import Flash, load_voice_model
from ..shared.formats import LANGUAGES
from ..shared import formats
from .blender import Blender
from .captions import draw_captions
from .characters import CharactersPage
from .export import ExportPage
from .idea import IdeaPage
from .settings import SettingsPage
from .shots import ShotsPage
from .store import HOME, Store
from .ui import STYLE, button, label
from .work import Worker

SAMPLES = Path(formats.__file__).parent


class Window(QMainWindow):
    def __init__(self, store=None, home=None):
        super().__init__()
        self.store, self.home, self._sarvam = store or Store(), home or HOME, None
        self.worker = Worker(self)
        self.worker.changed.connect(self.refresh)
        self.setStyleSheet(STYLE)
        self.resize(1280, 820)
        self.setMinimumSize(1000, 640)

        self.pages = {"Idea": IdeaPage(self), "Characters": CharactersPage(self), "Shots": ShotsPage(self), "Export": ExportPage(self), "Settings": SettingsPage(self)}
        self.stack, self.tabs, side = QStackedWidget(), QButtonGroup(self), QVBoxLayout()
        side.setContentsMargins(12, 20, 12, 16)
        side.setSpacing(4)
        side.addWidget(label("AniForge", "heading"))
        self.project_name = label("", "soft")
        side.addWidget(self.project_name)
        side.addSpacing(14)
        self.buttons = {}
        for number, (name, page) in enumerate(self.pages.items(), 1):
            self.stack.addWidget(page)
            tab = QPushButton(name)
            tab.setCheckable(True)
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
        sidebar.setFixedWidth(190)
        sidebar.setLayout(side)

        self.message, self.stop_button = label("", "soft"), button("Stop", self.worker.stop)
        foot = QHBoxLayout()
        foot.setContentsMargins(28, 0, 28, 14)
        foot.addWidget(self.message, 1)
        foot.addWidget(self.stop_button)
        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.addWidget(self.stack, 1)
        right.addLayout(foot)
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
        action(file, "New project", lambda: self.open_store(Store), QKeySequence.StandardKey.New)
        action(file, "Open project...", self.open_dialog, QKeySequence.StandardKey.Open)
        file.addSeparator()
        action(file, "Open the sample project", lambda: self.open_store(lambda: Store.copy_of(SAMPLES / "sample_project", self.home)))
        action(file, "Open The Last Gate", lambda: self.open_store(lambda: Store.copy_of(SAMPLES / "last_gate", self.home)))
        self.undo_action = action(edit, "Undo", lambda: self.step(self.store.undo), QKeySequence.StandardKey.Undo)
        self.redo_action = action(edit, "Redo", lambda: self.step(self.store.redo), QKeySequence.StandardKey.Redo)

    # --- projects ---

    def open_dialog(self):
        folder = QFileDialog.getExistingDirectory(self, "Open a project folder", str(self.home if self.home.is_dir() else Path.home()))
        if folder:
            self.open_store(lambda: Store(folder))

    def open_store(self, make):
        if self.worker.busy:
            return self.say_busy()
        try:
            store = make()
        except (OSError, ValueError) as error:
            return self.fail(f"This project could not be opened. {error}")
        self.store = store
        self.pages["Characters"].missing.clear()
        self.pages["Export"].film = None
        self.say("")
        self.refresh()

    def step(self, undo_or_redo):
        undo_or_redo()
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
        store, blender = self.store, self.blender()

        def task(tell):
            job = store.build(mode, shots)
            draw_captions(job, store.job_folder)
            blender.run(store.job_folder, on_event=lambda e: tell(lambda e: event(e, job), e))

        def finished(_):
            always()
            done()
            self.refresh()

        if not self.run(text, task, finished, always, blender.stop):
            always()

    def show_page(self, name):
        self.stack.setCurrentWidget(self.pages[name])
        self.buttons[name].setChecked(True)
        self.refresh()

    def say(self, text):
        self.message.setText(text)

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
        self.setWindowTitle(f"{self.store.project['title']} - AniForge")
        self.undo_action.setEnabled(self.store.can_undo)
        self.redo_action.setEnabled(self.store.can_redo)

    def refresh(self):
        self.show_state()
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
        self.stop_button.setVisible(self.worker.can_stop)
        self.stack.currentWidget().refresh()

    def closeEvent(self, event):
        self.pages["Shots"].commit()
        self.pages["Idea"].keep()
        self.worker.stop()
        super().closeEvent(event)
