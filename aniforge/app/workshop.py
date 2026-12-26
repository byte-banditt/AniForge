"""Character construction dialogs. The project changes only after a version is accepted."""
from pathlib import Path
from uuid import uuid4
from tempfile import TemporaryDirectory

from PySide6.QtCore import QIODevice, QSaveFile, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit,
                               QPlainTextEdit, QVBoxLayout)

from .. import config
from ..shared import formats
from ..shared.design import check_design
from .build import Workshop, reference_png, render_source
from .ui import TextBox, button, choose, combo, label, row


def thumbnail(data, side):
    pixels = QPixmap()
    pixels.loadFromData(data)
    return pixels.scaled(side, side, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)


class Brief(QDialog):
    def __init__(self, parent, character):
        super().__init__(parent)
        self.setWindowTitle("Build a rigged character")
        self.setMinimumWidth(510)
        self.reference = None
        layout = QVBoxLayout(self)
        self.name = QLineEdit(character.get("name", ""))
        self.name.setPlaceholderText("Character name")
        self.name.setAccessibleName("Character name")
        self.prompt = TextBox(88, "A person, an animal, a dragon, a robot, a spirit. Describe body, colours and temperament, attach an image, or do both.")
        self.prompt.setAccessibleName("Design brief")
        self.inherited = character.get("description", "")
        self.prompt.setPlainText(self.inherited)
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.hide()
        self.problem = label("", "warning")
        self.remove = button("Remove", self.clear)
        self.remove.hide()
        self.rounds = combo([(0, "No second look"), (1, "Up to one correction"), (2, "Up to two corrections")])
        choose(self.rounds, 1)
        self.rounds.setAccessibleName("Automatic correction limit")
        self.builder = combo([(False, "Detailed body with fingers, fur, wings and expressions"), (True, "Free shapes, for things without a body, such as a walking teapot")])
        self.builder.setAccessibleName("How the character is built")
        layout.addWidget(label("Character workshop", "heading"))
        layout.addWidget(self.name)
        layout.addWidget(self.prompt)
        layout.addWidget(row(button("Choose reference…", self.choose), self.remove, self.rounds))
        layout.addWidget(self.builder)
        layout.addWidget(self.preview)
        layout.addWidget(label("Use an original design or a reference you may use. GLM receives this brief, the selected image "
                               "and rendered views for each review. With free shapes, DeepSeek also receives design text and geometry. "
                               "Each request uses Sarvam credits. You choose which version to keep.", "soft"))
        layout.addWidget(self.problem)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.buttons.addButton("Send and build", QDialogButtonBox.ButtonRole.AcceptRole)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)

    def clear(self):
        self.reference = None
        self.preview.hide()
        self.remove.hide()
        self.problem.clear()

    def choose(self):
        path, _ = QFileDialog.getOpenFileName(self, "Reference image", "", "Images (*.png *.jpg *.jpeg *.webp)")
        if path:
            self.clear()
            try:
                self.reference = reference_png(path)
            except (ValueError, OSError) as problem:
                self.problem.setText(str(problem))
                return
            if self.prompt.toPlainText() == self.inherited:
                self.prompt.clear()
            self.prompt.setPlaceholderText("Only intentional changes to the new reference. Leave blank to follow the picture.")
            self.preview.setPixmap(thumbnail(self.reference, 150))
            self.preview.show()
            self.remove.show()

    def accept(self):
        if not self.name.text().strip():
            self.problem.setText("Give the character a name.")
        elif not self.reference and not self.prompt.toPlainText().strip():
            self.problem.setText("Describe a character or choose a reference.")
        else:
            super().accept()


class Results(QDialog):
    def __init__(self, parent, versions, warning):
        super().__init__(parent)
        self.setWindowTitle("Choose a character")
        self.versions = versions
        layout = QVBoxLayout(self)
        self.choices = combo([(i, f"Version {i+1}") for i in range(len(versions))])
        self.choices.setAccessibleName("Character version")
        self.choices.setCurrentIndex(len(versions)-1)
        layout.addWidget(self.choices)
        self.picture = QLabel()
        self.info = label("", "strong")
        self.notes = QPlainTextEdit()
        self.notes.setReadOnly(True)
        self.notes.setAccessibleName("Visual review")
        self.notes.setMinimumWidth(238)
        if warning:
            layout.addWidget(label(warning[:240], "warning"))
        detail = QVBoxLayout()
        detail.addWidget(self.info)
        detail.addWidget(self.notes, 1)
        both = QHBoxLayout()
        both.addWidget(self.picture)
        both.addLayout(detail, 1)
        layout.addLayout(both)
        actions = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        actions.addButton("Use this version", QDialogButtonBox.ButtonRole.AcceptRole)
        actions.accepted.connect(self.accept)
        actions.rejected.connect(self.reject)
        layout.addWidget(actions)
        self.choices.currentIndexChanged.connect(self.update_view)
        self.update_view()

    def update_view(self):
        version = self.versions[self.choices.currentIndex()]
        self.picture.setPixmap(thumbnail(version.sheet, min(500, max(260, self.screen().availableGeometry().height()-230))))
        review = version.review
        verdict = "Review unavailable" if not review else "GLM approved" if review["approved"] else "GLM suggests changes"
        self.info.setText(f"{verdict}\n{in_short(version.source)}")
        notes = f"{review['observation']}\n\n{review['correction']}" if review else "Inspect the views before applying."
        if version.missing:
            notes += "\n\nNo part can show this, so it is left out: " + "; ".join(m["asked"] for m in version.missing)
        self.notes.setPlainText(notes)


def in_short(source):
    if source["type"] == "build":
        return f"{len(source['plan']['bones'])} bones · {len(source['plan']['forms'])} forms"
    chosen = source["design"]
    return " · ".join(word.replace("_", " ") for word in ((chosen["body"], chosen["hair"], chosen["outfit"], chosen["manner"]) if chosen["stance"] == "person" else (chosen["like"], chosen["stance"], chosen["covering"], chosen["manner"])))


def with_character(project, actor_id, name, description, source):
    errors = check_design(source.get("design")) if source["type"] == "design" else formats.check_build(source.get("plan"))
    if errors:
        raise ValueError(errors[0])
    return with_source(project, actor_id, name, description, source)


def with_source(project, actor_id, name, description, source):
    fields = dict(name=name, description=description, source=source)
    if actor_id:
        return {**project, "characters": [{**c, **fields} if c["id"] == actor_id else c for c in project["characters"]]}
    if project["characters"] or project["shots"] or project["lines"]:
        actor = dict(id="actor_" + uuid4().hex[:20], language="en-IN", **fields)
        shots = [dict(s, visible=formats.visible_ids(s, project["characters"])) for s in project["shots"]]
        return {**project, "characters": [*project["characters"], actor], "shots": shots}
    actor = dict(id="actor", language="en-IN", **fields)
    shot = {**formats.SHOT_DEFAULTS, "id": "shot_01", "camera": "wide_two", "seconds": 3,
            "actions": [{"who": "actor", "move": "wave", "start": .3, "target": None}]}
    return {**project, "title": name, "characters": [actor], "shots": [shot]}


def start(page, actor=None):
    app, store = page.app, page.app.store
    if not config.settings().get("studio_models", True):
        return app.fail("Enable Token Factory in Settings to use the workshop.")
    if not app.has_blender():
        return app.fail("Choose Blender in Settings first.")
    project = store.project
    dialog = Brief(page, actor or {})
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return
    name, text = dialog.name.text().strip(), dialog.prompt.toPlainText().strip()
    reference, corrections, free = dialog.reference, dialog.rounds.currentData(), dialog.builder.currentData()
    style = project.get("style", formats.DEFAULT_STYLE)
    workshop = Workshop(app.blender())

    def work(tell):
        return workshop.run(app.sarvam(), text, reference, style, corrections, lambda msg: tell(app.progress, msg), free)

    def done(answer):
        if app.store is not store or store.project is not project:
            return app.fail("The project changed. No character was replaced.")
        versions, warning = answer
        result = Results(page, versions, warning)
        if result.exec() != QDialog.DialogCode.Accepted:
            return
        version = versions[result.choices.currentIndex()]
        actor_id = actor["id"] if actor else None
        store.apply(with_character(project, actor_id, name, text or version.description, version.source))
        store.name_folder()
        key = actor_id or store.project["characters"][-1]["id"]
        page.missing[key] = version.missing
        page.refresh()
        path = page.cards[key].picture_path()
        try:
            path.parent.mkdir(exist_ok=True)
            if not path.resolve().is_relative_to(store.folder.resolve()):
                raise ValueError("The picture path leaves the project.")
            save_file(str(path), version.portrait)
        except (ValueError, OSError):
            app.refresh()
            return app.fail("The character was saved, but its portrait could not be stored.")
        app.refresh()
        app.say("Character applied. Use Save Blender rig to edit it in Blender, or Undo to restore the previous design.")

    app.run("Designing the character", work, done, stop=workshop.stop)


def save_file(target, data):
    out = QSaveFile(target)
    if not out.open(QIODevice.OpenModeFlag.WriteOnly) or out.write(data) != len(data) or not out.commit():
        raise OSError("Could not save the file. Check the destination.")


def export_rig(card):
    target, _ = QFileDialog.getSaveFileName(card, "Save Blender rig", f"{card.id}.blend", "Blender (*.blend)")
    if not target:
        return
    if Path(target).suffix.lower() != ".blend":
        return card.app.fail("Choose a file ending in .blend.")
    character = card.character
    style = card.app.store.project.get("style", formats.DEFAULT_STYLE)
    blender = card.app.blender()

    def save(tell):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            if character["source"]["type"] == "maker":
                order = folder / "order.json"
                config.write_json(order, {**character, "style": style})
                blender.run("--build", order, folder)
            else:
                render_source(blender, folder, character["source"], style)
            save_file(target, (folder / "character.blend").read_bytes())

    card.app.run("Building the Blender rig", save, lambda _: card.app.say("Blender rig saved."), stop=blender.stop)
