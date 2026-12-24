"""Starts Blender in the background with our fixed script and reads its progress."""

import json
import subprocess
import threading
from pathlib import Path

RENDER_SCRIPT = Path(__file__).resolve().parents[1] / "blender" / "render_job.py"
MARK = "ANIFORGE "


class BlenderError(RuntimeError):
    pass


def command(blender, script, *arguments):
    """Always a list, never a shell string. Scripts inside opened files stay disabled."""
    return [str(blender), "--background", "--factory-startup", "--disable-autoexec", "--python-exit-code", "1",
            "--python", str(script), "--", *map(str, arguments)]


class Blender:
    def __init__(self, blender, script=RENDER_SCRIPT):
        self.blender, self.script = Path(blender), Path(script)
        self._process, self._stopped = None, threading.Event()

    def run(self, *arguments, on_event=lambda event: None):
        """Blocks until Blender ends, so call it from a worker thread. Raises BlenderError with a clear reason."""
        if not self.blender.is_file():
            raise BlenderError(f"Blender was not found at {self.blender}. Choose it in Settings.")
        if not self.script.is_file():
            raise BlenderError("The renderer (aniforge/blender/render_job.py) is missing from this copy of AniForge. Download the complete program again.")
        self._stopped.clear()
        self._process = subprocess.Popen(command(self.blender, self.script, *arguments), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                         stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
        reason, recent = None, []
        with self._process as process:
            for line in process.stdout:
                recent = [*recent[-19:], line.rstrip()]
                if not line.startswith(MARK):
                    continue
                try:
                    event = json.loads(line[len(MARK):])
                except ValueError:
                    continue
                if event.get("event") == "error":
                    reason = event.get("message")
                on_event(event)
        if self._stopped.is_set():
            raise BlenderError("Stopped.")
        if process.returncode or reason:
            raise BlenderError(reason or f"Blender stopped with code {process.returncode}. Its last lines were:\n" + "\n".join(recent))

    def stop(self):
        self._stopped.set()
        if self._process and self._process.poll() is None:
            self._process.terminate()
