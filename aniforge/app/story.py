"""Director review. Only episode approval commits accepted events to series history."""
from PySide6.QtWidgets import QDialog, QLineEdit, QListWidget, QVBoxLayout

from ..sarvam import director
from ..shared import continuity
from .ui import button, combo, label, row


class Story(QDialog):
    def __init__(self, page):
        super().__init__(page)
        self.app = page.app
        self.store = page.app.store
        self.shot = page.shot
        self.setWindowTitle("Story continuity")
        self.resize(790, 540)
        layout = QVBoxLayout(self)
        project = self.store.project
        self.when = continuity.time_of(project, self.shot)
        self.actor = combo([(a["id"], a["name"]) for a in project["characters"]], self.refresh)
        self.known, self.pending = QListWidget(), QListWidget()
        layout.addWidget(row(label(f"Perspective at story time {self.when:g}"), self.actor, stretch=self.actor))
        layout.addWidget(self.known)
        self.kind = combo([(k, k.title()) for k in continuity.KINDS])
        self.topic = QLineEdit()
        self.topic.setPlaceholderText("Topic, e.g. culprit")
        self.value = QLineEdit()
        self.value.setPlaceholderText("What changes for this actor?")
        layout.addWidget(row(self.kind, self.topic, self.value, button("Propose", self.propose), stretch=self.value))
        layout.addWidget(label("For appearance, enter “left eye patch”, “right eye patch” or “both eyes visible”. Use a matching topic to correct a belief.", "soft"))
        layout.addWidget(row(label("Episode suggestions"), button("Ask AI to track events · uses credits", self.track)))
        layout.addWidget(self.pending)
        layout.addWidget(label("Accepted events enter history when you approve the episode in File. Rewriting the scene withdraws suggestions.", "soft"))
        layout.addWidget(row(button("Accept selected", lambda: self.review(True)),
                             button("Reject selected", lambda: self.review(False)), button("Done", self.accept)))
        self.refresh()

    def refresh(self):
        project = self.store.project
        self.known.clear()
        for e in continuity.knowledge(project, self.actor.currentData(), self.when, draft=True):
            self.known.addItem(f"{e['time']:g} · {e['kind']} · {e['topic']} — {e['value']}")
        self.pending.clear()
        for p in project.get("proposals", []):
            e = p["event"]
            state = "Accepted" if p["accepted"] else "Review change" if continuity.conflicts(project, e) else "Suggested"
            self.pending.addItem(f"{state} · {e['time']:g} · {e['actor']} · {e['kind']} · {e['topic']} — {e['value']}")
        self.pending.setCurrentRow(0)

    def propose(self):
        event = dict(actor=self.actor.currentData(), time=self.when, kind=self.kind.currentData(),
                     topic=self.topic.text().strip(), value=self.value.text().strip())
        try:
            self.store.apply(continuity.propose(self.store.project, [event]))
        except ValueError as error:
            return self.app.fail(error)
        self.refresh()

    def review(self, accept):
        index = self.pending.currentRow()
        if index >= 0:
            project = self.store.project
            self.store.apply(continuity.review(project, project["proposals"][index], accept))
            self.refresh()

    def track(self):
        original = self.store.project
        self.accept()

        def done(updated):
            if self.store.project is not original:
                return self.app.say("Scenes changed. Suggestions discarded.")
            self.store.apply(updated)
            self.app.refresh()
            self.app.say("Review episode suggestions in Story continuity.")

        self.app.run("Tracking events", lambda tell: director.track_events(self.app.sarvam(), original), done)
