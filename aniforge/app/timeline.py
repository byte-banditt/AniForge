"""The film as a strip: pictures, voices and moves, each as long as it lasts."""

import functools
import wave
from typing import NamedTuple

import numpy
from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from ..shared.formats import CATALOGUE, MAX_SHOT, MIN_SHOT, chosen_take, full_shot
from .scene import FIELD, LANTERN, PANEL, PEOPLE, SOFT, TEXT, colour_of, cover, display, rounded

GUTTER, RULER, PICTURES, VOICE, MOVES, GAP = 58, 20, 78, 34, 24, 3
NARROWEST = 26
STEP = 1 / 8  # seconds, when the end of a shot is dragged


class Clip(NamedTuple):
    id: str
    seconds: float
    picture: object  # path or None
    camera: str
    colour: str
    voice: tuple | None  # (start, seconds, loudness of each bar), or None without a voice
    silent: bool  # there is a line, but no voice for it
    moves: tuple  # ((start, colour, it is an attack), ...)
    words: str


@functools.lru_cache(maxsize=256)
def loudness(path, _changed, bars=40):
    """(seconds, bars between 0 and 1) of a voice file, or None if it cannot be read."""
    try:
        with wave.open(path) as sound:
            seconds = sound.getnframes() / sound.getframerate()
            data = numpy.abs(numpy.frombuffer(sound.readframes(sound.getnframes()), numpy.int16).astype(numpy.int32))
    except (OSError, EOFError, ValueError, ZeroDivisionError, wave.Error):
        return None
    peaks = [float(part.max()) if len(part) else 0.0 for part in numpy.array_split(data, bars)]
    return seconds, tuple(p / max(1.0, *peaks) for p in peaks)


@functools.lru_cache(maxsize=128)
def small(path, _changed, high):
    return QImage(path).scaledToHeight(high, Qt.TransformationMode.SmoothTransformation)


def clips(store):
    project, made = store.project, []
    people = {c["id"]: c["name"] for c in project["characters"]}
    for number, shot in enumerate(map(full_shot, project["shots"]), 1):
        line = store.line(shot["line"]) if shot["line"] else None
        take, voice = chosen_take(line) if line else None, None
        if take:
            file = store.folder / take["file"]
            heard = loudness(str(file), file.stat().st_mtime_ns if file.is_file() else 0)
            voice = (shot["line_start"], *heard) if heard else (shot["line_start"], take["seconds"], ())
        moves = tuple((a["start"], colour_of(project, a["who"]), CATALOGUE["moves"].get(a["move"], {}).get("kind") == "attack") for a in shot["actions"])
        acted = [f"{people.get(a['who'], a['who'])}: {CATALOGUE['moves'].get(a['move'], {}).get('label', a['move']).lower()}" for a in shot["actions"][:3]]
        said = [f"{people.get(line['who'], line['who'])}, {CATALOGUE['directions'].get(line['direction'], {}).get('label', '?').lower()}: {line['text']}",
                *([] if take else ["No voice yet"])] if line else []
        words = "\n".join([f"Shot {number}, {round(shot['seconds'], 2):g} seconds", *(said or acted or ["Nobody moves"])])
        made.append(Clip(shot["id"], shot["seconds"], store.picture(shot["id"])[0], CATALOGUE["cameras"].get(shot["camera"], {}).get("label", ""),
                         colour_of(project, line["who"]) if line else SOFT, voice, bool(line and not take), moves, words))
    return made


class Timeline(QWidget):
    """Click or arrow keys choose a shot. The end of a shot can be dragged. The Length field does the same without dragging."""

    picked = Signal(int)
    resized = Signal(int, float)
    opened = Signal(int)

    def __init__(self, edit=True):
        super().__init__()
        self.edit, self.clips, self.row, self.head, self.made = edit, [], -1, None, None
        self._drag = None
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    # --- what a list of shots can do ---

    def count(self):
        return len(self.clips)

    def currentRow(self):
        return self.row

    def setCurrentRow(self, row):
        if 0 <= row < len(self.clips) and row != self.row:
            self.row = row
            self._tell()
            self.picked.emit(row)

    def put(self, found, row=None):
        self.clips = found
        if row is not None:
            self.row = row
        self._tell()

    def _tell(self):
        if 0 <= self.row < len(self.clips):
            self.setAccessibleName(f"Film strip with {len(self.clips)} shots. {self.clips[self.row].words}")
        self.update()

    def play_head(self, seconds):
        self.head = seconds
        self.update()

    def progress(self, share, row=None, picture=None):
        """While Blender draws: how much of the film is there, from 0 to 1, and the newest picture of one shot. None when it is over."""
        self.made = share
        if picture and 0 <= row < len(self.clips):
            self.clips[row] = self.clips[row]._replace(picture=picture)
        self.update()

    # --- where things are ---

    def sizeHint(self):
        return QSize(600, RULER + PICTURES + VOICE + MOVES + 10)

    def minimumSizeHint(self):
        return QSize(320, self.sizeHint().height())

    def edges(self):
        """[(left, width)] of every shot. A very short one is drawn wider than it is, so that it can still be hit."""
        if not self.clips:
            return []
        room = self.width() - GUTTER - 2
        lengths = [c.seconds for c in self.clips]
        if self._drag:
            number, _, _, scale, seconds = self._drag
            lengths[number] = seconds
        else:
            scale = room / sum(lengths)
            tiny = [s for s in lengths if s * scale < NARROWEST]
            if tiny and room > NARROWEST * len(lengths):
                scale = (room - NARROWEST * len(tiny)) / max(0.01, sum(lengths) - sum(tiny))
        left, found = float(GUTTER), []
        for seconds in lengths:
            wide = max(NARROWEST, seconds * scale)
            found.append((left, wide))
            left += wide
        return found

    def _x(self, seconds):
        for (left, wide), clip in zip(self.edges(), self.clips):
            if seconds <= clip.seconds:
                return left + wide * max(0, seconds) / clip.seconds
            seconds -= clip.seconds
        return float(self.width() - 2)

    def _at(self, x):
        return next((n for n, (left, wide) in enumerate(self.edges()) if left <= x < left + wide), None)

    def _end_at(self, x):
        return next((n for n, (left, wide) in enumerate(self.edges()) if abs(left + wide - x) <= 5), None) if self.edit else None

    # --- mouse and keys ---

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        x, end = event.position().x(), self._end_at(event.position().x())
        if end is not None:
            seconds = self.clips[end].seconds
            self._drag = (end, x, seconds, self.edges()[end][1] / seconds, seconds)
        elif self._at(x) is not None:
            self.setCurrentRow(self._at(x))

    def mouseMoveEvent(self, event):
        x = event.position().x()
        if self._drag:
            number, start, was, scale, _ = self._drag
            seconds = round((was + (x - start) / scale) / STEP) * STEP
            self._drag = (number, start, was, scale, min(MAX_SHOT, max(MIN_SHOT, seconds)))
            QToolTip.showText(event.globalPosition().toPoint(), f"{self._drag[4]:g} seconds", self)
            self.update()
        else:
            self.setCursor(Qt.CursorShape.SizeHorCursor if self._end_at(x) is not None else Qt.CursorShape.PointingHandCursor if self._at(x) is not None else Qt.CursorShape.ArrowCursor)

    def mouseReleaseEvent(self, event):
        if self._drag:
            number, _, was, _, seconds = self._drag
            self._drag = None
            self.update()
            if seconds != was:
                self.resized.emit(number, seconds)

    def mouseDoubleClickEvent(self, event):
        number = self._at(event.position().x())
        if number is not None:
            self.opened.emit(number)

    def keyPressEvent(self, event):
        steps = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1}
        if event.key() in steps:
            self.setCurrentRow(self.row + steps[event.key()])
        elif event.key() == Qt.Key.Key_Home:
            self.setCurrentRow(0)
        elif event.key() == Qt.Key.Key_End:
            self.setCurrentRow(len(self.clips) - 1)
        elif event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return):
            self.opened.emit(self.row)
        else:
            super().keyPressEvent(event)

    def event(self, event):
        if event.type() == QEvent.Type.ToolTip:
            number = self._at(event.pos().x())
            QToolTip.showText(event.globalPos(), self.clips[number].words if number is not None else "", self)
            return True
        return super().event(event)

    # --- drawing ---

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        font = self.font()
        font.setPixelSize(12)
        painter.setFont(font)
        painter.setPen(QColor(SOFT))
        top = RULER
        for name, high in (("Film", PICTURES), ("Voice", VOICE), ("Moves", MOVES)):
            painter.drawText(QRectF(0, top, GUTTER - 10, high), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, name)
            top += high + 3
        edges = self.edges()
        self._ruler(painter)
        for number, ((left, wide), clip) in enumerate(zip(edges, self.clips)):
            self._clip(painter, number, clip, QRectF(left, RULER, wide - GAP, PICTURES), wide / clip.seconds)
        if self.made is not None and edges:
            x = GUTTER + (sum(edges[-1]) - GUTTER) * self.made
            painter.fillRect(QRectF(x, RULER, self.width() - x, PICTURES), QColor(10, 12, 20, 190))
            painter.fillRect(QRectF(x - 1.5, RULER - 4, 3, PICTURES + 8), QColor(LANTERN))
        if self.head is not None:
            x = self._x(self.head)
            painter.fillRect(QRectF(x - 1, 8, 2, self.height() - 12), QColor(TEXT))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(TEXT))
            painter.drawPolygon(QPolygonF([QPointF(x - 6, 4), QPointF(x + 6, 4), QPointF(x, 14)]))
        if self.hasFocus():
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(SOFT), 1))
            painter.drawPath(rounded(QRectF(self.rect()).adjusted(GUTTER - 4, 1, -1, -1), 6))

    def _ruler(self, painter):
        total, taken = sum(c.seconds for c in self.clips), -99.0
        painter.setPen(QColor(SOFT))
        for second in range(0, int(total) + 1, 5):
            x = self._x(second)
            if x - taken > 40 and x < self.width() - 24:
                painter.drawText(QPointF(x, 12), f"{second // 60}:{second % 60:02}")
                taken = x

    def _clip(self, painter, number, clip, box, scale):
        chosen = number == self.row
        painter.save()
        painter.setClipPath(rounded(box, 6))
        painter.fillRect(box, QColor(FIELD))
        if clip.picture:
            cover(painter, box, small(str(clip.picture), clip.picture.stat().st_mtime_ns, PICTURES * 2) if clip.picture.is_file() else QImage())
        elif box.width() > 74:
            painter.setPen(QColor(SOFT))
            painter.drawText(box.adjusted(6, 4, -6, -20), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, clip.camera)
        painter.fillRect(QRectF(box.left(), box.bottom() - 22, box.width(), 22), QColor(10, 12, 20, 170))
        painter.setPen(QColor(LANTERN if chosen else TEXT))
        painter.setFont(display(16))
        painter.drawText(QRectF(box.left() + 7, box.bottom() - 22, 30, 21), Qt.AlignmentFlag.AlignVCenter, str(number + 1))
        painter.restore()
        if box.width() > 62:
            painter.setPen(QColor(TEXT))
            seconds = self._drag[4] if self._drag and self._drag[0] == number else clip.seconds
            painter.drawText(QRectF(box.left(), box.bottom() - 22, box.width() - 7, 21), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, f"{round(seconds, 1):g} s")
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if chosen:
            painter.setPen(QPen(QColor(LANTERN), 3))
            painter.drawPath(rounded(box.adjusted(0, -1, 0, 1), 6))
        self._voice(painter, clip, QRectF(box.left(), RULER + PICTURES + 3, box.width(), VOICE), scale)
        middle = RULER + PICTURES + VOICE + 6 + MOVES / 2
        for start, colour, attack in clip.moves:
            x, reach = min(box.left() + 6 + start * scale, box.right() - 5), 7 if attack else 3
            level = middle + (5 if colour == PEOPLE[1] else -5)  # both may move at the same moment
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(colour))
            if attack:  # the four-pointed spark of the film
                painter.drawPolygon(QPolygonF([QPointF(x + dx * reach, level + dy * reach) for dx, dy in ((0, -1), (0.22, -0.22), (1, 0), (0.22, 0.22), (0, 1), (-0.22, 0.22), (-1, 0), (-0.22, -0.22))]))
            else:
                painter.drawEllipse(QPointF(x, level), reach, reach)

    def _voice(self, painter, clip, box, scale):
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(PANEL))
        painter.drawRoundedRect(box, 5, 5)
        if clip.silent:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(clip.colour), 1.2, Qt.PenStyle.DashLine))
            painter.drawRoundedRect(box.adjusted(1, 1, -1, -1), 5, 5)
            if box.width() > 62:
                painter.setPen(QColor(SOFT))
                painter.drawText(box, Qt.AlignmentFlag.AlignCenter, "no voice")
        elif clip.voice:
            start, seconds, bars = clip.voice
            left, wide = box.left() + start * scale, min(seconds * scale, box.width() - start * scale)
            tint = QColor(clip.colour)
            tint.setAlpha(60)
            painter.setBrush(tint)
            painter.drawRoundedRect(QRectF(left, box.top(), max(4, wide), box.height()), 5, 5)
            shown = max(1, min(len(bars), int(wide / 4))) if bars else 0
            painter.setBrush(QColor(clip.colour))
            for number in range(shown):
                part = bars[number * len(bars) // shown:(number + 1) * len(bars) // shown] or (0,)
                high = max(2.0, max(part) * (box.height() - 8))
                painter.drawRoundedRect(QRectF(left + (number + 0.25) * wide / shown, box.center().y() - high / 2, max(1.5, wide / shown * 0.5), high), 1, 1)
