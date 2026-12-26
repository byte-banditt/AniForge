"""Local interview and two review gates on the Idea page."""
import json
import sqlite3
from copy import deepcopy

import numpy as np

from PySide6.QtCore import Qt, QUrl, QSize
from PySide6.QtGui import QDesktopServices, QIcon, QImage, QPixmap
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QInputDialog, QHBoxLayout, QListWidget, QListWidgetItem,
                               QMessageBox, QPlainTextEdit, QSlider, QSpinBox, QVBoxLayout, QWidget)

from ..shared.formats import CATALOGUE
from .direction import RENDER_VERSION, QUESTIONS, answer, continuity_notes, design_review, manual_reference, question, retime, timeline
from .scene import Theatre
from .review import VIEWS, read
from .ui import button, label, row


def difference(before, after):
    """Compare the unscaled RGB buffers. Ignore alpha and count each pixel once."""
    if before.isNull() or after.isNull() or before.size() != after.size():
        raise ValueError("Matched views need two readable images of the same size.")
    def rgb(image):
        image = image.convertToFormat(QImage.Format.Format_RGBA8888)
        return np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.width(), 4)[:,:,:3].astype(np.int16)
    delta = np.abs(rgb(after)-rgb(before)).astype(np.uint8)
    changed = int(np.count_nonzero(delta.max(axis=2) >= 8))
    diff = QImage(delta.data, after.width(), after.height(), delta.strides[0], QImage.Format.Format_RGB888).copy()
    return diff, changed


class DirectorDialog(QDialog):
    def __init__(self, app, review):
        super().__init__(app)
        self.app, self.review = app, review
        self.busy = False
        self.setWindowTitle("Local director")
        self.resize(1080, 740)
        self.box = QVBoxLayout(self)
        self.heading = label("", "heading")
        self.info = label("")
        self.box.addWidget(self.heading)
        self.box.addWidget(self.info)
        self.body = QWidget()
        self.box.addWidget(self.body, 1)
        self.player = None
        self.stop = button("Stop Blender", app.worker.stop)
        self.box.addWidget(self.stop)
        self.refresh()

    def reject(self):
        if not self.busy:
            if self.player:
                self.player.stop()
            super().reject()

    def action(self, text, callback, main=False):
        def run():
            try:
                callback()
            except (ValueError, KeyError, IndexError, TypeError, AttributeError, RuntimeError, OSError, sqlite3.Error) as error:
                QMessageBox.warning(self, "Check this draft", str(error))
        control = button(text, run, main)
        control.setAutoDefault(False)
        return control

    def refresh(self):
        self.busy = False
        self.stop.hide()
        if self.player:
            self.player.positionChanged.disconnect(self.position)
            self.player.stop()
            self.player = None
        old = self.body
        self.body = QWidget()
        self.box.replaceWidget(old,self.body)
        old.hide()
        old.deleteLater()
        content = QVBoxLayout(self.body)
        data = self.review.data
        self.info.setText("Saved locally. Close to pause. Plan and cut approvals never authorize spending or permanent changes.")
        if "plan" not in data:
            self.interview(content)
        elif "board" not in data:
            self.plan(content)
        elif data["board"].get("renderer") != RENDER_VERSION:
            self.plan(content)
            self.info.setText("Character rendering changed. Review the plan and rebuild boards. Your previous film stays available.")
        else:
            self.cut(content)
        if "last_final" in data:
            content.addWidget(self.action("Open saved film", lambda: self.open_file(self.review.media(data["last_final"],True))))

    def open_file(self,path):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def story_view(self, text):
        if len(text) <= 220 and text.count("\n") < 3:
            return label(text)
        view = QPlainTextEdit()
        view.setAccessibleName("Story")
        view.setReadOnly(True)
        view.setPlainText(text)
        view.setMaximumHeight(100)
        return view

    def interview(self, content):
        current = self.review.data["interview"]
        key = question(current)
        self.heading.setText("Director interview")
        content.addWidget(self.story_view(current["prompt"]))
        content.addWidget(label("  ·  ".join(f"{k} → {v or 'delegated'}" for k,v in
                                            {**current["inferred"], **current["answers"]}.items()),"soft"))
        if current["answers"] or current["inferred"]:
            content.addWidget(self.action("Change an answer",self.change_answer))
        content.addStretch()
        if key:
            text, options = QUESTIONS[key]
            content.addWidget(label(text, "heading"))
            response = QComboBox()
            response.setEditable(True)
            response.setAccessibleName(text)
            response.addItems(options)
            content.addWidget(response)
            content.addWidget(row(self.action("Use answer",lambda: self.reply(key,response.currentText()),True),
                                  self.action("Choose for me",lambda: self.reply(key,""))))
        content.addWidget(self.action("Delegate remaining choices and review plan" if key else "Review plan",
                                      lambda: self.reply(None,"")))
        content.addStretch()

    def change_answer(self):
        data = deepcopy(self.review.data["interview"])
        choices = {**data["inferred"], **data["answers"]}
        key, ok = QInputDialog.getItem(self,"Review answers","Choice",list(QUESTIONS),0,False)
        if not ok:
            return
        value, ok = QInputDialog.getText(self,"Review answers",QUESTIONS[key][0],text=choices.get(key,""))
        if not ok or choices.get(key) == value.strip():
            return
        if choices.get(key) and QMessageBox.question(self,"Replace answer?",f"Replace {choices[key]!r} with {value!r}?") != QMessageBox.StandardButton.Yes:
            return
        answer(data,key,value,replace=True)
        data["delegated"] = False
        self.review.save_interview(data)
        self.refresh()

    def reply(self,key,value):
        data = deepcopy(self.review.data["interview"])
        if key:
            answer(data,key,value)
        else:
            data["delegated"] = True
        self.review.save_interview(data)
        if not question(data):
            try:
                self.review.prepare()
            except ValueError:
                self.refresh()
                raise
        self.refresh()

    def editor(self, content, data):
        self.edit = QPlainTextEdit()
        self.edit.setAccessibleName("Editable direction JSON")
        self.edit.setPlainText(json.dumps(data,ensure_ascii=False,indent=2))
        content.addWidget(self.edit,1)

    def plan(self, content):
        data = self.review.data
        plan = data["plan"]
        seconds = sum(s["frames"] for s in plan["shots"])/24
        self.heading.setText(f"1  Production plan   ·   {seconds:.2f} s   ·   {plan['style']}")
        content.addWidget(self.story_view(plan["story"]))
        content.addWidget(label("Cast   " + "   /   ".join(f"{c['name']} ({c['language']})" for c in plan["cast"])))
        content.addWidget(label("Sets   " + "   /   ".join(p["set"]["name"] for p in plan["places"].values())))
        issues = design_review(plan["cast"])
        if issues:
            report = QPlainTextEdit()
            report.setAccessibleName("Design checks")
            report.setReadOnly(True)
            report.setMaximumHeight(90)
            report.setPlainText("\n".join(issues))
            content.addWidget(report)
            unresolved = any("hinge sweep" not in issue for issue in issues)
            if unresolved and data["interview"].get("manual") and data["review_by"] == "Creator":
                self.busy = True
                self.body.setEnabled(False)
                def finish(note):
                    report.appendPlainText(note)
                    self.body.setEnabled(True)
                    self.busy = False
                if not self.app.run("Checking Blender Manual",lambda tell: manual_reference(),finish,
                                    lambda:finish("Reference unavailable.")):
                    finish("Reference unavailable.")
        summary = QListWidget()
        summary.setAccessibleName("Proposed shots")
        summary.setMaximumHeight(112)
        for s in plan["shots"]:
            summary.addItem(f"{s['id']}   {s['frames']} frames   {s['camera']}   ·   {s['beat']}")
        content.addWidget(summary)
        content.addWidget(label("Save changes before approving. Local applies to one shot. Events are proposed until separately approved. Check the inferred designs and missing details.", "soft"))
        self.editor(content,plan)
        cast = QComboBox()
        cast.setAccessibleName("Actor to inspect")
        cast.addItems([c["name"] for c in plan["cast"]])
        content.addWidget(row(cast, self.action("Inspect actor and compare revisions",lambda:self.inspect(cast.currentIndex()))))
        def commit(mode):
            result = json.loads(self.edit.toPlainText())
            if not isinstance(result,dict) or not all(k in result for k in plan):
                raise ValueError("Keep the plan fields.")
            from .direction import compile_cut
            compile_cut(result,data["past"])
            if result != plan:
                self.review.revise(result)
                self.refresh()
                return
            if mode == "history":
                events = json.dumps(result["events"],indent=2,ensure_ascii=False)
                if QMessageBox.question(self,"Approve permanent world changes?",events) == QMessageBox.StandardButton.Yes:
                    self.review.record()
            elif mode == "approve":
                unresolved = [issue for issue in issues if "hinge sweep" not in issue]
                if unresolved and QMessageBox.question(self,"Review differences","\n".join(unresolved) + "\nBuild boards with these limitations?") != QMessageBox.StandardButton.Yes:
                    return
                self.review.approve_plan()
                self.render()
                return
            self.refresh()
        def restart():
            if QMessageBox.question(self,"Revise interview?","Return to your answers? New answers replace the working plan. Saved movies stay available.") == QMessageBox.StandardButton.Yes:
                self.change_answer()
        content.addWidget(row(self.action("Revisit answers",restart),self.action("Save revision",lambda: commit("save")),
                              self.action("Review permanent events",lambda: commit("history")),
                              self.action("Approve plan and build boards",lambda: commit("approve"),True)))

    def inspect(self, index):
        draft = json.loads(self.edit.toPlainText())
        if draft["cast"][index]["id"] != self.review.data["plan"]["cast"][index]["id"]:
            raise ValueError("Save the new cast order before comparing.")
        blender = self.app.blender()
        self.busy = True
        self.body.setEnabled(False)
        self.stop.show()
        self.info.setText("Building local A-pose and matched face views. Your plan stays in the editor.")
        def restore():
            self.busy = False
            self.body.setEnabled(True)
            self.stop.hide()
            self.info.setText("Fittings are local previews. Save your edits before approval.")
        def done(result):
            restore()
            self.show_fitting(*result)
        if not self.app.run("Inspect actor",lambda tell:self.review.inspect_actor(blender,draft,index),
                            done,restore,blender.stop):
            restore()

    def show_fitting(self, folder, others):
        dialog = QDialog(self)
        dialog.setWindowTitle("Actor fitting")
        layout = QVBoxLayout(dialog)
        view, previous = QComboBox(), QComboBox()
        view.setAccessibleName("Fixed view")
        previous.setAccessibleName("Compare with revision")
        view.addItems(["Front","Right","Back","Left","Three-quarter","Face","Turn 45°","Profile 80°"])
        previous.addItems([p.name[:10] for p in others] or ["First fitting"])
        previous.setEnabled(bool(others))
        layout.addWidget(row(view,label("Compare with"),previous,self.action("Open files",lambda:self.open_file(folder))))
        pictures = [label("") for _ in range(3 if others else 1)]
        layout.addWidget(row(*pictures))
        note = label("")
        layout.addWidget(note)
        def display():
            file = VIEWS[view.currentIndex()]+".png"
            current = QImage(str(folder/file))
            images = [current]
            message = "Current fitting "+folder.name[:10]+". Edit the cast and inspect again to compare."
            if others:
                prior = QImage(str(others[previous.currentIndex()]/file))
                try:
                    diff, count = difference(prior,current)
                except ValueError as error:
                    note.setText(str(error))
                    for picture in pictures:
                        picture.clear()
                    return
                images = [prior,current,diff]
                message = f"Previous  ·  Current {folder.name[:10]}  ·  Absolute difference. {count:,} pixels changed by ≥8/255 in any RGB channel."
            for picture,image in zip(pictures,images):
                size = min(600,(self.screen().availableGeometry().width()-130)//len(pictures))
                picture.setPixmap(QPixmap.fromImage(image).scaledToWidth(size,Qt.TransformationMode.SmoothTransformation))
            note.setText(message)
        view.currentIndexChanged.connect(display)
        previous.currentIndexChanged.connect(display)
        display()
        dialog.exec()

    def render(self, final=False, proposal=None):
        blender = self.app.blender()
        self.busy = True
        self.body.setEnabled(False)
        self.stop.show()
        self.info.setText("Rendering locally. Completed frames are kept if you stop.")
        def task(tell):
            def report(event):
                if event["event"]=="shot":
                    tell(self.info.setText, f"{event['shot']}  ·  {event['frame']} / {event['frames']} frames")
            return self.review.render(blender,final,proposal,report)
        def failed():
            self.busy = False
            self.body.setEnabled(True)
            self.stop.hide()
            self.info.setText("Render stopped. Check the main window for details. The previous cut is safe.")
        if not self.app.run("Local director",task,lambda path:self.refresh(),failed,blender.stop):
            failed()

    def position(self,ms):
        if not self.scrub.isSliderDown():
            self.scrub.setValue(round(ms*24/1000))
        self.clock.setText(f"{self.scrub.value()} / {self.scrub.maximum()}")

    def cut(self,content):
        review, data = self.review,self.review.data
        pending = data.get("proposal")
        view = pending or data
        plan,proof = view["plan"], view["board"]
        self.heading.setText(f"2  Board and animatic   ·   {proof['frames']} frames   ·   {proof['frames']/24:.3f} s   ·   24 fps")
        if pending:
            affected = pending["affected"]
            summary = ", ".join(affected) if len(affected) <= 8 else f"{len(affected)} shots · see Check continuity"
            self.info.setText(f"Before {data['board']['frames']} frames → after {proof['frames']}. Affected: {summary}")
        def compare():
            old = continuity_notes(data["plan"], data["past"])
            new = continuity_notes(plan, data["past"])
            text = "\n".join(old)
            if pending:
                text = "Affected shots: " + ", ".join(affected) + "\n\n" + text + "\n\nProposed cut\n" + "\n".join(new)
            dialog = QDialog(self)
            dialog.setWindowTitle("Timing and continuity")
            dialog.resize(820, 480)
            layout = QVBoxLayout(dialog)
            notes = QPlainTextEdit()
            notes.setAccessibleName("Timing and continuity")
            notes.setReadOnly(True)
            notes.setPlainText(text)
            layout.addWidget(notes)
            layout.addWidget(self.action("Close", dialog.accept))
            dialog.exec()

        split = QHBoxLayout()
        content.addLayout(split,1)
        panels = QListWidget()
        panels.setAccessibleName("Storyboard shots")
        panels.setIconSize(QSize(152,86))
        panels.setMinimumWidth(375)
        split.addWidget(panels,2)
        right = QVBoxLayout()
        split.addLayout(right,3)
        video = Theatre(sound=False)
        video.setMinimumSize(320,180)
        right.addWidget(video,2)
        self.player = video.player
        self.player.errorOccurred.connect(lambda code, msg: self.info.setText(msg))
        self.scrub = QSlider(Qt.Orientation.Horizontal)
        self.scrub.setAccessibleName("Frame")
        self.player.positionChanged.connect(self.position)
        self.clock = label("0", "soft")
        def seek(frame):
            self.player.setPosition(round(frame*1000/24))
        self.scrub.sliderMoved.connect(seek)
        self.scrub.actionTriggered.connect(lambda _: seek(self.scrub.sliderPosition()))
        right.addWidget(row(self.scrub,self.clock,stretch=self.scrub))
        def show(record):
            video.load(review.media(record), 0)
            self.scrub.setRange(0,record["frames"]-1)
            self.player.play()
        playback = [self.action("Play / pause",lambda:self.player.pause() if self.player.isPlaying() else self.player.play())]
        if pending:
            playback.extend([self.action("Before",lambda:show(data["board"])),self.action("After",lambda:show(proof))])
        right.addWidget(row(*playback))
        show(proof)
        entries = list(timeline(plan["shots"]))
        for folder,(start,end,s) in zip(proof["shots"],entries):
            if "/" in folder or "\\" in folder or ":" in folder or ".." in folder:
                raise ValueError("Unsafe storyboard folder.")
            pic = review.root/"job"/"out"/"preview"/folder/f"{s['frames']//2+1:04d}.png"
            line = s["dialogue"] or s["beat"]
            panels.addItem(QListWidgetItem(QIcon(str(pic)), f"{s['id']}   {start}–{end-1}   {s['camera']}\n{s['performance']} · {line}"))
        panels.setWordWrap(True)
        frames, camera = QSpinBox(), QComboBox()
        frames.setRange(24,192)
        frames.setSuffix(" frames")
        frames.setAccessibleName("Shot duration")
        camera.addItems(list(CATALOGUE["cameras"]))
        camera.setAccessibleName("Camera")
        balance = QCheckBox("Keep total length")
        balance.setChecked(bool(plan["limit"]))
        right.addWidget(row(frames,camera,balance))
        self.editor(right,{})
        def select(index):
            start,end,s = entries[index]
            frames.setValue(s["frames"])
            camera.setCurrentText(s["camera"])
            self.edit.setPlainText(json.dumps({k:v for k,v in s.items() if k not in ("frames","camera")},ensure_ascii=False,indent=2))
            seek(start)
        def checks():
            index = panels.currentRow()
            path = review.root/"job"/"out"/"preview"/proof["shots"][index]/"checks.json"
            if not path.is_file():
                raise ValueError("Revise the plan and rebuild the boards for geometry checks.")
            report = read(path)
            text = ["Projected iris widths in board pixels before occlusion. Hand distances are in millimetres."]
            names = {c["id"]:c["name"] for c in plan["cast"]}
            for entry in report.get("projected",[]):
                text.append(f"Frame {entry['frame']} · {names[entry['actor']]} · iris {entry['iris_px']}")
            for entry in report["contact"]:
                if "overlap_faces" in entry:
                    problem = "Overlap" if entry["overlap_faces"] else "Clear"
                    text.append(f"Frame {entry['frame']} · {problem} · nearest hand vertex to {entry['target']} {entry['nearest_mm']} mm")
                else:
                    text.append(str(entry))
            dialog = QDialog(self)
            dialog.setWindowTitle("Geometry checks · "+entries[index][2]["id"])
            notes = QPlainTextEdit()
            notes.setReadOnly(True)
            notes.setPlainText("\n".join(text))
            QVBoxLayout(dialog).addWidget(notes)
            dialog.resize(650,460)
            dialog.exec()
        def edited():
            for button in controls[2:]:
                button.setEnabled(False)
            self.info.setText("Preview edits before approval. Select another shot to discard unpreviewed changes.")
        def load(index):
            if index < 0:
                return
            select(index)
            for button in controls[2:]:
                button.setEnabled(True)
        panels.currentRowChanged.connect(load)
        def preview():
            candidate = retime(plan,panels.currentRow(),frames.value(),balance.isChecked())
            candidate["shots"][panels.currentRow()] = dict(json.loads(self.edit.toPlainText()),frames=frames.value(),camera=camera.currentText())
            self.player.stop()
            self.render(proposal=candidate)
        def confirm(ok):
            review.confirm(ok)
            self.refresh()
        controls = [self.action("Preview edit",preview), self.action("Check continuity",compare)]
        if pending:
            controls += [self.action("Discard changes",lambda:confirm(False)),self.action("Apply together",lambda:confirm(True),True)]
        else:
            def back():
                review.revise(plan)
                self.refresh()
            def save_assets():
                if QMessageBox.question(self,"Private library","Save all current cast and sets as a new reusable version?") == QMessageBox.StandardButton.Yes:
                    review.record(assets=True)
                    self.info.setText("Saved in this series' private library.")
            def approve():
                review.approve_cut()
                self.refresh()
            def reapprove():
                review.approve_plan()
                self.refresh()
            controls += [self.action("Revise plan",back),self.action("Approve assets for reuse",save_assets)]
            if not review.plan_approved():
                controls.append(self.action("Approve revised plan",reapprove,True))
            elif data.get("cut_ok"):
                controls.append(self.action("Produce 1080p",lambda:self.render(True),True))
            else:
                controls.append(self.action("Approve board and animatic",approve,True))
        content.addWidget(row(*controls))
        panels.setCurrentRow(0)
        frames.valueChanged.connect(edited)
        camera.currentIndexChanged.connect(edited)
        self.edit.textChanged.connect(edited)
        def next_episode():
            prompt, ok = QInputDialog.getMultiLineText(self,"Next episode","Describe the next scene. Only approved reusable assets and world changes carry over.")
            if ok and prompt.strip():
                store = review.sequel(prompt.strip())
                self.reject()
                self.app.open_store(lambda:store)
        bottom = [self.action("Geometry checks",checks),self.action("Open cuts and editable takes",lambda:self.open_file(review.root))]
        if data.get("cut_ok") and not pending:
            bottom.append(self.action("Start next episode",next_episode))
        content.addWidget(row(*bottom))
