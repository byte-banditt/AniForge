"""Settings: the Sarvam key, the voice model, where Blender is, and what has been spent."""

from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QLineEdit

from .. import config
from ..sarvam.budget import Ledger
from ..sarvam.voices import load_voice_model
from .ui import Page, Panel, button, choose, combo, form, label, row


class SettingsPage(Page):
    def __init__(self, app):
        super().__init__(app, "Settings")
        area, column = self.scrolling()
        self.outer.addWidget(area)

        sarvam = Panel("Sarvam")
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.setAccessibleName("Sarvam API key")
        self.key_state = label("", "soft")
        self.voice = combo([("flash", "Bulbul v4 Flash (public)"), ("preview", "Sarvam's latest TTS model (needs preview access)")], self.pick_voice)
        fields = form()
        fields.addRow("API key", row(self.key, button("Save key", self.save_key), stretch=self.key))
        fields.addRow("Voice model", self.voice)
        sarvam.box.addLayout(fields)
        sarvam.add(self.key_state)
        sarvam.add(label("What is sent to Sarvam: your recordings, your ideas and scripts, character descriptions, and the made voices when their words are checked. "
                         "Characters, pictures and videos stay on this computer. All voices in your films are AI-generated.", "soft"))

        blender = Panel("Blender")
        self.path = QLineEdit()
        self.path.editingFinished.connect(self.save_path)
        self.path_state = label("", "soft")
        blender.add(row(self.path, button("Choose", self.browse), stretch=self.path), self.path_state)

        money = Panel("Credits")
        self.money = label()
        money.add(self.money, label("Counted by this app from Sarvam's price list. Compare it with the Sarvam dashboard.", "soft"))
        for panel in (sarvam, blender, money):
            column.addWidget(panel)
        column.addStretch(1)

    def save_key(self):
        try:
            if self.key.text().strip():
                config.save_api_key(self.key.text())
        except (ValueError, OSError) as error:
            return self.app.fail(error)
        self.key.clear()
        self.app.forget_sarvam()
        self.app.refresh()

    def pick_voice(self):
        try:
            load_voice_model(self.voice.currentData())
        except (ValueError, KeyError, OSError) as error:
            self.refresh()
            return self.app.fail(error)
        config.save_settings(voice_model=self.voice.currentData())
        self.app.forget_sarvam()
        self.app.refresh()

    def browse(self):
        path, _ = QFileDialog.getOpenFileName(self, "Where is Blender?")
        if path:
            inside = Path(path) / "Contents/MacOS/Blender"  # on a Mac the user picks Blender.app
            self.path.setText(str(inside if inside.is_file() else path))
            self.save_path()

    def save_path(self):
        if self.path.text().strip() != config.settings()["blender"]:
            config.save_settings(blender=self.path.text().strip())
        self.refresh()

    def refresh(self):
        settings, spent = config.settings(), Ledger().summary()
        self.key_state.setText("\u2713 A key is saved in the .env file on this computer." if config.api_key() else "No key yet. Paste yours above and press Save key. Samples open without one.")
        choose(self.voice, settings["voice_model"])
        if not self.path.hasFocus():
            self.path.setText(settings["blender"])
        self.path_state.setText("\u2713 Blender was found." if Path(settings["blender"]).is_file() else "Blender is not there. Choose the program, version 5.3.1.")
        self.money.setText(f"Used: {spent['spent']:.2f} credits in {spent['requests']} requests.\n"
                           f"The app stops at {spent['limit']:g}. {spent['film_reserve']:.0f} of those are kept for the main film.")
