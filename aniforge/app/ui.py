"""The look of the app and the small building blocks the screens share."""

import re
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QComboBox, QFormLayout, QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QScrollArea, QSlider, QVBoxLayout, QWidget

from . import scene

STYLE = """
* { font-size: 14px; }
QWidget { background: NIGHT; color: TEXT; }
QLabel, QCheckBox { background: transparent; }
QLabel[role=title] { font-family: DISPLAY; font-size: 34px; font-weight: 800; }
QLabel[role=hero] { font-family: DISPLAY; font-size: 50px; font-weight: 900; }
QLabel[role=heading] { font-family: DISPLAY; font-size: 20px; font-weight: 700; }
QLabel[role=strong] { font-size: 15px; }
QLabel[role=soft] { color: SOFT; }
QLabel[role=warning] { color: #ffab70; }
QLabel[role=good] { color: #8fe0a8; }
QFrame[role=panel] { background: PANEL; border-radius: 12px; }
QFrame[role=panel] QWidget { background: PANEL; }
#sidebar, #sidebar QWidget { background: RAIL; }
#sidebar QPushButton { text-align: left; padding: 11px 12px; border: 1px solid transparent; border-radius: 8px; background: transparent; }
#sidebar QPushButton:hover { background: PANEL; }
#sidebar QPushButton:checked { background: FIELD; font-weight: 600; }
#sidebar QPushButton:focus { border-color: SOFT; }
#hero, #hero QWidget { background: transparent; }
#hero QPlainTextEdit { background: rgba(10, 12, 20, 0.82); border: 1px solid #59617f; border-radius: 10px; font-size: 17px; padding: 10px 14px; }
#hero QPlainTextEdit:focus { border: 1px solid LANTERN; }
#hero QPushButton { background: rgba(36, 40, 56, 0.92); border: 1px solid #59617f; }
#hero QPushButton:hover { background: #2f3449; }
QPushButton, QComboBox, QLineEdit, QPlainTextEdit, QDoubleSpinBox, QSpinBox {
  background: FIELD; border: 1px solid EDGE; border-radius: 8px; padding: 6px 11px; min-height: 20px; selection-background-color: LANTERN; selection-color: INK; }
QFrame[role=panel] QPushButton, QFrame[role=panel] QComboBox, QFrame[role=panel] QLineEdit, QFrame[role=panel] QPlainTextEdit,
QFrame[role=panel] QDoubleSpinBox, QFrame[role=panel] QSpinBox { background: FIELD; }
QPushButton:hover, QFrame[role=panel] QPushButton:hover { background: #2f3449; border-color: #59617f; }
QPushButton:pressed, QFrame[role=panel] QPushButton:pressed { background: RAIL; }
QPushButton:disabled, QComboBox:disabled, QFrame[role=panel] QPushButton:disabled { color: #7d839a; background: #1d2030; border-color: #2a2f42; }
QPushButton[role=main]:enabled, QFrame[role=panel] QPushButton[role=main]:enabled { background: LANTERN; border-color: LANTERN; color: INK; font-weight: 600; }
QPushButton[role=main]:enabled:hover, QFrame[role=panel] QPushButton[role=main]:enabled:hover { background: #fff0a0; }
QPushButton:focus, QComboBox:focus, QLineEdit:focus, QPlainTextEdit:focus, QDoubleSpinBox:focus, QSpinBox:focus { border: 1px solid LANTERN; }
QComboBox::drop-down { border: none; width: 28px; }
QComboBox::down-arrow { image: url(ICONS/down.svg); width: 12px; height: 12px; }
QAbstractSpinBox { padding-right: 26px; max-height: 20px; }
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button { border: none; background: transparent; width: 24px; }
QAbstractSpinBox::up-button { subcontrol-position: top right; margin-top: 2px; }
QAbstractSpinBox::down-button { subcontrol-position: bottom right; margin-bottom: 2px; }
QAbstractSpinBox::up-arrow { image: url(ICONS/up.svg); width: 10px; height: 10px; }
QAbstractSpinBox::down-arrow { image: url(ICONS/down.svg); width: 10px; height: 10px; }
#clear { background: transparent; }
#footer { background: RAIL; border-top: 1px solid FIELD; }
#footer QWidget { background: transparent; }
#footer QPushButton { background: FIELD; padding: 8px 16px; }
#footer QPushButton:hover { background: #2f3449; }
#footer QProgressBar { background: FIELD; }
QMenuBar { background: RAIL; }
QMenuBar::item { background: transparent; padding: 4px 10px; }
QMenuBar::item:selected { background: FIELD; }
QMenu { border: 1px solid EDGE; padding: 4px; }
QMenu::item { padding: 6px 20px; border-radius: 5px; }
QMenu::item:selected { background: FIELD; }
QMenu::item:disabled { color: #7d839a; }
QToolTip { background: FIELD; color: TEXT; border: 1px solid EDGE; padding: 4px; }
QComboBox QAbstractItemView { background: FIELD; selection-background-color: LANTERN; selection-color: INK; }
QPlainTextEdit[role=speech] { font-size: 19px; }
QProgressBar { background: FIELD; border: none; border-radius: 4px; max-height: 8px; }
QProgressBar::chunk { background: LANTERN; border-radius: 4px; }
QScrollArea { border: none; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 0; }
QScrollBar::handle:vertical { background: EDGE; border-radius: 5px; min-height: 36px; }
QScrollBar::handle:vertical:hover { background: #59617f; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; border: none; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QCheckBox { spacing: 8px; padding: 3px; border: 1px solid transparent; border-radius: 6px; }
QCheckBox:focus { border-color: LANTERN; }
QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid #7d839a; border-radius: 4px; background: FIELD; }
QCheckBox::indicator:checked { background: LANTERN; border-color: LANTERN; image: url(ICONS/check.svg); }
QSlider::groove:horizontal { height: 4px; background: EDGE; border-radius: 2px; }
QSlider::sub-page:horizontal { background: LANTERN; border-radius: 2px; }
QSlider::handle:horizontal { width: 16px; margin: -6px 0; border-radius: 8px; background: TEXT; }
"""

ICONS = Path(__file__).parent
for word, value in {"DISPLAY": ", ".join(f'"{name}"' for name in scene.DISPLAY), "ICONS": ICONS.as_posix(),
                    **{name: getattr(scene, name) for name in ("NIGHT", "RAIL", "PANEL", "FIELD", "EDGE", "TEXT", "SOFT", "LANTERN", "INK")}}.items():
    STYLE = re.sub(rf"\b{word}\b", lambda _, value=value: value, STYLE)
LINE = 34  # height of one field, and of the label beside it


class Form(QFormLayout):
    """Labels on the left, in line with their fields."""

    def __init__(self):
        super().__init__()
        # Said in full, because a Mac centres the rows and keeps the fields small by itself.
        self.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        self.setFormAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.setRowWrapPolicy(QFormLayout.RowWrapPolicy.DontWrapRows)
        self.setHorizontalSpacing(14)
        self.setVerticalSpacing(8)

    def addRow(self, text, field):
        name = label(text, wrap=False)
        name.setFixedHeight(LINE)
        name.setBuddy(field)
        super().addRow(name, field)


def form():
    return Form()


def step_icon(number, state):
    """The number of a screen in a circle: a tick when it is done, lit when it is next."""
    size = 22
    picture = QPixmap(size * 2, size * 2)
    picture.setDevicePixelRatio(2)
    picture.fill(Qt.GlobalColor.transparent)
    ring, inside, ink = {"done": ("#4d9468", "#1d3529", "#8fe0a8"), "next": (scene.LANTERN, scene.LANTERN, scene.INK)}.get(state, ("#59617f", scene.RAIL, scene.SOFT))
    painter = QPainter(picture)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor(ring), 1.4))
    painter.setBrush(QColor(inside))
    painter.drawEllipse(QRectF(1, 1, size - 2, size - 2))
    painter.setPen(QPen(QColor(ink), 1.8))
    if state == "done":
        painter.drawPolyline([QPointF(6.5, 11.5), QPointF(9.8, 14.6), QPointF(15.6, 7.8)])
    else:
        font = painter.font()
        font.setPixelSize(12)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(QRectF(0, 0, size, size), Qt.AlignmentFlag.AlignCenter, str(number))
    painter.end()
    return QIcon(picture)


def label(text="", role=None, wrap=True):
    made = QLabel(text)
    made.setTextFormat(Qt.TextFormat.PlainText)  # names and lines may come from a model or a file
    made.setWordWrap(wrap)
    if role:
        made.setProperty("role", role)
    return made


def button(text, clicked, main=False, tip=None, icon=None):
    made = QPushButton(text)
    if icon:
        made.setIcon(QIcon(str(ICONS / f"{icon}.svg")))
    made.clicked.connect(lambda: clicked())
    if main:
        made.setProperty("role", "main")
    if tip:
        made.setToolTip(tip)
    return made


def combo(items, changed=None):
    """items: [(value, text)]. The wheel does not change it, because it sits in scrolling pages."""
    made = QComboBox()
    for value, text in items:
        made.addItem(text, value)
    made.setMinimumWidth(84)  # a long item is cut in a small window, so that the page never is
    made.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    made.wheelEvent = lambda event: event.ignore()
    if changed:
        made.activated.connect(lambda _: changed())
    return made


def offer(box, items):
    """New items [(value, text)] for a combo. The choice stays, or becomes the first item if it is gone."""
    with QSignalBlocker(box):
        now = box.currentData()
        box.clear()
        for value, text in items:
            box.addItem(text, value)
        box.setCurrentIndex(max(0, box.findData(now)))


def choose(box, value):
    """Select without telling anyone. An unknown value shows as empty instead of as a wrong choice."""
    with QSignalBlocker(box):
        box.setCurrentIndex(box.findData(value))


def slider(low, high, changed):
    made = QSlider(Qt.Orientation.Horizontal)
    made.setRange(round(low * 100), round(high * 100))
    made.setMinimumHeight(LINE)
    made.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    made.wheelEvent = lambda event: event.ignore()
    # While dragging nothing is saved, so one drag is one step for undo. Keys and clicks save at once.
    made.sliderReleased.connect(lambda: changed())
    made.valueChanged.connect(lambda _: None if made.isSliderDown() else changed())
    return made


def set_slider(widget, value):
    with QSignalBlocker(widget):
        widget.setValue(round(value * 100))


def row(*widgets, stretch=None):
    holder = QWidget()
    layout = QHBoxLayout(holder)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(8)
    for widget in widgets:
        layout.addWidget(widget, 1 if widget is stretch else 0)
    if stretch is None:
        layout.addStretch(1)
    return holder


class Panel(QFrame):
    def __init__(self, heading=None):
        super().__init__()
        self.setProperty("role", "panel")
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(16, 14, 16, 16)
        self.box.setSpacing(10)
        if heading:
            self.box.addWidget(label(heading, "heading"))

    def add(self, *widgets):
        for widget in widgets:
            self.box.addWidget(widget)
        return self


class TextBox(QPlainTextEdit):
    """Plain text only. Saves when the user leaves the box."""

    left = Signal()

    def __init__(self, height, hint="", speech=False):
        super().__init__()
        self.setPlaceholderText(hint)
        self.setTabChangesFocus(True)
        self.setFixedHeight(height)
        if speech:
            self.setProperty("role", "speech")

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.left.emit()

    def show_text(self, text):
        if text != self.toPlainText():
            with QSignalBlocker(self):
                self.setPlainText(text)


class Page(QWidget):
    """A screen. `app` is the main window. `refresh` redraws everything from the project."""

    def __init__(self, app, title):
        super().__init__()
        self.app = app
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 24, 28, 20)
        outer.setSpacing(14)
        if title:
            outer.addWidget(label(title, "title"))
        self.outer = outer

    def scrolling(self):
        """A column that scrolls, for screens with much to show."""
        inner = QWidget()
        column = QVBoxLayout(inner)
        column.setContentsMargins(0, 0, 10, 0)
        column.setSpacing(14)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setWidget(inner)
        return area, column

    def refresh(self):
        pass
