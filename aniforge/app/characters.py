"""Screen 2: make a character of any kind from words, change it by hand, or import one."""

import shutil

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import QCheckBox, QColorDialog, QFileDialog, QGridLayout, QHBoxLayout, QInputDialog, QLineEdit, QMessageBox, QVBoxLayout, QWidget

from ..config import write_json
from ..sarvam import designer, director
from ..shared.formats import CATALOGUE, DEFAULT_STYLE, LANGUAGES, chosen_take
from ..shared.job import design_inputs, digest
from ..voice.takes import audition, saved_voice, resolve_sample, make_take
from . import vrm, workshop, portrait
from .design_form import DesignForm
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
        self.voice = QLineEdit()
        self.voice.setAccessibleName("Voice direction")
        self.voice.setPlaceholderText("Auto cast, or describe the voice and delivery")
        self.voice.editingFinished.connect(self.direct_voice)
        self.casting = label("", "soft")
        self.redraw = button("Show the new look", self.draw)
        self.try_voice = button("Listen", self.listen, tip="Speaks the first line of this character")
        who, speech = form(), form()
        who.addRow("Name", self.name)
        self.dub = button("Translate lines · uses credits", self.translate)
        speech.addRow("Language", self.language)
        speech.addRow("", self.dub)  # beside the language it is too wide for the smallest window
        speech.addRow("Voice direction", row(self.voice, self.try_voice, stretch=self.voice))
        speech.addRow("", self.casting)
        self.audition = button("Suggest replacement · uses credits", self.sample)
        self.review_voice = row(button("Play", self.play_sample), button("Approve", lambda: self.decide(True)),
                                button("Reject", lambda: self.decide(False)))
        speech.addRow("", self.audition)
        speech.addRow("", self.review_voice)
        self.description = TextBox(76, "A young guard with short silver hair, red scarf, serious eyes.")
        self.description.setAccessibleName("Description of the character")
        self.description.left.connect(lambda: self.change(description=self.description.toPlainText().strip()))
        self.make = button("Make from the description", self.create, main=True, tip="Any person, animal, dragon, robot or spirit. One request to Sarvam")
        self.choose = button("Use humanoid maker", self.ask, tip="The simpler parts of the first version")
        self.load = button("Import...", self.import_file, tip="A character from a .vrm file whose licence allows your film")
        self.missing = label("", "soft")
        self.build = button("Build with review…", lambda: workshop.start(page, self.character), tip="From text or an image. Sarvam looks at the result and corrects it")
        self.export = button("Save Blender rig…", lambda: workshop.export_rig(self))
        self.redraw_row = row(self.redraw)
        self.add(self.redraw_row)
        self.box.addLayout(who)
        self.add(label("Look", "heading"), self.description, row(self.make, self.build), row(self.load, self.export), row(self.choose, button("Fit portrait locally…", lambda: portrait.choose_portrait(self))), self.missing, label("Voice", "heading"))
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
        self.form = DesignForm(lambda design: self.change(source={"type": "design", "design": design}))
        self.add(self.form)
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

    def translate(self):
        store = self.app.store
        project, key = store.project, self.id
        if QMessageBox.question(self, "Translate this actor’s lines?",
                "Use the saved English meanings and this speaker’s story context? "
                "This replaces their dialogue text. Earlier recordings remain playable.") != QMessageBox.StandardButton.Yes:
            return

        def done(updated):
            if self.app.store is not store or store.project is not project:
                return self.app.say("Project changed. Translation discarded.")
            store.apply(updated)
            self.app.refresh()
            self.app.say("Review the translation on Shots before making new recordings.")

        self.app.run("Translating dialogue", lambda tell: director.dub_actor(self.app.sarvam(), project, key), done)

    def direct_voice(self):
        brief = self.voice.text().strip()
        if brief != self.character.get("voice_brief", ""):
            self.change(voice_brief=brief, voices={})

    def sample(self):
        self.direct_voice()
        actor, store = self.character, self.app.store
        folder = store.place()

        def done(sample):
            if self.app.store is not store or self.character != actor:
                return self.app.say("Casting changed. Sample discarded.")
            self.change(audition=sample)
            self.play_sample()

        self.app.run("Making a replacement sample", lambda tell: audition(self.app.sarvam(), folder, actor), done)

    def play_sample(self):
        from ..shared.job import _inside
        try:
            self.page.play(_inside(self.app.store.place(), self.character["audition"]["file"]))
        except ValueError as error:
            self.app.fail(error)

    def decide(self, accept):
        actor, project = self.character, self.app.store.project
        try:
            updated = resolve_sample(actor, actor["audition"], accept, self.app.voice_model())
        except ValueError as error:
            return self.app.fail(error)
        self.app.store.apply(dict(project, characters=[updated if c["id"] == self.id else c for c in project["characters"]]))
        self.app.refresh()

    def create(self):
        """Words become a design, the design becomes a picture."""
        text = self.description.toPlainText().strip()
        if not text:
            return self.app.fail("Describe the character first.")
        self.change(description=text)

        def done(answer):
            self.page.missing[self.id] = answer["not_available"]
            self.change(source={"type": "design", "design": answer["design"]})
            self.app.refresh()
            self.page.draw([self.id])

        self.app.run("Designing the character", lambda tell: designer.design_character(self.app.sarvam(), text), done)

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

        self.app.run("Designing the character", lambda tell: director.choose_parts(self.app.sarvam(), text), done)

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
            look = [look, *design_inputs(self.app.store.project)]
        return self.app.store.place() / "characters" / f"{self.id}-{digest(look)[:10]}.png" if source else None

    def draw(self):
        self.page.draw([self.id])

    def listen(self):
        """A sample is made once and kept, so listening again costs nothing."""
        self.direct_voice()
        store = self.app.store
        project, folder = store.project, store.place()
        line = next((l for l in project["lines"] if l["who"] == self.id), None)
        if not line:
            return self.app.fail("There is no line for this character to speak yet.")
        take = chosen_take(line)
        if take and take.get("model") == self.app.voice.name and (folder / take["file"]).is_file():
            return self.page.play(folder / take["file"])

        def done(take):
            if store.add_take(line["id"], take):
                self.page.play(folder / take["file"])
                self.app.refresh()

        self.app.run("Casting and recording the first line", lambda tell: make_take(self.app.sarvam(), folder, project, line["id"]), done)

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
        cast = saved_voice(character, model.name)
        cast_now = bool(cast and cast["speaker"] in model.voices.get(spoken, []))
        pending = character.get("audition")
        self.review_voice.setVisible(bool(pending))
        self.audition.setVisible(bool(character.get("cast") or cast) and not pending)
        self.dub.setEnabled(not self.app.worker.busy and any(l["who"] == self.id for l in self.app.store.project["lines"]))
        self.audition.setEnabled(not self.app.worker.busy)
        self.casting.setText(f"Review sample · {pending['cast']['speaker']}" if pending else
                             f"Cast · {cast['speaker']}" if cast_now else
                             "Approve a replacement sample for this language." if cast or character.get("cast") else
                             "The director casts this role when you make the first line." if model.voices.get(spoken) else
                             "No voice for this language yet")
        if not self.description.hasFocus():
            self.description.show_text(character.get("description", ""))
        lost = self.page.missing.get(self.id, [])
        self.missing.setText("You can go on. The app has no parts for this, so it is left out: " + "; ".join(m["asked"] + (f" (nearest: {m['nearest']})" if m["nearest"].lower() not in ("", "nothing", "none") else "") for m in lost) if lost else "")
        self.missing.setVisible(bool(lost))
        self.export.setVisible(source.get("type") in ("build", "maker", "design"))
        self.imported.setVisible(source.get("type") == "vrm")
        self.by_hand.setVisible(source.get("type") in ("maker", "design"))
        self.maker.setVisible(source.get("type") == "maker")
        self.form.setVisible(source.get("type") == "design")
        if source.get("type") == "design":
            self.form.show_design(source["design"])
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
        path, busy = self.picture_path(), self.app.worker.busy
        shown = path if path and path.exists() else self.older_picture()
        voice = "Cast" if cast_now else "Auto cast"
        self.picture.put(shown, character["name"], ", ".join(filter(None, (LANGUAGES[spoken], voice))), colour_of(self.app.store.project, self.id),
                         "No picture yet" if path else "No look yet" if character.get("description") else "Describe the character below")
        self.redraw.setText("Show the new look" if shown else "Draw a picture")
        self.redraw_row.setVisible(path is not None and shown != path)
        self.try_voice.setEnabled(not busy and any(line["who"] == self.id for line in self.app.store.project["lines"]))
        for one in (self.make, self.choose, self.redraw, self.build, self.export):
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
        self.empty = label("Build a character of any kind from a description or an image: a person, a tiger, a dragon, a robot, a spirit. Start with a three-second motion test, or write a script on Idea first.", "soft")
        self.build = button("Build from text or image…", lambda: workshop.start(self), main=True)
        self.local = button("Add editable actor locally", self.add_local)
        self.outer.addWidget(row(self.build, self.local))
        self.outer.addWidget(self.empty)
        area, column = self.scrolling()
        self.outer.addWidget(area)
        self.holder = QGridLayout()
        self.holder.setSpacing(14)
        column.addLayout(self.holder)
        column.addStretch(1)
        self.player, self.output = QMediaPlayer(self), QAudioOutput(self)
        self.player.setAudioOutput(self.output)

    def add_local(self):
        name, ok = QInputDialog.getText(self, "Add an actor", "Name for the new editable character")
        if not ok or not name.strip():
            return
        store = self.app.store
        source = {"type": "maker", "parts": default_parts()}
        store.apply(workshop.with_source(store.project, None, name.strip(), "", source))
        store.name_folder()
        self.app.refresh()
        self.app.say("Use Fit portrait locally or edit the maker controls. Choose visibility on Shots.")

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
            store.change_character(character_id, source={"type": "design", "design": answer["design"]})
            self.app.refresh()

        def work(tell):
            sarvam = self.app.sarvam()
            for character in todo:
                tell(self.app.progress, f"Designing the look of {character['name']}")
                tell(lambda pair: made(*pair), (character["id"], designer.design_character(sarvam, character["description"])))

        self.app.run("Designing the look", work, lambda _: (self.app.refresh(), self.draw([c["id"] for c in todo])))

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
                write_json(order, {**{k: character[k] for k in ("id", "name", "source")}, "style": style, "setting": project.get("setting")})
                try:
                    blender.run("--character", order, target)
                finally:
                    order.unlink(missing_ok=True)

        self.app.run("Blender is drawing the characters", task, lambda _: self.app.refresh(), stop=blender.stop)

    def refresh(self):
        ids = [c["id"] for c in self.app.store.project["characters"]]
        self.empty.setVisible(not ids)
        self.build.setText("Add from text or image…" if ids else "Build from text or image…")
        self.build.setEnabled(not self.app.worker.busy)
        self.local.setEnabled(not self.app.worker.busy)
        if list(self.cards) != ids:
            for card in self.cards.values():
                card.hide()
                card.deleteLater()
            self.cards = {i: Card(self, i) for i in ids}
            for index, card in enumerate(self.cards.values()):
                self.holder.addWidget(card, index // 2, index % 2)
        for card in self.cards.values():
            card.fill()
