"""Fit a near-frontal portrait locally from director-placed landmarks and swatches."""
import math
from statistics import median

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter, QPixmap
from PySide6.QtWidgets import QCheckBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QVBoxLayout

from ..shared import formats
from .build import reference_png
from .ui import button, combo, label, row

LANDMARKS = ("Crown", "Chin", "Left temple", "Right temple", "Left pupil", "Right pupil",
             "Left jaw corner", "Right jaw corner", "Left smile corner", "Right smile corner",
             "Cheek colour", "Hair colour", "Jacket colour", "Shirt colour", "Tie or accent colour")


def fit(image, points, body, options):
    from .characters import default_parts

    def swatch(index):
        x, y = points[index]
        colours = [image.pixelColor(i, j).getRgb() for i in range(x - 2, x + 3) for j in range(y - 2, y + 3)
                   if image.valid(i, j)]
        return "#" + "".join(f"{int(median(channel)):02x}" for channel in list(zip(*colours))[:3])

    def span(index):
        return math.dist(points[index], points[index + 1])

    def clamp(value, low, high):
        return round(max(low, min(high, value)), 4)

    height, width = span(0), span(2)
    if min(width, height, span(4), span(6), span(8)) < 4 or points[0][1] >= points[1][1]:
        raise ValueError("Mark the face from crown to chin, with distinct left and right points.")
    axis = [(b - a) / height for a, b in zip(points[0], points[1])]

    def level(index):
        centre = [(a + b) / 2 for a, b in zip(points[index], points[index + 1])]
        down = sum((x - origin) * unit for x, origin, unit in zip(centre, points[0], axis))
        return .133 - .251 * down / height

    profile = {**options, "width": clamp(width / height / .67, .86, 1.16),
               "mouth": clamp(span(8) / height * .115, .012, .034), "shirt": swatch(13),
               "eyes_y": clamp(level(4), -.021, .003), "level": clamp(level(8), -.077, -.052)}
    parts = dict(default_parts(), body=body, hair="hair_male" if body == "male" else "hair_female",
                 outfit="outfit_4", skin_colour=swatch(10), hair_colour=swatch(11),
                 eye_colour=swatch(4), outfit_colour=swatch(12), piece_colour=swatch(14),
                 trouser_colour=swatch(12), jaw=clamp(span(6) / width * 1.48, .68, 1.34),
                 spacing=clamp(span(4) / height * 3.42, .86, 1.12), opening=.82, eyes=.92,
                 brow=1.15, cuffs=.52, sleeves=1.4, portrait=profile)
    errors = formats.check_parts(parts)
    if errors:
        raise ValueError(errors[0])
    return parts


class Portrait(QDialog):
    def __init__(self, parent, image):
        super().__init__(parent)
        self.setWindowTitle("Fit a portrait locally")
        self.image, self.points = image, []
        self.canvas = QLabel()
        self.canvas.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.canvas.mousePressEvent = self.mark
        layout = QHBoxLayout(self)
        layout.addWidget(self.canvas)
        tools = QVBoxLayout()
        layout.addLayout(tools)
        self.hint = label("", "heading")
        tools.addWidget(self.hint)
        tools.addWidget(label("Use the viewer’s left and right. Click each landmark in order. The back, depth and unseen outfit are inferred.", "soft"))
        self.body = combo([("male", "Masculine base"), ("female", "Feminine base")])
        tools.addWidget(self.body)
        names = ("Rectangular glasses", "Short beard", "Moustache", "Jacket, shirt and tie", "Swept hair")
        self.options = {key: QCheckBox(name) for key, name in zip(formats.PORTRAIT_OPTIONS, names)}
        for button_box in self.options.values():
            tools.addWidget(button_box)
        tools.addStretch(1)
        self.apply_fit = button("Use fitted design", self.accept, main=True)
        tools.addWidget(row(button("Undo point", self.undo), self.apply_fit))
        self.redraw()

    def mark(self, event):
        point = event.position().toPoint()
        if self.image.valid(point) and len(self.points) < len(LANDMARKS):
            self.points.append((point.x(), point.y()))
            self.redraw()

    def undo(self):
        if self.points:
            self.points.pop()
            self.redraw()

    def redraw(self):
        picture = QPixmap.fromImage(self.image)
        painter = QPainter(picture)
        painter.setPen(Qt.GlobalColor.white)
        painter.setBrush(Qt.GlobalColor.darkCyan)
        for x, y in self.points:
            painter.drawEllipse(x - 3, y - 3, 6, 6)
        painter.end()
        self.canvas.setPixmap(picture)
        n = len(self.points)
        self.hint.setText(f"{n + 1}. {LANDMARKS[n]}" if n < len(LANDMARKS) else "Check the features")
        self.apply_fit.setEnabled(n == len(LANDMARKS))

    def accept(self):
        try:
            self.parts = fit(self.image, self.points, self.body.currentData(), {k: b.isChecked() for k, b in self.options.items()})
        except ValueError as error:
            return self.hint.setText(str(error))
        super().accept()


def choose_portrait(card):
    path, _ = QFileDialog.getOpenFileName(card, "Local portrait", "", "Images (*.jpg *.jpeg *.png *.webp)")
    if not path:
        return
    try:
        image = QImage.fromData(reference_png(path))
    except (ValueError, OSError) as error:
        return card.app.fail(error)
    dialog = Portrait(card, image.scaled(560, 540, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
    if dialog.exec():
        card.change(source={"type": "maker", "parts": dialog.parts}, description="Portrait fit from local landmarks")
        card.draw()
