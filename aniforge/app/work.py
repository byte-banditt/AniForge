"""Slow work runs in a thread. Its results always come back in the window's own thread."""

import sys
import threading
import traceback

from PySide6.QtCore import QObject, Qt, Signal, Slot


class Worker(QObject):
    """One task at a time, so two requests can never race for the same line or job folder."""

    changed = Signal()
    _deliver = Signal(object, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.label, self._stop = "", None
        self._deliver.connect(self._received, Qt.ConnectionType.QueuedConnection)

    busy = property(lambda self: bool(self.label))
    can_stop = property(lambda self: self._stop is not None)

    def start(self, label, task, done, failed, stop=None):
        """`task(tell)` runs in the thread. `tell(callback, value)` reports progress from there."""
        if self.busy:
            return False
        self.label, self._stop = label, stop

        def finish(callback, value):
            self.label, self._stop = "", None
            self.changed.emit()
            callback(value)

        def run():
            try:
                value, callback = task(self._deliver.emit), done
            except (RuntimeError, ValueError, OSError) as error:  # our own errors are written for the user
                value, callback = error, failed
            except Exception as error:
                traceback.print_exc(file=sys.stderr)
                value, callback = RuntimeError(f"Something went wrong inside the app ({type(error).__name__})."), failed
            self._deliver.emit(lambda v: finish(callback, v), value)

        self.changed.emit()
        threading.Thread(target=run, daemon=True).start()
        return True

    def stop(self):
        if self._stop:
            self._stop()

    @Slot(object, object)
    def _received(self, callback, value):
        callback(value)
