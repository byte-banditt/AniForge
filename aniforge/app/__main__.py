"""python -m aniforge.app"""

import sys

from PySide6.QtWidgets import QApplication

from .window import Window


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("AniForge")
    app.setStyle("Fusion")  # the same look on Mac and Windows
    window = Window()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
