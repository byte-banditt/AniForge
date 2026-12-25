"""Screen 4: voices that are still missing, the fast preview and the final video."""

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import QProgressBar

from ..shared.job import JobError
from ..voice.takes import make_take
from .captions import draw_captions
from .ui import Page, Panel, button, label, row


class ExportPage(Page):
    def __init__(self, app):
        super().__init__(app, "Export")
        area, column = self.scrolling()
        self.outer.addWidget(area)
        self.voices = Panel("Voices")
        self.voices_text = label()
        self.make_voices = button("Make the missing voices", self.speak_all, main=True)
        self.voices.add(self.voices_text, row(self.make_voices))
        video = Panel("Video")
        self.state, self.bar = label(), QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setAccessibleName("Rendering progress")
        self.bar.hide()
        self.preview = button("Render a fast preview", lambda: self.render_film("preview"), main=True)
        self.final = button("Render the final 1080p video", lambda: self.render_film("final"))
        video.add(label("The preview is small and quick. Only shots that changed are rendered again.", "soft"), self.state, self.bar, row(self.preview, self.final))
        other = Panel("Render on another computer")
        other.add(label("Saves a folder with everything the renderer needs. Copy it to the computer with the stronger graphics card.", "soft"),
                  row(button("Save the job folder", self.save_job)))
        self.watch = Panel("Watch")
        self.screen = QVideoWidget()
        self.screen.setMinimumHeight(330)
        self.player, self.output = QMediaPlayer(self), QAudioOutput(self)
        self.player.setAudioOutput(self.output)
        self.player.setVideoOutput(self.screen)
        self.watch.add(self.screen, row(button("Play from the start", self.play), button("Pause", self.player.pause), button("Show the file", self.reveal)))
        for panel in (self.voices, video, other, self.watch):
            column.addWidget(panel)
        column.addStretch(1)
        self.film = None

    def speak_all(self):
        store = self.app.store
        folder, project, missing = store.place(), store.project, store.lines_without_voice()

        def work(tell):
            sarvam, casts = self.app.sarvam(), {}
            for number, line in enumerate(missing, 1):
                tell(self.app.progress, f"Making voice {number} of {len(missing)}")
                tell(lambda pair: store.add_take(*pair) and self.app.refresh(), (line, make_take(sarvam, folder, project, line, casts)))

        self.app.run("Making the voices", work, lambda _: self.app.say("All voices are made. Listen to them on the Shots screen."))

    def render_film(self, mode):
        self.player.stop()
        self.bar.setRange(0, 0)
        self.bar.show()
        self.app.start_render(mode, None, "Blender is rendering", lambda: self.show_film(mode), self.show_progress, self.bar.hide)

    def show_progress(self, event, job):
        """Progress over all frames of the film, finished shots included."""
        shots = {shot["id"]: shot for shot in job["shots"]}
        order = list(shots)
        if event.get("shot") not in shots:
            return
        before = sum(shots[s]["frames"] for s in order[:order.index(event["shot"])])
        here = shots[event["shot"]]["frames"] if event["event"] == "shot_done" else event.get("frame", 0)
        self.bar.setRange(0, job["frames"])
        self.bar.setValue(before + here)
        self.app.progress(f"Rendering shot {order.index(event['shot']) + 1} of {len(order)}")

    def show_film(self, mode):
        self.film = self.app.store.job_folder / "out" / mode / "film.mp4"
        if not self.film.is_file():
            return self.app.fail("Blender finished, but the video file is missing.")
        self.play()
        self.refresh()

    def play(self):
        self.player.setSource(QUrl())
        self.player.setSource(QUrl.fromLocalFile(str(self.film)))
        self.player.play()

    def reveal(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.film.parent)))

    def save_job(self):
        try:
            draw_captions(self.app.store.build("final"), self.app.store.job_folder)
        except JobError as error:
            return self.app.fail(error)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.app.store.job_folder)))
        self.app.say(f"Copy this folder to the other computer: {self.app.store.job_folder}")

    def refresh(self):
        project, missing = self.app.store.project, self.app.store.lines_without_voice()
        self.voices.setVisible(bool(project["lines"]))
        self.voices_text.setText(f"{len(missing)} of {len(project['lines'])} lines have no voice yet." if missing else "Every line has a voice.")
        self.make_voices.setVisible(bool(missing))
        problems = self.app.store.problems()
        ready = bool(project["shots"]) and not missing and not problems and not self.app.worker.busy
        seconds = sum(s["seconds"] for s in project["shots"])
        self.state.setText("Write a script first." if not project["shots"] else "The Shots screen lists what has to be corrected first." if problems
                           else "Make the missing voices first." if missing else f"{len(project['shots'])} shots, {seconds:g} seconds.")
        self.make_voices.setEnabled(not self.app.worker.busy)
        self.preview.setEnabled(ready)
        self.final.setEnabled(ready)
        self.watch.setVisible(bool(self.film and self.film.is_file()))
