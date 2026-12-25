"""Screen 2: make a character from parts, or import one."""

import shutil

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import QCheckBox, QColorDialog, QFileDialog, QGridLayout, QHBoxLayout, QLineEdit, QMessageBox, QVBoxLayout, QWidget

from .. import config
from ..config import write_json
from ..sarvam import director
from ..shared.formats import CATALOGUE, DEFAULT_STYLE, LANGUAGES
from ..shared.job import digest
from ..voice.takes import voice_for
from . import vrm
from .scene import Poster, colour_of
from .steps import without_look
from .ui import Page, Panel, TextBox, button, choose, combo, form, label, offer, row, set_slider, slider

MENU = CATALOGUE["parts"]


# The catalogue only says "Outfit 1" and "Hair sample, male". Better names for it are proposed in aniforge/blender/README.md.
NAMES = {"outfit_1": "Short coat, high boots", "outfit_2": "Long wide coat", "outfit_3": "Sleeveless top, trousers", "outfit_4": "Loose jacket, low boots",
         "hair_female": "Long, with a fringe", "hair_male": "Short and spiky", "female": "Woman", "male": "Man"}


def default_parts():
    return {"body": "female", "hair": "hair_female", "outfit": "outfit_1", "pieces": [],
            **{n: s["default"] for n, s in MENU["sliders"].items()}, **{n: c["default"] for n, c in MENU["colours"].items()}}


class Card(Panel):
    def __init__(self, page, character_id):
        super().__init__()
        self.page, self.app, self.id = page, page.app, character_id
        self.box.setContentsMargins(0, 0, 0, 0)
        self.box.setSpacing(0)
        self.picture, below = Poster(), QWidget()
        below.setObjectName("clear")  # otherwise it covers the round corners
        self.box.addWidget(self.picture)
        self.box.addWidget(below, 1)
        self.box = QVBoxLayout(below)
        self.box.setContentsMargins(16, 14, 16, 16)
        self.box.setSpacing(10)
        self.name = QLineEdit()
        self.name.editingFinished.connect(lambda: self.name.text().strip() and self.change(name=self.name.text().strip()))
        self.language = combo([], lambda: self.change(language=self.language.currentData()))
        self.voice = combo([], self.pick_voice)
        self.redraw = button("Show the new look", self.draw)
        self.try_voice = button("Listen", self.listen, tip="Speaks the first line of this character")
        who, speech = form(), form()
        who.addRow("Name", self.name)
        speech.addRow("Language", self.language)
        speech.addRow("Voice", row(self.voice, self.try_voice, stretch=self.voice))
        self.description = TextBox(76, "A young guard with short silver hair, red scarf, serious eyes.")
        self.description.setAccessibleName("Description of the character")
        self.description.left.connect(lambda: self.change(description=self.description.toPlainText().strip()))
        self.choose = button("Make from this description", self.ask)
        self.load = button("Import...", self.import_file, tip="A character from a .vrm file whose licence allows your film")
        self.missing = label("", "soft")
        self.redraw_row = row(self.redraw)
        self.add(self.redraw_row)
        self.box.addLayout(who)
        self.add(label("Look", "heading"), self.description, row(self.choose, self.load), self.missing, label("Voice", "heading"))
        self.box.addLayout(speech)

        self.imported = label()
        self.add(self.imported)
        self.by_hand = label("Change the look by hand", "heading")
        self.add(self.by_hand)
        self.maker, parts = QWidget(), form()
        self.maker.setLayout(parts)
        parts.setContentsMargins(0, 0, 0, 0)
        self.slots = {slot: combo([(k, NAMES.get(k, v["label"])) for k, v in MENU[slot].items()], self.push) for slot in ("body", "hair", "outfit")}
        for slot, box in self.slots.items():
            parts.addRow(slot.capitalize(), box)
        self.pieces, grid_holder = {}, QWidget()
        grid = QGridLayout(grid_holder)
        grid.setContentsMargins(0, 0, 0, 0)
        for number, (piece, item) in enumerate(MENU["pieces"].items()):
            self.pieces[piece] = QCheckBox(item["label"])
            self.pieces[piece].clicked.connect(lambda _: self.push())
            grid.addWidget(self.pieces[piece], number // 2, number % 2)
        parts.addRow("Extra pieces", grid_holder)
        self.sliders = {name: slider(s["min"], s["max"], self.push) for name, s in MENU["sliders"].items()}
        for name, widget in self.sliders.items():
            parts.addRow(MENU["sliders"][name]["label"], widget)
        self.colours = {}
        for name, item in MENU["colours"].items():
            self.colours[name] = button("", lambda name=name: self.pick_colour(name))
            parts.addRow(item["label"], self.colours[name])
        self.add(self.maker)
        self.box.addStretch(1)

    @property
    def character(self):
        return next(c for c in self.app.store.project["characters"] if c["id"] == self.id)

    def change(self, **values):
        if self.app.store.change_character(self.id, **values):
            self.app.refresh()

    def set_parts(self, parts):
        self.change(source={"type": "maker", "parts": parts})

    def push(self):
        source = self.character.get("source") or {}
        parts = {**default_parts(), **source.get("parts", {}), **{slot: box.currentData() for slot, box in self.slots.items()},
                 "pieces": [p for p, box in self.pieces.items() if box.isChecked()], **{n: w.value() / 100 for n, w in self.sliders.items()}}
        self.set_parts(parts)

    def pick_colour(self, name):
        parts = {**default_parts(), **(self.character.get("source") or {}).get("parts", {})}
        colour = QColorDialog.getColor(QColor(parts[name]), self, MENU["colours"][name]["label"])
        if colour.isValid():
            self.set_parts({**parts, name: colour.name()})

    def pick_voice(self):
        self.change(voices={**self.character.get("voices", {}), self.app.voice_model().name: self.voice.currentData()})

    def ask(self):
        text = self.description.toPlainText().strip()
        if not text:
            return self.app.fail("Describe the character first.")
        self.change(description=text)

        def done(answer):
            self.page.missing[self.id] = answer["not_available"]
            self.set_parts(answer["parts"])
            self.app.refresh()
            self.page.draw([self.id])

        self.app.run("Sarvam 105B is choosing the look", lambda tell: director.choose_parts(self.app.sarvam(), text), done)

    def import_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import a character", "", "Anime characters (*.vrm)")
        if path:
            self.import_path(path)

    def import_path(self, path):
        try:
            seen = vrm.inspect(path)
        except (vrm.VrmError, OSError) as error:
            return self.app.fail(error)
        if seen["missing_bones"]:
            return self.app.fail(f"This character cannot be animated. Missing bones: {', '.join(seen['missing_bones'])}.")
        about = "\n".join(f"{k}: {v}" for k, v in seen["licence"]) or "The file has no licence information. Ask the author before you use it."
        faces = f"\n\nMissing faces, these will not show: {', '.join(seen['missing_faces'])}." if seen["missing_faces"] else ""
        question = QMessageBox(QMessageBox.Icon.Question, "May you use this character?", "", QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, self)
        question.setTextFormat(Qt.TextFormat.PlainText)
        question.setText(f"{seen['name'] or 'This character'}\n\n{about}{faces}")
        question.setInformativeText("Do you confirm that this licence allows your film?")
        if question.exec() != QMessageBox.StandardButton.Yes:
            return
        with open(path, "rb") as file:
            name = f"characters/{self.id}-{digest(file.read())[:10]}.vrm"
        target = self.app.store.place() / name
        target.parent.mkdir(exist_ok=True)
        shutil.copyfile(path, target)
        self.change(source={"type": "vrm", "file": name, "name": seen["name"], "missing_faces": seen["missing_faces"],
                            "licence": [list(item) for item in seen["licence"]], "licence_confirmed": True})

    def picture_path(self):
        source, style = self.character.get("source"), self.app.store.project.get("style", DEFAULT_STYLE)
        look = source if style == DEFAULT_STYLE else [source, style]
        return self.app.store.place() / "characters" / f"{self.id}-{digest(look)[:10]}.png" if source else None

    def draw(self):
        self.page.draw([self.id])

    def listen(self):
        """A sample is made once and kept, so listening again costs nothing."""
        text = next((l["text"] for l in self.app.store.project["lines"] if l["who"] == self.id), None)
        speaker, language, model = self.voice.currentData(), self.character["language"], self.app.voice_model()
        if not text or not speaker:
            return self.app.fail("There is no line for this character to speak yet." if speaker else "There is no voice for this language yet.")
        sample = config.LOCAL / "voice_samples" / f"{digest([model.name, speaker, text])[:16]}.wav"
        if sample.is_file():
            return self.page.play(sample)
        sample.parent.mkdir(parents=True, exist_ok=True)
        self.app.run("Making a sample of the voice", lambda tell: self.app.sarvam().speak(text, language, speaker, "neutral", None, 0.6, sample, "app"),
                     lambda _: self.page.play(sample))

    def fill(self):
        character = self.character
        source = character.get("source") or {}
        if not self.name.hasFocus():
            self.name.setText(character["name"])
        languages, spoken = self.app.languages(), character["language"]
        if spoken not in dict(languages):
            languages.append((spoken, f"{LANGUAGES[spoken]} (no voice yet)"))
        offer(self.language, languages)
        choose(self.language, spoken)
        model = self.app.voice_model()
        offer(self.voice, [(voice, model.label(voice)) for voice in model.voices.get(spoken, [])])
        try:
            choose(self.voice, voice_for(self.app, character))
        except ValueError:
            self.voice.setPlaceholderText("No voice for this language yet")
        if not self.description.hasFocus():
            self.description.show_text(character.get("description", ""))
        lost = self.page.missing.get(self.id, [])
        self.missing.setText("You can go on. The app has no parts for this, so it is left out: " + "; ".join(m["asked"] + (f" (nearest: {m['nearest']})" if m["nearest"].lower() not in ("", "nothing", "none") else "") for m in lost) if lost else "")
        self.missing.setVisible(bool(lost))
        self.imported.setVisible(source.get("type") == "vrm")
        for part in (self.by_hand, self.maker):
            part.setVisible(source.get("type") == "maker")
        if source.get("type") == "vrm":
            self.imported.setText(f"Imported: {source.get('name') or source['file']}. Making the look from the description replaces it.\n" + "\n".join(f"{k}: {v}" for k, v in source.get("licence", [])))
        parts = {**default_parts(), **source.get("parts", {})}
        for slot, box in self.slots.items():
            choose(box, parts[slot])
        for piece, box in self.pieces.items():
            box.setChecked(piece in parts["pieces"])
        for name, widget in self.sliders.items():
            set_slider(widget, parts[name])
        for name, widget in self.colours.items():
            widget.setText(parts[name])
            dark = QColor(parts[name]).lightnessF() < 0.55
            widget.setStyleSheet(f"background: {parts[name]}; color: {'white' if dark else 'black'};")
        path, busy = self.picture_path(), self.app.worker.busy
        shown = path if path and path.exists() else self.older_picture()
        voice = self.voice.currentText().split(" (")[0]
        self.picture.put(shown, character["name"], ", ".join(filter(None, (LANGUAGES[spoken], voice))), colour_of(self.app.store.project, self.id),
                         "No picture yet" if path else "No look yet" if character.get("description") else "Describe the character below")
        self.redraw.setText("Show the new look" if shown else "Draw a picture")
        self.redraw_row.setVisible(path is not None and shown != path)
        for one in (self.choose, self.redraw, self.try_voice):
            one.setEnabled(not busy)

    def older_picture(self):
        """The last picture stays until the new one is drawn."""
        folder = self.app.store.folder
        found = list((folder / "characters").glob(f"{self.id}-*.png")) if folder and self.character.get("source") else []
        return max(found, key=lambda p: p.stat().st_mtime, default=None)


class CharactersPage(Page):
    def __init__(self, app):
        super().__init__(app, "Characters")
        self.missing, self.cards = {}, {}
        self.empty = label("The characters come from the script. Write one on the Idea screen first, or open a sample from the File menu.", "soft")
        self.outer.addWidget(self.empty)
        area, column = self.scrolling()
        self.outer.addWidget(area)
        self.holder = QHBoxLayout()
        self.holder.setSpacing(14)
        column.addLayout(self.holder)
        column.addStretch(1)
        self.player, self.output = QMediaPlayer(self), QAudioOutput(self)
        self.player.setAudioOutput(self.output)

    def play(self, sample):
        self.player.setSource(QUrl())
        self.player.setSource(QUrl.fromLocalFile(str(sample)))
        self.player.play()

    def make_all(self):
        """Every character without a look gets one from its description, and then a picture."""
        store = self.app.store
        todo = without_look(store.project)
        empty = next((c for c in todo if not c.get("description", "").strip()), None)
        if empty:
            return self.app.fail(f"Describe {empty['name']} first.")

        def made(character_id, answer):
            self.missing[character_id] = answer["not_available"]
            store.change_character(character_id, source={"type": "maker", "parts": answer["parts"]})
            self.app.refresh()

        def work(tell):
            sarvam = self.app.sarvam()
            for character in todo:
                tell(self.app.progress, f"Sarvam 105B is choosing the look of {character['name']}")
                tell(lambda pair: made(*pair), (character["id"], director.choose_parts(sarvam, character["description"])))

        self.app.run("Sarvam 105B is choosing the look", work, lambda _: (self.app.refresh(), self.draw([c["id"] for c in todo])))

    def draw(self, ids):
        """One picture for each of these characters. Without Blender the bar at the bottom says so."""
        if not self.app.has_blender():
            return
        blender, folder, project = self.app.blender(), self.app.store.place(), self.app.store.project
        style = project.get("style", DEFAULT_STYLE)
        todo = [(c, self.cards[c["id"]].picture_path()) for c in project["characters"] if c["id"] in ids and c.get("source")]

        def task(tell):
            for character, target in todo:
                tell(self.app.progress, f"Blender is drawing {character['name']}")
                target.parent.mkdir(exist_ok=True)
                # Next to project.json, because an imported file is named relative to this folder.
                order = folder / f"{character['id']}.character.json"
                write_json(order, {**{k: character[k] for k in ("id", "name", "source")}, "style": style})
                try:
                    blender.run("--character", order, target)
                finally:
                    order.unlink(missing_ok=True)

        self.app.run("Blender is drawing the characters", task, lambda _: self.app.refresh(), stop=blender.stop)

    def refresh(self):
        ids = [c["id"] for c in self.app.store.project["characters"]]
        self.empty.setVisible(not ids)
        if list(self.cards) != ids:
            for card in self.cards.values():
                card.hide()
                card.deleteLater()
            self.cards = {i: Card(self, i) for i in ids}
            for card in self.cards.values():
                self.holder.addWidget(card)
        for card in self.cards.values():
            card.fill()
