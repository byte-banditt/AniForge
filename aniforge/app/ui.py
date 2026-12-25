"""The look of the app and the small building blocks the screens share."""

from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QComboBox, QFormLayout, QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QScrollArea, QSlider, QVBoxLayout, QWidget

STYLE = """
* { font-size: 14px; }
QWidget { background: #17191f; color: #e9e7e2; }
QLabel, QCheckBox { background: transparent; }
QLabel[role=title] { font-size: 24px; font-weight: 600; }
QLabel[role=heading] { font-size: 16px; font-weight: 600; }
QLabel[role=strong] { font-size: 15px; }
QLabel[role=soft] { color: #a3a6b1; }
QLabel[role=warning] { color: #ffb86b; }
QLabel[role=good] { color: #8fd19e; }
QFrame[role=panel] { background: #1f222a; border-radius: 10px; }
QFrame[role=panel] QWidget { background: #1f222a; }
#sidebar, #sidebar QWidget { background: #111318; }
#sidebar QPushButton { text-align: left; padding: 9px 10px; border: none; border-radius: 8px; background: transparent; }
#sidebar QPushButton:hover { background: #1f222a; }
#sidebar QPushButton:checked { background: #2a2e39; font-weight: 600; }
QPushButton, QComboBox, QLineEdit, QPlainTextEdit, QDoubleSpinBox, QSpinBox {
  background: #282c36; border: 1px solid #3a3f4c; border-radius: 7px; padding: 6px 10px; min-height: 20px; }
QFrame[role=panel] QPushButton, QFrame[role=panel] QComboBox, QFrame[role=panel] QLineEdit, QFrame[role=panel] QPlainTextEdit,
QFrame[role=panel] QDoubleSpinBox, QFrame[role=panel] QSpinBox { background: #282c36; }
QPushButton:hover { background: #333846; }
QPushButton:disabled, QComboBox:disabled { color: #747884; background: #20232b; }
QPushButton[role=main], QFrame[role=panel] QPushButton[role=main] { background: #c93a4e; border-color: #c93a4e; color: white; font-weight: 600; }
QPushButton[role=main]:hover { background: #d94c60; }
QPushButton[role=main]:disabled, QFrame[role=panel] QPushButton[role=main]:disabled { background: #4a2a31; border-color: #4a2a31; color: #a98d92; }
QPushButton:focus, QComboBox:focus, QLineEdit:focus, QPlainTextEdit:focus, QDoubleSpinBox:focus, QSpinBox:focus, QListWidget:focus { border: 1px solid #f08a99; }
QComboBox::drop-down { border: none; width: 28px; }
QComboBox::down-arrow { image: url(ICONS/down.svg); width: 12px; height: 12px; }
QAbstractSpinBox { padding-right: 26px; max-height: 20px; }
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button { border: none; background: transparent; width: 24px; }
QAbstractSpinBox::up-button { subcontrol-position: top right; margin-top: 2px; }
QAbstractSpinBox::down-button { subcontrol-position: bottom right; margin-bottom: 2px; }
QAbstractSpinBox::up-arrow { image: url(ICONS/up.svg); width: 10px; height: 10px; }
QAbstractSpinBox::down-arrow { image: url(ICONS/down.svg); width: 10px; height: 10px; }
#footer { background: #1f222a; border-top: 1px solid #2f333e; }
#footer QWidget { background: transparent; }
#footer QPushButton { background: #282c36; padding: 8px 16px; }
#footer QPushButton:hover { background: #333846; }
#footer QPushButton[role=main] { background: #c93a4e; }
#footer QPushButton[role=main]:hover { background: #d94c60; }
#footer QProgressBar { background: #282c36; }
QMenu { border: 1px solid #3a3f4c; padding: 4px; }
QMenu::item { padding: 6px 20px; border-radius: 5px; }
QMenu::item:selected { background: #2a2e39; }
QMenu::item:disabled { color: #747884; }
QToolTip { background: #282c36; color: #e9e7e2; border: 1px solid #3a3f4c; padding: 4px; }
QComboBox QAbstractItemView { background: #282c36; selection-background-color: #c93a4e; }
QPlainTextEdit[role=speech] { font-size: 19px; }
QListWidget { background: #111318; border: 1px solid #111318; border-radius: 10px; padding: 4px; }
QListWidget::item { border-radius: 8px; padding: 6px; }
QListWidget::item:selected { background: #2a2e39; color: #ffffff; border: 1px solid #c93a4e; }
QProgressBar { background: #282c36; border: none; border-radius: 4px; max-height: 8px; }
QProgressBar::chunk { background: #c93a4e; border-radius: 4px; }
QScrollArea { border: none; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 0; }
QScrollBar::handle:vertical { background: #3a3f4c; border-radius: 5px; min-height: 36px; }
QScrollBar::handle:vertical:hover { background: #565c6c; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; border: none; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QCheckBox { spacing: 8px; padding: 3px; border: 1px solid transparent; border-radius: 6px; }
QCheckBox:focus { border-color: #f08a99; }
QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid #7d8291; border-radius: 4px; background: #282c36; }
QCheckBox::indicator:checked { background: #c93a4e; border-color: #c93a4e; image: url(ICONS/check.svg); }
QSlider::groove:horizontal { height: 4px; background: #3a3f4c; border-radius: 2px; }
QSlider::handle:horizontal { width: 16px; margin: -6px 0; border-radius: 8px; background: #e9e7e2; }
"""


STYLE = STYLE.replace("ICONS", Path(__file__).parent.as_posix())
LINE = 34  # height of one field, and of the label beside it


class Form(QFormLayout):
    """Labels on the left, in line with their fields."""

    def __init__(self):
        super().__init__()
        self.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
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
    """The number of a screen in a circle: a tick when it is done, red when it is next."""
    size = 22
    picture = QPixmap(size * 2, size * 2)
    picture.setDevicePixelRatio(2)
    picture.fill(Qt.GlobalColor.transparent)
    ring, inside, ink = {"done": ("#3f7d53", "#28402f", "#8fd19e"), "next": ("#c93a4e", "#c93a4e", "#ffffff")}.get(state, ("#565c6c", "#111318", "#a3a6b1"))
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


def button(text, clicked, main=False, tip=None):
    made = QPushButton(text)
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
