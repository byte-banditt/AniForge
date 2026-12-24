"""Draws the captions as pictures for the renderer.

Qt joins Hindi and Marathi letters correctly and Blender does not, so the app draws the words
and Blender only lays the finished pictures over the film. They stay still when the camera shakes.
"""

import shutil

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter

from ..config import write_json
from ..shared.job import digest


def picture(text, width, height, title=False):
    image = QImage(width, height, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    font = QFont()
    font.setBold(True)
    size = height * (.13 if title else .062)
    room = QRect(int(width * .08), int(height * .05), int(width * .84), int(height * .90))
    flags = Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignHCenter | (Qt.AlignmentFlag.AlignVCenter if title else Qt.AlignmentFlag.AlignBottom)
    while True:  # a very long line gets smaller letters, never more than a third of the picture
        font.setPixelSize(max(8, int(size)))
        painter.setFont(font)
        needed = painter.boundingRect(room, flags, text)
        if size <= 8 or needed.height() <= height * (.6 if title else .34) and needed.width() <= room.width():
            break
        size *= .92
    edge = max(1, round(size * .07))
    painter.setPen(QColor(8, 8, 18))
    for x in range(-edge, edge + 1):
        for y in range(-edge, edge + 1):
            if x * x + y * y <= edge * edge + 1:
                painter.drawText(room.translated(x, y), flags, text)
    painter.setPen(QColor(255, 255, 255))
    painter.drawText(room, flags, text)
    painter.end()
    return image


def draw_captions(job, folder):
    """Writes JOB_DIR/captions: one picture for each spoken line, one for the title, and index.json."""
    place, (width, height) = folder / "captions", job["resolution"]
    shutil.rmtree(place, ignore_errors=True)
    place.mkdir(parents=True)
    words = {shot["id"]: shot["caption"] for shot in job["shots"] if shot["caption"]}
    if any("title_card" in shot["effects"] for shot in job["shots"]):
        words["title"] = job["title"]
    index = {"resolution": job["resolution"]}
    for name, text in words.items():
        index[name] = {"text": text, "file": f"{name}-{digest([text, width, height])[:10]}.png"}
        if not picture(text, width, height, name == "title").save(str(place / index[name]["file"])):
            raise OSError(f"The caption picture for {name} could not be saved in {place}.")
    write_json(place / "index.json", index)
