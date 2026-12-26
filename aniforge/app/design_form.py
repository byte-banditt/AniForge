"""Every choice of a character design as a field, so a user can change what Sarvam chose. Only the fields that matter for this kind of body are shown."""

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QCheckBox, QColorDialog, QVBoxLayout, QWidget

from ..shared import design as menu
from .ui import button, choose, combo, form, label, offer, row, set_slider, slider

TITLES = {"stance": "Kind of body", "like": "Bones and head like", "covering": "Covering", "markings": "Pattern", "belly": "Belly", "eyes": "Eyes", "ears": "Ears", "horns": "Horns", "teeth": "Teeth", "mane": "Mane or beard", "back": "Back",
          "wings": "Wings", "tail": "Tail", "feet": "Feet", "manner": "Temperament", "body": "Body", "hair": "Hair", "outfit": "Outfit", "size": "Size in metres", "bulk": "Thin to massive", "legs": "Legs", "length": "Length of the body", "neck": "Neck",
          "head": "Head", "muzzle": "Muzzle", "eye_size": "Eye size", "ear_size": "Ear size", "horn_size": "Horn size", "tail_length": "Tail length", "wing_span": "Wing span"}
NAMES = {"person": "Person", "upright": "Upright creature or robot", "four_legs": "On four legs", "bird": "Bird", "serpent": "Serpent", "swimmer": "Swimmer", "floating": "Floating", "same": "Same colour", "light": "Lighter colour",
         "human": "Human or none", "hen": "Hen", "songbird": "Songbird", "twin_tails": "Two tails", "long_coat": "Long coat", "elf": "Elf"}
TONES = {"main": "Skin or coat", "second": "Belly, inner wing", "mark": "Pattern", "accent": "Horns, trims", "hair": "Hair, mane", "eyes": "Eyes", "outfit": "Clothes, armour", "trousers": "Trousers"}
PEOPLE = {"stance", "body", "hair", "outfit", "manner", "eyes", "ears", "horns", "wings", "tail", "mane", "markings", "size", "bulk", "head", "eye_size", "length", "ear_size", "horn_size", "tail_length", "wing_span"}
ONLY_PEOPLE = {"body", "hair", "outfit"}


def name_of(value):
    return NAMES.get(value, value.replace("_", " ").capitalize())


class DesignForm(QWidget):
    def __init__(self, changed):
        super().__init__()
        self.changed, self.design = changed, None
        box, rows = QVBoxLayout(self), form()
        box.setContentsMargins(0, 0, 0, 0)
        self.rows, self.fields = rows, {}
        for name, options in menu.CHOICES.items():
            self.fields[name] = combo([(o, name_of(o)) for o in options], self.push)
            rows.addRow(TITLES[name], self.fields[name])
        self.wear = {one: QCheckBox(name_of(one)) for one in menu.WEAR}
        for check in (*self.wear.values(),):
            check.clicked.connect(lambda _: self.push())
        self.fields["wear"] = row(*self.wear.values())
        rows.addRow("Wears", self.fields["wear"])
        self.fields["whiskers"] = QCheckBox("Long whiskers, as an eastern dragon")
        self.fields["whiskers"].clicked.connect(lambda _: self.push())
        rows.addRow("Face", self.fields["whiskers"])
        self.sliders = {name: slider(low, high, self.push) for name, (low, high, _) in menu.SLIDERS.items()}
        for name, widget in self.sliders.items():
            rows.addRow(TITLES[name], widget)
            self.fields[name] = widget
        self.colours = {name: button("", lambda name=name: self.pick(name)) for name in menu.COLOURS}
        for name, widget in self.colours.items():
            rows.addRow(TONES[name], widget)
        self.note = label("", "warning")
        box.addLayout(rows)
        box.addWidget(self.note)

    def push(self):
        """Reads all fields. A head that does not go with a new kind of body is replaced by the first one that does."""
        new = {**self.design, **{name: self.fields[name].currentData() for name in menu.CHOICES}, "wear": [one for one, check in self.wear.items() if check.isChecked()],
               "whiskers": self.fields["whiskers"].isChecked(), **{name: widget.value() / 100 for name, widget in self.sliders.items()}}
        new = menu.settle(new)
        problems = menu.check_design(new)
        self.note.setText(problems[0] if problems else "")
        if not problems and new != self.design:
            self.changed(new)

    def pick(self, name):
        colour = QColorDialog.getColor(QColor(self.design["colours"][name]), self, TONES[name])
        if colour.isValid():
            self.changed({**self.design, "colours": {**self.design["colours"], name: colour.name()}})

    def show_design(self, design):
        self.design = design
        person = design["stance"] == "person"
        likes = menu.LIKES[design["stance"]]
        offer(self.fields["like"], [(o, name_of(o)) for o in likes])
        for name in menu.CHOICES:
            choose(self.fields[name], design[name])
        for one, check in self.wear.items():
            check.setChecked(one in design["wear"])
        self.fields["whiskers"].setChecked(design["whiskers"])
        for name, widget in self.sliders.items():
            set_slider(widget, design[name])
        for name, widget in self.fields.items():
            shown = name in PEOPLE if person else name not in ONLY_PEOPLE and (name != "like" or len(likes) > 1)
            self.rows.setRowVisible(widget, shown)
        for name, widget in self.colours.items():
            colour = design["colours"][name]
            widget.setText(colour)
            widget.setStyleSheet(f"background: {colour}; color: {'white' if QColor(colour).lightnessF() < 0.55 else 'black'};")
