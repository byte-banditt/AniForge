"""Screen 4: watch the film, render it, and take it out of the app."""

import shutil
from pathlib import Path

from PySide6.QtCore import QSignalBlocker, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import QFileDialog, QSlider

from ..shared.job import JobError
from ..voice.takes import make_take
from .captions import draw_captions
from .steps import in_words, without_look
from .ui import Page, Panel, button, label, row


def clock(milliseconds):
    return f"{milliseconds // 60000}:{milliseconds // 1000 % 60:02}"


class ExportPage(Page):
    def __init__(self, app):
        super().__init__(app, "Export")
        area, column = self.scrolling()
        self.outer.addWidget(area)
        self.voices = Panel("Voices")
        self.voices_text = label()
        self.make_voices = button("Make the missing voices", self.speak_all)
        self.voices_row = row(self.make_voices)
        self.voices.add(self.voices_text, self.voices_row)
        video = Panel("Video")
        self.state, self.blocked = label(), label("", "warning")
        self.preview = button("Render a fast preview", lambda: self.render_film("preview"))
        self.final = button("Render the final 1080p video", lambda: self.render_film("final"))
        video.add(label("The preview is small and quick. Only shots that changed are rendered again.", "soft"), self.state, self.blocked, row(self.preview, self.final))
        other = Panel("Render on another computer")
        other.add(label("Saves a folder with everything the renderer needs. Copy it to the computer with the stronger graphics card.", "soft"),
                  row(button("Save the job folder", self.save_job)))
        self.watch = Panel("Watch")
        self.screen = QVideoWidget()
        self.screen.setMinimumHeight(330)
        self.player, self.output = QMediaPlayer(self), QAudioOutput(self)
        self.player.setAudioOutput(self.output)
        self.player.setVideoOutput(self.screen)
        self.old = label("This film is older than your last change.", "warning")
        self.toggle = button("Play", self.play_or_pause)
        self.toggle.setMinimumWidth(84)
        self.place, self.time = QSlider(Qt.Orientation.Horizontal), label("0:00", "soft", wrap=False)
        self.place.setAccessibleName("Place in the film")
        self.place.sliderMoved.connect(self.player.setPosition)
        self.player.positionChanged.connect(self.show_place)
        self.player.durationChanged.connect(lambda length: self.place.setRange(0, length))
        self.player.playbackStateChanged.connect(lambda state: self.toggle.setText("Pause" if state == QMediaPlayer.PlaybackState.PlayingState else "Play"))
        self.watch.add(self.old, self.screen, row(self.toggle, self.place, self.time, stretch=self.place),
                       row(button("Save the video as...", self.save_film), button("Show the file", self.reveal)))
        for panel in (self.watch, video, self.voices, other):
            column.addWidget(panel)
        column.addStretch(1)
        self.loaded = None

    @property
    def film(self):
        return self.app.store.film()

    def forget(self):
        """Another project was opened."""
        self.player.stop()
        self.player.setSource(QUrl())
        self.loaded = None

    def speak_all(self):
        store = self.app.store
        folder, project, missing = store.place(), store.project, store.lines_without_voice()

        def work(tell):
            sarvam = self.app.sarvam()
            for number, line in enumerate(missing, 1):
                tell(self.app.progress, f"Making voice {number} of {len(missing)}")
                tell(lambda pair: store.add_take(*pair) and self.app.refresh(), (line, make_take(sarvam, folder, project, line)))

        self.app.run("Making the voices", work, self.after_voices)

    def after_voices(self, _):
        self.app.refresh()
        self.app.say("All voices are made. You can listen to them on the Shots screen.")

    def render_film(self, mode):
        self.forget()  # Windows cannot replace a file that is being played
        self.app.start_render(mode, None, "Blender is starting", lambda: self.show_film(mode), self.show_progress)

    def show_progress(self, event, job):
        """Progress over all frames of the film, finished shots included."""
        shots = {shot["id"]: shot for shot in job["shots"]}
        order = list(shots)
        if event.get("shot") not in shots:
            return
        before = sum(shots[s]["frames"] for s in order[:order.index(event["shot"])])
        here = shots[event["shot"]]["frames"] if event["event"] == "shot_done" else event.get("frame", 0)
        self.app.bar.setRange(0, job["frames"])
        self.app.bar.setValue(before + here)
        self.app.progress(f"Rendering shot {order.index(event['shot']) + 1} of {len(order)}")

    def show_film(self, mode):
        if not (self.app.store.job_folder / "out" / mode / "film.mp4").is_file():
            return self.app.fail("Blender finished, but the video file is missing.")
        self.app.show_page("Export")
        self.play()

    def load(self):
        """The first picture is shown, and nothing plays by itself."""
        film = self.film
        if film and self.loaded != (film, film.stat().st_mtime):
            self.loaded = (film, film.stat().st_mtime)
            self.player.setSource(QUrl())
            self.player.setSource(QUrl.fromLocalFile(str(film)))
            self.player.pause()

    def play(self):
        self.load()
        self.player.setPosition(0)
        self.player.play()

    def play_or_pause(self):
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def show_place(self, now):
        if not self.place.isSliderDown():
            with QSignalBlocker(self.place):
                self.place.setValue(now)
        self.time.setText(f"{clock(now)} / {clock(self.player.duration())}")

    def save_film(self):
        name = "".join(c for c in self.app.store.project["title"] if c.isalnum() or c in " -_").strip() or "film"
        target, _ = QFileDialog.getSaveFileName(self, "Save the video", str(Path.home() / f"{name}.mp4"), "Video (*.mp4)")
        if target:
            shutil.copyfile(self.film, target)
            self.app.say(f"Saved: {target}")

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
        self.voices_row.setVisible(bool(missing))
        problems = self.app.store.problems()
        faceless = without_look(project)
        ready = bool(project["shots"]) and not missing and not problems and not faceless and not self.app.worker.busy
        seconds = sum(s["seconds"] for s in project["shots"])
        self.state.setText(f"{len(project['shots'])} shots, {seconds:g} seconds." if project["shots"] else "There is no script yet.")
        reasons = [f"{c['name']} has no look yet." for c in faceless] + [in_words(project, p) for p in problems]
        reasons += [f"{len(missing)} of {len(project['lines'])} lines have no voice yet."] if missing else []
        self.blocked.setVisible(bool(project["shots"] and reasons))
        self.blocked.setText("Before the film can be rendered:\n" + "\n".join(f"\u2022 {reason}" for reason in reasons[:6]))
        self.make_voices.setEnabled(not self.app.worker.busy)
        self.preview.setEnabled(ready)
        self.final.setEnabled(ready)
        self.watch.setVisible(self.film is not None and not self.app.worker.busy)
        self.old.setVisible(not self.app.store.film_is_current())
        if not self.app.worker.busy:
            self.load()
