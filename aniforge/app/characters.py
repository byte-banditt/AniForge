"""Screen 2: make a character from parts, or import one."""

import shutil

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import QCheckBox, QColorDialog, QFileDialog, QGridLayout, QHBoxLayout, QLineEdit, QMessageBox, QWidget

from ..config import write_json
from ..sarvam import director
from ..shared.formats import CATALOGUE, DEFAULT_STYLE, LANGUAGES
from ..shared.job import digest
from ..voice.takes import casting_key
from . import vrm
from .blender import RENDER_SCRIPT
from .ui import Page, Panel, TextBox, button, choose, combo, form, label, offer, row, set_slider, slider

MENU = CATALOGUE["parts"]


def default_parts():
    return {"body": "female", "hair": "hair_female", "outfit": "outfit_1", "pieces": [],
            **{n: s["default"] for n, s in MENU["sliders"].items()}, **{n: c["default"] for n, c in MENU["colours"].items()}}


class Card(Panel):
    def __init__(self, page, character_id):
        super().__init__()
        self.page, self.app, self.id = page, page.app, character_id
        self.picture = label("", "soft")
        self.picture.setFixedHeight(220)
        self.picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.name = QLineEdit()
        self.name.editingFinished.connect(lambda: self.name.text().strip() and self.change(name=self.name.text().strip()))
        self.language = combo([], lambda: self.change(language=self.language.currentData()))
        self.voice = QLineEdit()
        self.voice.setAccessibleName("Voice direction")
        self.voice.setPlaceholderText("Auto cast, or describe the voice and delivery")
        self.voice.editingFinished.connect(self.direct_voice)
        self.casting = label("", "soft")
        fields = form()
        fields.addRow("Name", self.name)
        fields.addRow("Language", self.language)
        fields.addRow("Voice direction", self.voice)
        fields.addRow("", self.casting)
        self.description = TextBox(76, "A young guard with short silver hair, red scarf, serious eyes.")
        self.description.setAccessibleName("Description of the character")
        self.description.left.connect(lambda: self.change(description=self.description.toPlainText().strip()))
        self.choose = button("Generate a new design", self.ask, main=True)
        self.load = button("Import .vrm", self.import_file)
        self.missing = label("", "soft")
        self.add(self.picture)
        self.box.addLayout(fields)
        self.add(self.description, row(self.choose, self.load), self.missing)

        self.imported = label()
        self.add(self.imported)
        self.maker, parts = QWidget(), form()
        self.maker.setLayout(parts)
        parts.setContentsMargins(0, 0, 0, 0)
        self.slots = {slot: combo([(k, v["label"]) for k, v in MENU[slot].items()], self.push) for slot in ("body", "hair", "outfit")}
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
        self.add(row(button("Show a picture", self.draw)), self.maker)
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

    def direct_voice(self):
        brief = self.voice.text().strip()
        if brief != self.character.get("voice_brief", ""):
            self.change(voice_brief=brief, voices={})

    def ask(self):
        text = self.description.toPlainText().strip()
        if not text:
            return self.app.fail("Describe the character first.")
        self.change(description=text)

        def done(answer):
            self.page.missing[self.id] = answer["not_available"]
            self.set_parts(answer["parts"])
            self.app.refresh()

        self.app.run("Sarvam 105B is designing the character", lambda tell: director.choose_parts(self.app.sarvam(), text), done)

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
        if "setting" in self.app.store.project:
            look = [look, self.app.store.project["setting"]]
        return self.app.store.place() / "characters" / f"{self.id}-{digest(look)[:10]}.png" if source else None

    def draw(self):
        character, target = self.character, self.picture_path()
        if not target:
            return self.app.fail("Choose parts or import a character first.")
        blender, folder, style = self.app.blender(), self.app.store.place(), self.app.store.project.get("style", DEFAULT_STYLE)

        setting = self.app.store.project.get("setting")

        def task(tell):
            target.parent.mkdir(exist_ok=True)
            # Next to project.json, because an imported file is named relative to this folder.
            order = folder / f"{self.id}.character.json"
            write_json(order, {**{k: character[k] for k in ("id", "name", "source")}, "style": style, "setting": setting})
            try:
                blender.run("--character", order, target)
            finally:
                order.unlink(missing_ok=True)

        self.app.run("Blender is drawing the character", task, lambda _: self.app.refresh(), stop=blender.stop)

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
        if not self.voice.hasFocus():
            self.voice.setText(character.get("voice_brief", ""))
        cast = character.get("cast", {})
        cast_now = cast.get("key") == casting_key(character, model.name)
        self.casting.setText("Voice cast for this character" if cast_now else
                             "The director casts this role when you make the first line." if model.voices.get(spoken) else
                             "No voice for this language yet")
        if not self.description.hasFocus():
            self.description.show_text(character.get("description", ""))
        lost = self.page.missing.get(self.id, [])
        self.missing.setText("You can go on. The app has no parts for this, so it is left out: " + "; ".join(m["asked"] + (f" (nearest: {m['nearest']})" if m["nearest"].lower() not in ("", "nothing", "none") else "") for m in lost) if lost else "")
        self.missing.setVisible(bool(lost))
        self.imported.setVisible(source.get("type") == "vrm")
        self.maker.setVisible(source.get("type") != "vrm")
        if source.get("type") == "vrm":
            self.imported.setText(f"Imported: {source.get('name') or source['file']}. Generating a new design replaces it.\n" + "\n".join(f"{k}: {v}" for k, v in source.get("licence", [])))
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
        path = self.picture_path()
        if path and path.exists():
            self.picture.setPixmap(QPixmap(str(path)).scaledToHeight(220, Qt.TransformationMode.SmoothTransformation))
        else:
            self.picture.setPixmap(QPixmap())
            self.picture.setText("No picture of this version yet" if RENDER_SCRIPT.is_file() else "Pictures come from the renderer, which is not in this copy yet")
        self.choose.setEnabled(not self.app.worker.busy)


class CharactersPage(Page):
    def __init__(self, app):
        super().__init__(app, "Characters")
        self.missing, self.cards = {}, {}
        self.empty = label("Write a script first, or open a sample from the File menu.", "soft")
        self.outer.addWidget(self.empty)
        area, column = self.scrolling()
        self.outer.addWidget(area)
        self.holder = QHBoxLayout()
        self.holder.setSpacing(14)
        column.addLayout(self.holder)
        column.addStretch(1)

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
