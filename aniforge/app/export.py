"""Screen 4: watch the film, render it, and take it out of the app."""

import shutil
from pathlib import Path

from PySide6.QtCore import QSignalBlocker, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QSlider, QVBoxLayout

from ..shared.job import JobError
from ..voice.takes import make_take
from .captions import draw_captions
from .scene import Theatre
from .steps import in_words, without_look
from .timeline import Timeline, clips
from .ui import ICONS, Page, Panel, button, label, row


def clock(milliseconds):
    return f"{milliseconds // 60000}:{milliseconds // 1000 % 60:02}"


class ExportPage(Page):
    def __init__(self, app):
        super().__init__(app, "Export")
        self.stage, self.strip = Theatre(), Timeline(edit=False)
        self.player = self.stage.player
        self.strip.picked.connect(self.go_to)
        self.strip.opened.connect(lambda _: self.play_or_pause())
        self.old = label("This film is older than your last change.", "warning")
        self.toggle = button("Play", self.play_or_pause, icon="play")
        self.toggle.setMinimumWidth(92)
        self.place, self.time = QSlider(Qt.Orientation.Horizontal), label("0:00", "soft", wrap=False)
        self.place.setAccessibleName("Place in the film")
        self.place.sliderMoved.connect(self.player.setPosition)
        self.player.positionChanged.connect(self.show_place)
        self.player.durationChanged.connect(lambda length: self.place.setRange(0, length))
        self.player.playbackStateChanged.connect(lambda _: self.show_playing())
        self.watch = row(self.toggle, self.place, self.time, stretch=self.place)
        left = QVBoxLayout()
        left.setSpacing(12)
        left.addWidget(self.old)
        left.addWidget(self.stage, 1)
        left.addWidget(self.watch)
        left.addWidget(self.strip)

        film = Panel("Film")
        self.state, self.blocked = label("", "strong"), label("", "warning")
        self.preview = button("Render a fast preview", lambda: self.render_film("preview"))
        self.final = button("Render the final 1080p video", lambda: self.render_film("final"))
        self.storyboard = button("Draw storyboard stills", lambda: self.app.start_render("still", None, "Drawing storyboard", lambda: self.app.show_page("Shots")))
        film.add(self.state, self.blocked, self.preview, self.storyboard, self.final, label("The preview is small and quick. Only shots that changed are rendered again.", "soft"))
        self.voices = Panel("Voices")
        self.voices_text = label()
        self.make_voices = button("Make the missing voices", self.speak_all)
        self.voices.add(self.voices_text, self.make_voices)
        self.take_out = Panel("Take it with you")
        self.save_preview = button("Save preview as…", lambda: self.save_film("preview"))
        self.save_final = button("Save final as…", self.save_film, main=True)
        self.take_out.add(self.save_final, self.save_preview, button("Show playing file", self.reveal))
        other = Panel("Render on another computer")
        other.add(label("Saves a folder with everything the renderer needs. Copy it to the computer with the stronger graphics card.", "soft"),
                  button("Save the job folder", self.save_job))
        area, column = self.scrolling()
        area.setFixedWidth(310)
        for panel in (film, self.voices, self.take_out, other):
            column.addWidget(panel)
        column.addStretch(1)
        whole = QHBoxLayout()
        whole.setSpacing(16)
        whole.addLayout(left, 1)
        whole.addWidget(area)
        self.outer.addLayout(whole, 1)

    @property
    def film(self):
        return self.app.store.film()

    def forget(self):
        """Another project was opened, or the film is about to be replaced."""
        for stage in (self.stage, self.app.pages["Shots"].stage):
            stage.put()
        self.strip.play_head(None)

    def speak_all(self):
        store = self.app.store
        folder, project, missing = store.place(), store.project, store.lines_without_voice()

        def work(tell):
            sarvam, casts = self.app.sarvam(), {}
            for number, line in enumerate(missing, 1):
                tell(self.app.progress, f"Making voice {number} of {len(missing)}")
                tell(lambda pair: store.add_take(*pair) and self.app.refresh(), (line, make_take(sarvam, folder, project, line, casts)))

        self.app.run("Making the voices", work, self.after_voices)

    def after_voices(self, _):
        self.app.refresh()
        self.app.say("All voices are made. You can listen to them on the Shots screen.")

    def render_film(self, mode):
        self.forget()  # Windows cannot replace a file that is being played
        self.app.start_render(mode, None, "Blender is starting", lambda: self.show_film(mode), self.show_progress)
        if self.app.worker.busy:
            self.stage.put(text="Blender is starting. The pictures appear here as they are drawn.")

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
        shot = shots[event["shot"]]
        newest = self.app.store.job_folder / job["output"] / job["mode"] / f"{shot['id']}-{shot['key'][:10]}" / f"{max(1, here):04}.png"
        newest, number = newest if newest.is_file() else None, order.index(shot["id"])
        self.strip.progress((before + here) / job["frames"], number, newest)
        self.stage.put(newest, f"Shot {number + 1} of {len(order)}", f"{100 * (before + here) // job['frames']}%")
        self.app.progress(f"Rendering shot {order.index(event['shot']) + 1} of {len(order)}")

    def show_film(self, mode):
        if not (self.app.store.job_folder / "out" / mode / "film.mp4").is_file():
            return self.app.fail("Blender finished, but the video file is missing.")
        self.app.show_page("Export")
        self.play()

    def play(self):
        self.stage.load(self.film, 0)
        self.player.play()

    def play_or_pause(self):
        if self.watch.isVisible():
            self.player.pause() if self.stage.playing else self.player.play()

    def show_playing(self):
        self.toggle.setText("Pause" if self.stage.playing else "Play")
        self.toggle.setIcon(QIcon(str(ICONS / ("pause.svg" if self.stage.playing else "play.svg"))))

    def go_to(self, number):
        if self.stage.film:
            self.player.setPosition(round(1000 * sum(c.seconds for c in self.strip.clips[:number])))

    def hideEvent(self, event):
        super().hideEvent(event)
        self.player.pause()

    def show_place(self, now):
        if not self.place.isSliderDown():
            with QSignalBlocker(self.place):
                self.place.setValue(now)
        self.time.setText(f"{clock(now)} / {clock(self.player.duration())}")
        if self.stage.film:
            self.strip.play_head(now / 1000)

    def save_film(self, mode="final"):
        source = self.app.store.film(mode)
        if not source:
            return self.app.fail(f"Render a {mode} first.")
        name = "".join(c for c in self.app.store.project["title"] if c.isalnum() or c in " -_").strip() or "film"
        target, _ = QFileDialog.getSaveFileName(self, f"Save {mode}", str(Path.home() / f"{name}-{mode}.mp4"), "Video (*.mp4)")
        if target:
            if any(p and p.resolve() == Path(target).resolve() for p in (self.app.store.film("preview"), self.app.store.film("final"))):
                return self.app.fail("Choose a destination outside the rendered films.")
            shutil.copyfile(source, target)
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
        self.make_voices.setVisible(bool(missing))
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
        self.storyboard.setEnabled(bool(project["shots"]) and not problems and not faceless and not self.app.worker.busy)
        for mode, control in (("final", self.save_final), ("preview", self.save_preview)):
            control.setEnabled(bool(self.app.store.film(mode)))
            control.setText(f"Save {mode} as…" if self.app.store.film_is_current(mode) else f"Save previous {mode}…")
        self.preview.setEnabled(ready)
        self.final.setEnabled(ready)
        busy, film, current = self.app.worker.busy, self.film, self.app.store.film_is_current()
        self.strip.setVisible(bool(project["shots"]))
        self.strip.put(clips(self.app.store), 0 if self.strip.currentRow() < 0 else None)
        self.watch.setVisible(film is not None and not busy)
        self.take_out.setVisible(film is not None and not busy)
        self.old.setVisible(film is not None and not current)
        if not busy:
            self.strip.progress(None)
            if film:
                self.state.setText(self.state.text() + f" Playing {film.parent.name}.")
                self.stage.load(film)
            else:
                picture = next((p for p in (self.app.store.picture(s["id"])[0] for s in project["shots"]) if p), None)
                self.stage.put(picture, "" if picture else "Your film appears here.")
