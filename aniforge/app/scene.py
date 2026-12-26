"""The painted parts of the window: the theatre, the opening film, the cast posters, the picture cards, the burning button and the wipe.

The look comes from our own film: rain at night, a yellow lantern, and the torn-paper glow around Tara.
"""

import functools
import math
import random
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, QSize, Qt, QTimer, QUrl, QVariantAnimation, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetricsF, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QVideoSink
from PySide6.QtWidgets import QAbstractButton, QButtonGroup, QGridLayout, QHBoxLayout, QPushButton, QSizePolicy, QWidget

ART = Path(__file__).parent / "art"
NIGHT, RAIL, PANEL, FIELD, EDGE = "#10121c", "#0a0c14", "#191c2a", "#242838", "#373d54"
TEXT, SOFT, LANTERN, FLAME, INK = "#f3f0e8", "#a8aec4", "#ffe36b", "#f5853a", "#1a1405"
PEOPLE = ("#e8475c", "#6fb4f2")  # first and second character, wherever they appear
DISPLAY = ("Avenir Next Condensed", "Bahnschrift", "Arial Narrow")  # already on macOS and Windows, so nothing is shipped


@functools.cache
def calm():
    """The user asked the system for less motion. Then every picture stands still and every change is instant."""
    try:
        if sys.platform == "darwin":
            asked = subprocess.run(["defaults", "read", "com.apple.universalaccess", "reduceMotion"], capture_output=True, text=True, timeout=2)
            return asked.stdout.strip() == "1"
        if sys.platform == "win32":
            import ctypes
            shown = ctypes.c_int(1)
            ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(shown), 0)  # SPI_GETCLIENTAREAANIMATION
            return not shown.value
    except (OSError, subprocess.SubprocessError):
        pass
    return False


def display(size, weight=QFont.Weight.Black):
    font = QFont()
    font.setFamilies([*DISPLAY, *font.families()])
    font.setPixelSize(size)
    font.setWeight(weight)
    return font


def colour_of(project, character_id):
    ids = [c["id"] for c in project["characters"]]
    return PEOPLE[ids.index(character_id) % len(PEOPLE)] if character_id in ids else SOFT


def rounded(rect, radius):
    path = QPainterPath()
    path.addRoundedRect(QRectF(rect), radius, radius)
    return path


def cover(painter, rect, picture, zoom=1.0, top=0.5):
    """Fill the box with the middle of a picture. `top` 0 keeps its upper edge."""
    if picture.isNull() or rect.isEmpty():
        return
    scale = max(rect.width() / picture.width(), rect.height() / picture.height()) * zoom
    wide, high = rect.width() / scale, rect.height() / scale
    painter.drawImage(QRectF(rect), picture, QRectF((picture.width() - wide) / 2, (picture.height() - high) * top, wide, high))


def torn(box, out, seed, step=16):
    """A torn paper edge around a box, like the glow around a character who gathers strength."""
    chance, points = random.Random(seed), []
    corners = [box.topLeft(), box.topRight(), box.bottomRight(), box.bottomLeft()]
    for number, (x, y) in enumerate(((0, -1), (1, 0), (0, 1), (-1, 0))):
        start, end = corners[number], corners[(number + 1) % 4]
        count = max(2, round(math.hypot(end.x() - start.x(), end.y() - start.y()) / step))
        for part in range(count):
            along, away = (part + chance.uniform(0, 0.5)) / count, out * chance.uniform(0.2, 1)
            points.append(QPointF(start.x() + (end.x() - start.x()) * along + x * away, start.y() + (end.y() - start.y()) * along + y * away))
    return QPolygonF(points)


def animate(owner, milliseconds, step, done=lambda: None, curve=QEasingCurve.Type.OutCubic):
    """Runs `step` from 0 to 1. The owner keeps the animation, otherwise Python would throw it away."""
    moving = QVariantAnimation(owner)
    moving.setDuration(milliseconds)
    moving.setStartValue(0.0)
    moving.setEndValue(1.0)
    moving.setEasingCurve(curve)
    moving.valueChanged.connect(step)
    moving.finished.connect(done)
    moving.start()
    return moving


def slash(painter, rect, amount):
    """The slanted edge of a wipe. Returns the part of the box that is not reached yet."""
    lean = rect.height() * 0.35
    x = rect.left() - lean + (rect.width() + 2 * lean) * amount
    band = lambda left, right: QPolygonF([QPointF(left + lean, rect.top()), QPointF(right + lean, rect.top()), QPointF(right - lean, rect.bottom()), QPointF(left - lean, rect.bottom())])
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(FLAME))
    painter.drawPolygon(band(x - 34, x - 12))
    painter.setBrush(QColor(LANTERN))
    painter.drawPolygon(band(x - 14, x + 6))
    rest = QPainterPath()
    rest.addPolygon(QPolygonF([QPointF(x + lean, rect.top()), QPointF(rect.right() + 9e3, rect.top()), QPointF(rect.right() + 9e3, rect.bottom()), QPointF(x - lean, rect.bottom())]))
    return rest


class Wipe(QWidget):
    """The old screen is cut away with one stroke."""

    def __init__(self, over):
        super().__init__(over)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.picture, self.amount, self.moving = QPixmap(), 1.0, None
        self.hide()

    def start(self, picture):
        if self.moving:
            self.moving.stop()
        self.picture, self.amount = picture, 0.0
        self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()
        self.moving = animate(self, 220, self._step, self.hide)

    def _step(self, amount):
        self.amount = amount
        self.update()

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rest = slash(painter, QRectF(self.rect()), self.amount)
        painter.setClipPath(rest)
        painter.drawPixmap(0, 0, self.picture)


class Theatre(QWidget):
    """Shows a picture or a film. It paints the film itself, so text and buttons can lie on top."""

    def __init__(self, sound=True, fill=False, radius=12):
        super().__init__()
        self.picture, self.text, self.count, self.fill, self.radius = QImage(), "", "", fill, radius
        self.film, self._at = None, 0
        self.player, self.sink = QMediaPlayer(self), QVideoSink(self)
        self.player.setVideoOutput(self.sink)
        if sound:
            self.output = QAudioOutput(self)
            self.player.setAudioOutput(self.output)
        self.sink.videoFrameChanged.connect(self._frame)
        self.player.mediaStatusChanged.connect(self._ready)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    playing = property(lambda self: self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState)

    def _frame(self, frame):
        picture = frame.toImage() if self.film and frame.isValid() else QImage()
        if not picture.isNull():
            self.picture = picture
            self.update()

    def _ready(self, status):
        if status == QMediaPlayer.MediaStatus.LoadedMedia and self._at:
            self.player.setPosition(self._at)

    def load(self, film, at=None):
        """A new film shows its picture at this place and waits. One that is there already goes on as it was, or from this place."""
        now = (Path(film), Path(film).stat().st_mtime_ns)
        if self.film != now:
            self.film, self._at = now, at or 0
            self.text = self.count = ""
            self.player.setSource(QUrl())
            self.player.setSource(QUrl.fromLocalFile(str(film)))
            self.player.pause()
        elif at is not None:
            self.player.setPosition(at)

    def put(self, path=None, text="", count=""):
        """A single picture, or only words. A film that was there is let go."""
        self.forget()
        self.picture = QImage(str(path)) if path else QImage()
        self.text, self.count = text, count
        self.update()

    def forget(self):
        """Windows cannot replace a file that is still being played."""
        if self.film:
            self.film = None
            self.player.stop()
            self.player.setSource(QUrl())

    def sizeHint(self):
        return QSize(640, 360)

    def minimumSizeHint(self):
        return QSize(320, 180)

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        box = QRectF(self.rect())
        if self.radius:
            painter.setClipPath(rounded(box, self.radius))
        painter.fillRect(box, QColor(RAIL))
        if not self.picture.isNull():
            if self.fill:
                cover(painter, box, self.picture, top=0.3)
            else:
                size = QSize(self.picture.size()).scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
                painter.drawImage(QRectF((box.width() - size.width()) / 2, (box.height() - size.height()) / 2, size.width(), size.height()), self.picture)
        self.paint_words(painter, box)

    def paint_words(self, painter, box):
        if self.count:
            shade = QLinearGradient(0, box.bottom() - 120, 0, box.bottom())
            shade.setColorAt(0, QColor(10, 12, 20, 0))
            shade.setColorAt(1, QColor(10, 12, 20, 225))
            painter.fillRect(box, shade)
            painter.setPen(QColor(LANTERN))
            painter.setFont(display(58))
            painter.drawText(box.adjusted(22, 0, -22, -12), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom, self.count)
        if self.text:
            painter.setPen(QColor(TEXT if self.count else SOFT))
            painter.setFont(self.font())
            where = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom if self.count else Qt.AlignmentFlag.AlignCenter
            painter.drawText(box.adjusted(22, 0, -22, -24 if self.count else 0), where | Qt.TextFlag.TextWordWrap, self.text)


class Hero(Theatre):
    """The top of the first screen. Our own film runs behind the words, or a picture of the open project stands there."""

    def __init__(self):
        super().__init__(sound=False, fill=True, radius=0)
        self.setObjectName("hero")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.player.setLoops(QMediaPlayer.Loops.Infinite)
        QGuiApplication.instance().applicationStateChanged.connect(lambda _: self.run())
        self.shown = None

    def feature(self, path):
        """`None` means the trailer."""
        if path == self.shown and (self.film or path):
            return
        self.shown = path
        trailer = ART / "trailer.mp4"
        if path or not trailer.is_file():
            self.put(path)
        else:
            self.load(trailer)
            self.run()

    def run(self):
        """It rests while nobody looks at it."""
        if not self.film:
            return
        active = QGuiApplication.applicationState() == Qt.ApplicationState.ApplicationActive
        self.player.play() if self.isVisible() and active and not calm() else self.player.pause()

    def showEvent(self, event):
        super().showEvent(event)
        self.run()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.run()

    def paint_words(self, painter, box):
        side = QLinearGradient(0, 0, box.width(), 0)
        for place, dark in ((0, 238), (0.42, 170), (0.8, 40), (1, 20)):
            side.setColorAt(place, QColor(10, 12, 20, dark))
        painter.fillRect(box, side)
        floor = QLinearGradient(0, box.height() * 0.55, 0, box.height())
        floor.setColorAt(0, QColor(16, 18, 28, 0))
        floor.setColorAt(1, QColor(NIGHT))
        painter.fillRect(box, floor)


class Poster(QWidget):
    """One character of the cast: the figure on the right, the name in large letters on the left."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(280)
        self.path, self.name, self.note, self.colour, self.hint = None, "", "", SOFT, ""
        self.figure, self.old, self.amount, self.moving = QImage(), QPixmap(), 1.0, None

    def put(self, path, name, note, colour, hint=""):
        if path != self.path:
            fresh = path and self.isVisible() and not calm()
            if fresh:
                self.old = self.grab()
            self.path, self.figure = path, QImage(str(path)) if path else QImage()
            if fresh:
                self.amount, self.moving = 0.0, animate(self, 420, self._step)
        self.name, self.note, self.colour, self.hint = name, note, colour, hint
        self.setAccessibleName(f"{name}. {note}. {'Picture of the character' if path else hint}")
        self.update()

    def _step(self, amount):
        self.amount = amount
        self.update()

    def paintEvent(self, _):
        painter, box = QPainter(self), QRectF(self.rect())
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        painter.setClipPath(rounded(box, 10))
        painter.fillRect(box, QColor(FIELD))
        if not self.figure.isNull():
            high = box.height() * 1.5
            wide = high * self.figure.width() / self.figure.height()
            edge = QRectF(0, self.figure.height() * 0.033, self.figure.width() * 0.02, self.figure.height() * box.height() / high)
            painter.drawImage(box, self.figure, edge)  # the wall at the edge of the picture goes on behind the name
            shade = QLinearGradient(0, 0, box.width() * 0.8, 0)
            shade.setColorAt(0, QColor(10, 12, 20, 190))
            shade.setColorAt(1, QColor(10, 12, 20, 0))
            painter.drawImage(QRectF(0, 0, wide, high).translated(box.width() - wide * 0.94, -high * 0.05), self._faded(round(wide * 2), round(high * 2)))
            painter.fillRect(box, shade)
        elif self.hint:
            painter.setPen(QColor(SOFT))
            painter.drawText(box.adjusted(20, 0, -20, -70), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.hint)
        floor = QLinearGradient(0, box.height() * 0.45, 0, box.height())
        floor.setColorAt(0, QColor(10, 12, 20, 0))
        floor.setColorAt(1, QColor(10, 12, 20, 215))
        painter.fillRect(box, floor)
        painter.fillRect(QRectF(0, 0, 6, box.height()), QColor(self.colour))
        room, size, text = box.width() - 44, 56, self.name.upper()
        while size > 24 and QFontMetricsF(display(size)).horizontalAdvance(text) > room:
            size -= 2
        painter.setPen(QColor(TEXT))
        painter.setFont(display(size))
        painter.drawText(QRectF(24, 0, room, box.height() - 34), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom, text)
        painter.setPen(QColor(TEXT))
        painter.setFont(self.font())
        painter.drawText(QRectF(24, 0, room, box.height() - 14), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom, self.note)
        if self.amount < 1 and not self.old.isNull():
            rest = slash(painter, box, self.amount)
            painter.setClipPath(rest, Qt.ClipOperation.IntersectClip)
            painter.drawPixmap(0, 0, self.old)

    def _faded(self, wide, high):
        """The figure without a hard left edge. Kept until the size or the picture changes."""
        key = (self.path, wide, high)
        if getattr(self, "_kept", (None, None))[0] != key:
            picture = self.figure.scaled(wide, high, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation).convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
            painter = QPainter(picture)
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
            fade = QLinearGradient(0, 0, wide * 0.3, 0)
            fade.setColorAt(0, QColor(0, 0, 0, 0))
            fade.setColorAt(1, QColor(0, 0, 0, 255))
            painter.fillRect(picture.rect(), fade)
            painter.end()
            self._kept = (key, picture)
        return self._kept[1]


class PictureCard(QAbstractButton):
    """A choice that is shown instead of described."""

    def __init__(self, picture, text, size=QSize(150, 92)):
        super().__init__()
        self.picture, self.size_, self.grown, self.moving = QImage(str(picture)) if picture else QImage(), size, 0.0, None
        self.setText(text)
        self.setAccessibleName(text)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def sizeHint(self):
        return self.size_

    def minimumSizeHint(self):
        return QSize(96, self.size_.height())

    def _grow(self, target):
        start = self.grown
        if calm():
            return self._set(target)
        if self.moving:
            self.moving.stop()
        self.moving = animate(self, 160, lambda amount: self._set(start + (target - start) * amount))

    def _set(self, amount):
        self.grown = amount
        self.update()

    def enterEvent(self, event):
        super().enterEvent(event)
        self._grow(1.0)

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self._grow(0.0)

    def paintEvent(self, _):
        painter, box = QPainter(self), QRectF(self.rect()).adjusted(2, 2, -2, -2)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        painter.setClipPath(rounded(box, 9))
        painter.fillRect(box, QColor(FIELD))
        cover(painter, box, self.picture, zoom=1 + 0.08 * self.grown, top=0.35)
        font = self.font()
        font.setPixelSize(13)
        font.setBold(True)
        painter.setFont(font)
        place, how = box.adjusted(10, 0, -10, -7), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom | Qt.TextFlag.TextWordWrap
        words = painter.boundingRect(place, how, self.text())
        painter.fillRect(QRectF(box.left(), words.top() - 6, box.width(), box.bottom() - words.top() + 6), QColor(10, 12, 20, 205))
        painter.setPen(QColor(LANTERN if self.isChecked() else TEXT))
        painter.drawText(place, how, self.text())
        painter.setClipping(False)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if self.isChecked() or self.hasFocus():
            painter.setPen(QPen(QColor(LANTERN if self.isChecked() else TEXT), 3))
            painter.drawPath(rounded(box, 9))
        if self.isChecked() and self.hasFocus():
            painter.setPen(QPen(QColor(TEXT), 1.5))
            painter.drawPath(rounded(box.adjusted(4, 4, -4, -4), 6))


class PictureChoice(QWidget):
    """A row of picture cards, of which one is chosen. The arrow keys work too."""

    picked = Signal()

    def __init__(self, items):
        """items: [(value, text, picture)]"""
        super().__init__()
        self.cards, self.group = {}, QButtonGroup(self)
        line = QGridLayout(self)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(8)
        for index, (value, text, picture) in enumerate(items):
            card = PictureCard(picture, text)
            card.setCheckable(True)
            card.clicked.connect(lambda _: self.picked.emit())
            self.group.addButton(card)
            self.cards[value] = card
            line.addWidget(card, index // 5, index % 5)

    def value(self):
        return next((value for value, card in self.cards.items() if card.isChecked()), None)

    def choose(self, value):
        if value in self.cards:
            self.cards[value].setChecked(True)


class BurningButton(QPushButton):
    """The next step. It flares up when there is a new one and when the mouse is on it. Otherwise it stands still."""

    ROOM = 10  # for the glow around the button
    LETTERS = staticmethod(lambda: display(19, QFont.Weight.Bold))

    def __init__(self, clicked):
        super().__init__()
        self.clicked.connect(lambda: clicked())
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.seed, self.left_over = 1, 0
        self.timer = QTimer(self)
        self.timer.setInterval(90)  # anime moves on every second or third picture
        self.timer.timeout.connect(self._flicker)

    def flare(self):
        self.left_over = 12
        if not calm():
            self.timer.start()

    def _flicker(self):
        self.seed += 1
        self.left_over -= 1
        if self.left_over <= 0 and not self.underMouse() or not self.isVisible():
            self.timer.stop()
        self.update()

    def enterEvent(self, event):
        super().enterEvent(event)
        self.flare()

    def sizeHint(self):
        return QSize(round(QFontMetricsF(self.LETTERS()).horizontalAdvance(self.text())) + 62 + 2 * self.ROOM, 44 + 2 * self.ROOM)

    minimumSizeHint = sizeHint

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(self.rect()).adjusted(self.ROOM, self.ROOM, -self.ROOM, -self.ROOM)
        lively = self.isDown() * -0.3 + (0.95 if self.timer.isActive() else 0.6)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(FLAME))
        painter.drawPolygon(torn(box, self.ROOM * lively, self.seed))
        painter.drawPath(rounded(box, 3))
        painter.setBrush(QBrush(QColor(LANTERN)))
        inside = box.adjusted(4, 4, -4, -4)
        painter.drawPolygon(torn(inside, 4 * lively, self.seed + 7))
        painter.drawPath(rounded(inside, 2))
        painter.setPen(QColor(INK))
        painter.setFont(self.LETTERS())
        painter.drawText(box.adjusted(18, 0, -40, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(INK))
        x, y = box.right() - 26, box.center().y()
        painter.drawPolygon(QPolygonF([QPointF(x, y - 7), QPointF(x + 11, y), QPointF(x, y + 7)]))
        if self.hasFocus():
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(INK), 2))
            painter.drawPath(rounded(inside.adjusted(3, 3, -3, -3), 2))
