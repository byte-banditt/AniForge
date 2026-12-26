"""Drives the real window without a screen. Sarvam and Blender are stand-ins, and nothing is spent."""

import json
import os
import stat
import sys
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox, QScrollArea  # noqa: E402

from aniforge import config  # noqa: E402
from aniforge.app import blender as launcher  # noqa: E402
from aniforge.app import recorder  # noqa: E402
from aniforge.app.scene import ART  # noqa: E402
from aniforge.app.store import Store  # noqa: E402
from aniforge.app.ui import choose  # noqa: E402
from aniforge.app.window import SAMPLES, Window  # noqa: E402
from aniforge.sarvam import designer, director  # noqa: E402
from aniforge.sarvam.voices import Flash  # noqa: E402
from aniforge.shared import design, formats  # noqa: E402

from test_app_logic import vrm_file  # noqa: E402

WAV = (SAMPLES / "sample_project/audio/line_04_test_tone.wav").read_bytes()


class FakeSarvam:
    voice = Flash()

    def write(self, messages, name, schema, max_tokens):
        assert name == "cast"
        return {"speaker": "1", "pitch": -.05, "pace": .92}

    def speak(self, text, language, speaker, direction, sound, strength, path, purpose, performance=None):
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(WAV)
        return {"model": self.voice.name, "speaker": speaker, "seconds": 1.9, "settings": {}}

    def listen(self, path, language="unknown", purpose="app"):
        return "तो देखिए मैंने क्या सीखा", language


@pytest.fixture(scope="session")
def qt():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(qt, tmp_path, monkeypatch):
    (tmp_path / "private").mkdir()
    for name in ("LOCAL", "ENV_FILE", "SETTINGS_FILE", "LEDGER_FILE", "PREVIEW_FILE"):
        monkeypatch.setattr(config, name, tmp_path / "private" / name.lower())
    monkeypatch.delenv(config.KEY_NAME, raising=False)
    made = Window(Store.copy_of(SAMPLES / "sample_project", tmp_path / "home"), tmp_path / "home")
    made.failures = []
    monkeypatch.setattr(made, "fail", lambda error: made.failures.append(str(error)))
    made._sarvam = FakeSarvam()
    config.save_settings(blender=str(tmp_path / "no blender"))  # only one test draws for real
    made.show()
    yield made
    made.close()


def wait(qt, window, seconds=20):
    end = time.time() + seconds
    while window.worker.busy and time.time() < end:
        qt.processEvents()
        time.sleep(0.005)
    assert not window.worker.busy
    qt.processEvents()


def shots(window, shot_id):
    window.show_page("Shots")
    page = window.pages["Shots"]
    page.list.setCurrentRow([s["id"] for s in window.store.project["shots"]].index(shot_id))
    return page


def test_every_screen_opens_with_and_without_a_project(qt, window):
    for _ in range(2):
        for name in window.pages:
            window.show_page(name)
            qt.processEvents()
        window.new_project()
    assert window.failures == [] and window.store.folder is None  # looking around creates no files


def test_whisper_to_shout_changes_voice_face_and_camera_of_one_shot(qt, window):
    before = {s["id"]: s["key"] for s in window.store.build("final")["shots"]}
    page = shots(window, "shot_03")
    choose(page.direction, "shout")
    page.push_direction()
    shot, line = window.store.shot("shot_03"), window.store.line("line_02")
    assert (line["direction"], line["take"], shot["camera"]) == ("shout", None, "snap_zoom") and "shake_strong" in shot["effects"]
    page.retake()
    wait(qt, window)
    assert window.failures == [] and window.store.line("line_02")["take"] and page.takes.count() == 1
    after = {s["id"]: s["key"] for s in window.store.build("final")["shots"]}
    assert [s for s in before if before[s] != after[s]] == ["shot_03"]
    window.undo_action.trigger()
    window.undo_action.trigger()
    assert {s["id"]: s["key"] for s in window.store.build("final")["shots"]} == before


def test_editing_the_picture(qt, window):
    page = shots(window, "shot_08")
    page.seconds.setValue(4)
    page.effects["dust"].click()
    page.add_action()
    page.change_action(1, who="rudra", move="punch_heavy")
    page.move_action(1, 1.5)
    shot = window.store.shot("shot_08")
    assert shot["seconds"] == 4 and "dust" in shot["effects"] and shot["actions"][1] == {"who": "rudra", "move": "punch_heavy", "start": 1.5, "target": "tara"}
    assert window.store.problems() == [] and page.line_panel.isHidden()
    page.move_action(1, 7)
    assert "start must be" in page.problems.text() and not page.problems.isHidden()
    page.remove_action(1)
    assert page.problems.isHidden()


def test_too_long_speech_offers_a_longer_shot(qt, window):
    page = shots(window, "shot_05")
    page.seconds.setValue(1.5)
    assert not page.lengthen.isHidden() and "too short" in page.problems.text()
    page.make_longer()
    assert page.lengthen.isHidden() and window.store.problems() == []


def test_added_and_deleted_shots(qt, window):
    page = shots(window, "shot_03")
    page.add_shot()
    assert [s["id"] for s in window.store.project["shots"]] == ["shot_03", "shot_01", "shot_05", "shot_08"] and page.selected == "shot_01"
    assert window.store.problems() == []
    shots(window, "shot_05").delete_shot()
    assert window.store.line("line_04") is None and window.store.problems() == []


def test_proposed_change_waits_for_approval(qt, window, monkeypatch):
    page, project = shots(window, "shot_03"), window.store.project
    edit = {"summary": "Louder", "shot": {**formats.full_shot(window.store.shot("shot_03")), "strength": 1.0},
            "new_line": {"direction": "shout", "sound": None, "meaning": "m", "text": "नहीं!"}}
    monkeypatch.setattr(director, "propose_edit", lambda *a: edit)
    answers = iter([False, True])
    monkeypatch.setattr(page, "approve", lambda *a: next(answers))
    page.wish.setText("louder")
    page.ask()
    wait(qt, window)
    assert window.store.project is project
    page.ask()
    wait(qt, window)
    assert window.store.line("line_02")["text"] == "नहीं!" and window.store.shot("shot_03")["strength"] == 1.0


def test_idea_to_script(qt, window, monkeypatch):
    film = json.loads((SAMPLES / "last_gate/project.json").read_text(encoding="utf-8"))
    script = {k: film[k] for k in ("title", "characters", "lines", "shots")} | {"style": "retro"}
    monkeypatch.setattr(director, "write_script", lambda *a, **kw: script)
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.Yes)
    window.show_page("Idea")
    page = window.pages["Idea"]
    page.length.setValue(45)
    page.heard("एक लड़ाई")
    page.start()
    wait(qt, window)
    assert window.store.project["title"] == "The Last Gate" and window.store.problems() == [] and "एक लड़ाई" in window.store.project["idea"]
    assert window.store.project["characters"][0]["source"]  # Tara keeps the look she already had
    assert window.store.project["style"] == "retro" and page.style.value() == "retro"
    page.style.cards["pastel"].click()
    assert window.store.project["style"] == "pastel" and window.store.problems() == []

    def fails(*a, **kw):
        raise director.PlanError(["Give each character a different name."], {k: script[k] for k in ("title", "characters", "lines")})
    monkeypatch.setattr(director, "write_script", fails)
    page.start()
    wait(qt, window)
    assert "could not turn this idea into a script" in str(window.failures[-1]) and window.store.project["shots"] == film["shots"]


@pytest.mark.skipif(sys.platform == "win32", reason="the stand-in for Blender is a shell script")
def test_missing_voices_then_a_video(qt, window, monkeypatch, tmp_path):
    window.store.apply({**window.store.project, "lines": [{**l, "take": None} for l in window.store.project["lines"]]})
    window.show_page("Export")
    page = window.pages["Export"]
    assert not page.preview.isEnabled()
    page.speak_all()
    wait(qt, window)
    assert window.store.lines_without_voice() == [] and page.preview.isEnabled()

    fake = tmp_path / "blender"
    (tmp_path / "fake.py").write_text("""
import json, sys
from pathlib import Path
folder = Path(sys.argv[-1]); job = json.loads((folder / "job.json").read_text(encoding="utf-8"))
print("noise from Blender")
for shot in job["shots"]:
    place = folder / "out" / job["mode"] / f"{shot['id']}-{shot['key'][:10]}"
    place.mkdir(parents=True); (place / "done.json").write_text("{}")
    print("ANIFORGE " + json.dumps({"event": "shot_done", "shot": shot["id"], "reused": False}), flush=True)
(folder / "out" / job["mode"] / "film.mp4").write_bytes(b"x")
""")
    fake.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{tmp_path}/fake.py" "$@"\n')
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    config.save_settings(blender=str(fake))
    monkeypatch.setattr(launcher.Blender.__init__, "__defaults__", (fake,))
    page.render_film("preview")
    wait(qt, window)
    assert window.failures == [] and page.film.is_file() and window.store.film_is_current()
    assert window.message.text() == "" and not window.bar.isVisible()  # not "Rendering shot 3 of 3" for ever
    assert window.next_step().name == "watch" and not page.watch.isHidden() and page.old.isHidden()
    assert Store(window.store.folder).film_is_current()  # also after the app was closed
    window.store.apply({**window.store.project, "style": "manga"})
    window.refresh()
    assert window.next_step().name == "preview" and not page.old.isHidden()


def test_without_the_renderer_the_reason_is_shown(qt, window, monkeypatch, tmp_path):
    monkeypatch.setattr(launcher.Blender.__init__, "__defaults__", (tmp_path / "gone.py",))
    (tmp_path / "blender").write_text("")
    config.save_settings(blender=str(tmp_path / "blender"))
    window.show_page("Export")
    window.pages["Export"].render_film("preview")
    wait(qt, window)
    assert "missing from this copy" in window.failures[0]


@pytest.mark.blender
@pytest.mark.skipif(not os.path.isfile(config.settings()["blender"]), reason="Blender is not installed")
def test_the_real_renderer_from_the_real_window(qt, window, monkeypatch):
    config.save_settings(blender=config.DEFAULT_BLENDER.get(sys.platform, "blender"))
    opened = []
    monkeypatch.setattr("aniforge.app.export.QDesktopServices.openUrl", lambda url: opened.append(url.toLocalFile()))
    page = shots(window, "shot_08")
    page.stills(["shot_08"])
    wait(qt, window, 40)
    assert not page.stage.picture.isNull() and page.stage.text == "" and window.store.picture("shot_08")[1] and page.draw_one.isHidden()
    window.show_page("Characters")
    card = window.pages["Characters"].cards["tara"]
    card.draw()
    wait(qt, window, 40)
    assert window.failures == []
    assert len(list(window.store.job_folder.glob("out/still/shot_08-*.png"))) == 1 and card.picture_path().is_file()
    window.pages["Export"].save_job()
    index = json.loads((window.store.job_folder / "captions/index.json").read_text(encoding="utf-8"))
    assert opened and index["resolution"] == [1920, 1080] and index["shot_05"]["text"] == "तो देखिए, मैंने क्या सीखा!"


def test_only_languages_with_a_voice_are_offered(qt, window, monkeypatch):
    """An English character was offered, but had no voice, so the film could not be finished."""
    monkeypatch.setitem(window.voice_model().voices, "ml-IN", [])  # which languages have voices depends on the version of sarvamai
    window.refresh()
    offered = dict(window.languages())
    assert "en-IN" in offered and "ml-IN" not in offered
    idea = window.pages["Idea"]
    for box in (idea.first, idea.second):
        assert {box.itemData(n) for n in range(box.count())} - {""} == set(offered)
    idea.second.setCurrentIndex(idea.second.findData("en-IN"))
    window.refresh()
    assert (idea.first.currentData(), idea.second.currentData()) == ("hi-IN", "en-IN")

    window.show_page("Characters")
    card = window.pages["Characters"].cards["tara"]
    for language in offered:
        card.change(language=language)
        assert card.language.currentData() == language and window.voice.voices[language] and "director" in card.casting.text()
    card.change(language="en-IN")
    card.voice.setText("Soft, slow and deliberate")
    card.direct_voice()
    assert card.character["voice_brief"] == "Soft, slow and deliberate"
    assert all(line.get("take") is None for line in window.store.project["lines"] if line["who"] == "tara")


def test_character_parts_and_import(qt, window, monkeypatch, tmp_path):
    window.show_page("Characters")
    card = window.pages["Characters"].cards["tara"]
    parts = {**window.store.project["characters"][0]["source"]["parts"], "hair_colour": "#112233"}
    monkeypatch.setattr(director, "choose_parts", lambda *a: {"parts": parts, "not_available": [{"asked": "wings", "nearest": "cape"}, {"asked": "sword", "nearest": "nothing"}]})
    card.description.setPlainText("wings")
    card.ask()
    wait(qt, window)
    assert card.character["source"]["parts"]["hair_colour"] == "#112233" and card.missing.text().endswith("wings (nearest: cape); sword")
    card.pieces["cape"].click()
    assert "cape" in card.character["source"]["parts"]["pieces"]

    good = {"VRMC_vrm": {"meta": {"name": "Mira"}, "humanoid": {"humanBones": {b: {} for b in __import__("aniforge.app.vrm", fromlist=["x"]).BONES}}}}
    model = vrm_file(tmp_path / "m.vrm", good)
    monkeypatch.setattr(QMessageBox, "exec", lambda self: QMessageBox.StandardButton.No)
    card.import_path(model)
    assert card.character["source"]["type"] == "maker"  # the licence was not confirmed
    monkeypatch.setattr(QMessageBox, "exec", lambda self: QMessageBox.StandardButton.Yes)
    card.import_path(model)
    assert card.character["source"]["type"] == "vrm" and window.store.problems() == [] and window.store.build("preview")
    card.import_path(tmp_path / "x.blend")
    assert "scripts" in window.failures[0]


def test_settings(qt, window):
    window.show_page("Settings")
    page = window.pages["Settings"]
    assert "No key yet" in page.key_state.text()
    page.key.setText("test-key")
    page.save_key()
    assert config.api_key() == "test-key" and page.key.text() == "" and "saved" in page.key_state.text()
    choose(page.voice, "preview")
    page.pick_voice()
    assert "preview.local.json" in window.failures[0] and page.voice.currentData() == "flash"


def test_one_task_at_a_time_and_errors_come_back(qt, window):
    def slow(tell):
        time.sleep(0.1)
        raise RuntimeError("no luck")
    assert window.run("Slow", slow, print) and not window.run("Second", slow, print)
    assert "Wait" in window.message.text()
    wait(qt, window)
    assert window.failures == ["no luck"]


def test_recording_checks(tmp_path):
    with pytest.raises(RuntimeError, match="too short"):
        recorder.save(b"\1\1" * 100, tmp_path / "a.wav")
    with pytest.raises(RuntimeError, match="microphone"):
        recorder.save(b"\0\0" * recorder.RATE, tmp_path / "a.wav")
    assert recorder.save(b"\0\x10" * recorder.RATE * 40, tmp_path / "a.wav").stat().st_size == recorder.MAX_SECONDS * recorder.RATE * 2 + 44


def test_change_location_without_replacing_the_cast(qt, window, monkeypatch):
    from test_direction import PLACE
    page = window.pages["Idea"]
    project = window.store.project
    monkeypatch.setattr(window._sarvam, "write", lambda *args: PLACE)
    page.location.show_text("Glass dunes")
    page.rebuild_location()
    wait(qt, window)
    assert window.store.project == {**project, "setting": PLACE}
    window.undo_action.trigger()
    assert window.store.project == project


def test_switch_to_direct_account_billing_then_enter_a_rate(qt, window):
    data = json.loads((config.ROOT / "preview.local.example.json").read_text(encoding="utf-8"))
    data.update(account_billing=True, credits_per_1000_characters=None)
    config.write_json(config.PREVIEW_FILE, data)
    window.show_page("Settings")
    page = window.pages["Settings"]
    choose(page.voice, "preview")
    page.pick_voice()
    assert window.voice.credits is None and "cannot include" in page.billing.text()
    page.rate.setText("4.2")
    page.save_price()
    assert window.voice.credits == 4.2 and not page.billing.text()
    choose(page.voice, "flash")
    page.pick_voice()
    assert isinstance(window.voice, Flash)


def test_the_red_button_leads_from_an_idea_to_the_voices(qt, window, monkeypatch):
    film = json.loads((SAMPLES / "last_gate/project.json").read_text(encoding="utf-8"))
    script = {"title": film["title"], "shots": film["shots"], "lines": [{**line, "take": None, "takes": []} for line in film["lines"]],
              "characters": [{**c, "description": "A guard", "source": None} for c in film["characters"]]}
    monkeypatch.setattr(director, "write_script", lambda *a, **kw: script)
    monkeypatch.setattr(designer, "design_character", lambda *a: {"design": design.blank(stance="person", like="human", covering="skin"), "not_available": []})
    window.new_project()
    window.do_next()
    assert "Describe the scene" in window.message.text() and not window.worker.busy  # nothing written yet
    window.pages["Idea"].text.show_text("A guard and her teacher")
    window.pages["Idea"].length.setValue(60)
    seen = []
    for _ in range(4):
        seen.append(window.next_step().name)
        assert window.next_button.isVisible() or seen[-1] == "settings"
        if seen[-1] == "settings":
            break
        window.next_button.click()
        wait(qt, window)
    assert window.store.problems() == []
    assert seen == ["script", "voices", "settings"] and window.failures == []  # Blender is missing here
    assert window.next_step().text.startswith("Blender") and window.store.lines_without_voice() == []
    assert window.store.folder.parent == window.home  # not the folder with the real films of this computer


def test_a_shot_that_is_too_short_is_said_in_words_and_fixed_by_the_button(qt, window):
    page = shots(window, "shot_05")
    page.seconds.setValue(1)
    page.list.setCurrentRow(0)
    window.show_page("Export")
    step = window.next_step()
    assert step.text.startswith("Shot 2 is too short for the line of Tara: it needs") and "shot_" not in window.pages["Export"].blocked.text()
    window.next_button.click()
    assert window.store.problems() == [] and page.selected == "shot_05" and window.stack.currentWidget() is page


def test_a_character_without_a_look_stops_the_video_with_a_reason(qt, window):
    window.store.change_character("tara", source=None)
    window.show_page("Export")
    page = window.pages["Export"]
    assert not page.preview.isEnabled() and "Tara has no look yet." in page.blocked.text() and window.next_step().name == "characters"


def test_a_voice_can_be_heard_and_is_made_once(qt, window):
    window.show_page("Characters")
    page, played = window.pages["Characters"], []
    page.play = played.append
    for _ in range(2):
        page.cards["tara"].listen()
        wait(qt, window)
    assert len(played) == 2 and played[0] == played[1] and played[0].is_file() and window.failures == []


def test_the_idea_of_one_film_never_lands_in_another(qt, window, tmp_path):
    films = []
    for idea in ("a storm", "a wedding"):
        store = Store.copy_of(SAMPLES / "sample_project", tmp_path / "home")
        store.apply({**store.project, "idea": idea})
        films.append(store.folder)
    window.open_store(lambda: Store(films[0]))
    window.show_page("Idea")
    window.show_page("Export")
    window.open_store(lambda: Store(films[1]))  # from another screen, so the Idea screen still shows the first film
    window.close()
    assert [Store(folder).project["idea"] for folder in films] == ["a storm", "a wedding"]
    window.show_page("Idea")
    page = window.pages["Idea"]
    page.text.setFocus()
    page.text.setPlainText("a wedding in the rain")
    window.open_store(lambda: Store(films[0]))  # while the user is still typing
    assert page.text.toPlainText() == "a storm" and [Store(folder).project["idea"] for folder in films] == ["a storm", "a wedding in the rain"]


def test_recent_films_and_the_title(qt, window, tmp_path):
    first = window.store.folder
    window.show_page("Idea")
    page = window.pages["Idea"]
    page.title.setText("Two Friends")
    page.rename()
    (tmp_path / "home/broken").mkdir()
    (tmp_path / "home/broken/project.json").write_text("{")
    window.new_project()
    assert window.recent() == [("Two Friends", first)] and not page.others.isHidden()
    window.fill_recent()
    window.recent_menu.actions()[0].trigger()
    assert window.store.folder == first and page.others.isHidden()


def test_nothing_is_cut_off_in_the_smallest_window(qt, window):
    window.resize(window.minimumSize())
    for name, page in window.pages.items():
        window.show_page(name)
        if name == "Characters":
            for card in page.cards.values():
                card.review_voice.show()  # the widest state: a voice sample waits for a decision
        for row in range(page.list.count() if name == "Shots" else 1):
            if name == "Shots":
                page.list.setCurrentRow(row)
            qt.processEvents()
            for area in page.findChildren(QScrollArea):
                assert area.widget().minimumSizeHint().width() <= area.viewport().width(), (name, row)


def test_the_film_strip_does_what_the_fields_do(qt, window):
    window.open_example()
    page = shots(window, "shot_01")
    strip, shown = page.list, window.store.project["shots"]
    window.show()
    qt.processEvents()
    QTest.keyClick(strip, Qt.Key.Key_Right)
    assert page.selected == "shot_02" and "Rudra" in strip.accessibleName()
    left, wide = strip.edges()[3]
    QTest.mouseClick(strip, Qt.MouseButton.LeftButton, pos=QPoint(round(left + wide / 2), 40))
    assert page.selected == "shot_04"
    end, scale = QPoint(round(left + wide), 40), wide / shown[3]["seconds"]
    QTest.mousePress(strip, Qt.MouseButton.LeftButton, pos=end)
    QTest.mouseMove(strip, end + QPoint(round(scale), 0))
    QTest.mouseRelease(strip, Qt.MouseButton.LeftButton, pos=end + QPoint(round(scale), 0))
    assert window.store.project["shots"][3]["seconds"] == pytest.approx(shown[3]["seconds"] + 1, abs=0.13) and page.seconds.value() > shown[3]["seconds"]
    window.step(window.store.undo)
    assert window.store.project["shots"] == shown
    QTest.mousePress(strip, Qt.MouseButton.LeftButton, pos=end)
    QTest.mouseMove(strip, end - QPoint(5000, 0))
    QTest.mouseRelease(strip, Qt.MouseButton.LeftButton, pos=end - QPoint(5000, 0))
    assert window.store.project["shots"][3]["seconds"] == formats.MIN_SHOT  # never shorter than the renderer can draw


def test_the_film_strip_survives_a_broken_voice_and_a_missing_picture(qt, window):
    folder = window.store.place()
    line = next(l for l in window.store.project["lines"] if l.get("take"))
    for take in line["takes"]:
        (folder / take["file"]).write_bytes(b"this is not sound")
    page = shots(window, next(s["id"] for s in window.store.project["shots"] if s.get("line") == line["id"]))
    window.show()
    page.refresh()
    assert not page.list.grab().isNull() and len(page.list.clips) == len(window.store.project["shots"]) and window.failures == []


def test_a_picture_of_a_shot_comes_from_the_newest_drawing(window):
    store = window.store
    store.place()
    still = store.job_folder / "out/still/shot_03-aaaaaaaaaa.png"
    still.parent.mkdir(parents=True)
    still.write_bytes(b"")
    assert store.picture("shot_03") == (still, False) and store.picture("shot_08") == (None, False)
    frames = store.job_folder / "out/preview/shot_03-bbbbbbbbbb"
    frames.mkdir(parents=True)
    for number in (1, 2, 3):
        (frames / f"{number:04}.png").write_bytes(b"")
    store.remember_made(store.project, {"mode": "preview", "output": "out", "shots": [{"id": "shot_03", "key": "b" * 20, "frames": 3}]})
    assert store.picture("shot_03") == (frames / "0002.png", True)
    store.change_shot("shot_03", seconds=2.0)
    assert store.picture("shot_03") == (frames / "0002.png", False)


def test_nothing_moves_when_the_system_asks_for_less_motion(qt, window, monkeypatch):
    for name in ("scene", "window"):
        monkeypatch.setattr(f"aniforge.app.{name}.calm", lambda: True)
    window.open_store(lambda: Store(home=window.home))
    window.show()
    window.next_button.timer.stop()
    window.show_page("Characters")
    window.show_page("Idea")
    qt.processEvents()
    window.next_button.flare()
    assert window.wipe.isHidden() and not window.next_button.timer.isActive() and not window.pages["Idea"].hero.playing


def test_a_finished_film_starts_and_a_refresh_does_not_stop_it(qt, window):
    window.store.place()
    film = window.store.job_folder / "out/preview/film.mp4"
    film.parent.mkdir(parents=True)
    film.write_bytes((ART / "trailer.mp4").read_bytes())
    page = window.pages["Export"]
    page.show_film("preview")
    window.refresh()  # comes right after a render, before the film is open
    end = time.time() + 10
    while page.player.position() < 200 and time.time() < end:
        qt.processEvents()
        time.sleep(0.005)
    assert page.stage.playing and page.player.position() >= 200 and page.strip.head > 0
    page.play_or_pause()
    assert not page.stage.playing and window.failures == []


def test_still_review_checks_pixels_permission_and_current_shot(qt, window, monkeypatch):
    from PySide6.QtGui import QImage
    from aniforge.app.shots import review_image
    store = window.store
    page = shots(window, store.project["shots"][0]["id"])
    job = store.build("still", [page.selected])
    shot = job["shots"][0]
    target = store.job_folder / "out/still" / f"{page.selected}-{shot['key'][:10]}.png"
    target.parent.mkdir(exist_ok=True, parents=True)
    image = QImage(1024, 512, QImage.Format.Format_RGB32)
    image.fill(0)
    image.setText("Author", "private metadata")
    assert image.save(str(target))
    store.remember_made(store.project, job)
    window.refresh()
    assert page.review.isEnabled()
    sent = []
    def review(api, data):
        sent.append(data)
        return {"observation": "Cropped", "suggestion": "Use a wide camera"}
    monkeypatch.setattr(director, "review_still", review)
    replies = iter([QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.Yes])
    monkeypatch.setattr(QMessageBox, "exec", lambda self: next(replies))
    project = store.project
    page.review.click()
    assert not sent
    page.review.click()
    wait(qt, window)
    picture = QImage.fromData(sent[0])
    assert picture.width() == 768 and picture.height() == 384 and not picture.textKeys()
    assert store.project is project and page.wish.text() == "Use a wide camera"
    for path, fresh in ((target, False), (store.folder / "project.json", True)):
        monkeypatch.setattr(store, "picture", lambda _: (path, fresh))
        with pytest.raises(ValueError):
            review_image(store, page.selected)
    assert len(sent) == 1


def test_silent_script_keeps_manual_look_and_resets_on_new_project(qt, window, monkeypatch):
    page = window.pages["Idea"]
    window.show_page("Idea")
    film = window.store.project
    def write(api, idea, seconds, languages, silent, roles):
        assert roles[0]['id'] == film['characters'][0]['id']
        assert silent and "Required visual style: pastel" in idea
        return {**film, "style": "manga", "lines": [], "shots": [{**film["shots"][0], "line": None}]}
    monkeypatch.setattr(director, "write_script", write)
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.Yes)
    page.style.cards["pastel"].click()
    page.silent.setChecked(True)
    page.start()
    wait(qt, window)
    assert not window.failures and window.store.project["style"] == "pastel" and not window.store.project["lines"]
    assert window.store.lines_without_voice() == [] and window.next_step().name != "voices"
    window.new_project()
    assert not page.silent.isChecked() and page.auto_style.isChecked()
    window.show_page("Settings")
    window.pages["Settings"].studio.click()
    assert config.settings()["studio_models"] is False and window._sarvam is None


def test_words_become_a_creature_that_can_be_changed_by_hand(qt, window, monkeypatch):
    window.show_page("Characters")
    card = window.pages["Characters"].cards["tara"]
    dragon = design.blank(like="dragon", covering="scales", wings="leather")
    monkeypatch.setattr(designer, "design_character", lambda *a: {"design": dragon, "not_available": [{"asked": "a hat", "nearest": "horns"}]})
    card.description.setPlainText("A shy dragon with a hat")
    card.make.click()
    wait(qt, window)
    assert card.character["source"] == {"type": "design", "design": dragon} and card.missing.text().endswith("a hat (nearest: horns)")
    assert card.character["description"] == "A shy dragon with a hat" and window.store.problems() == [] and window.store.build("preview")
    fields, rows = card.form.fields, card.form.rows
    assert not card.form.isHidden() and not rows.isRowVisible(fields["outfit"]) and rows.isRowVisible(fields["muzzle"])
    choose(fields["manner"], "shy")
    card.form.push()
    card.form.sliders["size"].setValue(220)
    choose(fields["stance"], "bird")  # the head of a dragon does not go with it, so the first bird is taken
    card.form.push()
    now = card.character["source"]["design"]
    assert (now["manner"], now["size"], now["stance"], now["like"]) == ("shy", 2.2, "bird", "eagle") and window.store.problems() == []
    choose(fields["stance"], "person")
    card.form.push()
    assert rows.isRowVisible(fields["outfit"]) and not rows.isRowVisible(fields["muzzle"])
    window.undo_action.trigger()
    assert card.character["source"]["design"]["stance"] == "bird"


def test_workshop_preview_cancel_apply_and_undo(qt, window, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QDialog, QFileDialog
    from PySide6.QtGui import QImage
    from aniforge.app import workshop
    from test_workshop import BRIEF, REVIEW, Renderer, client, plan
    window.new_project()
    window.show_page("Characters")
    page = window.pages["Characters"]
    source = tmp_path / "reference.png"
    image = QImage(64, 64, QImage.Format.Format_RGB32)
    image.fill(0x0099ee)
    image.save(str(source))
    dragon = design.blank(like="dragon", covering="scales")
    api = client(tmp_path, BRIEF, plan(), REVIEW, {"wishes": [{"wish": "hat", "expressed_by": "nothing", "nearest": "horns"}], "design": dragon})
    window._sarvam = api
    monkeypatch.setattr(window, "has_blender", lambda: True)
    monkeypatch.setattr(window, "blender", Renderer)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(source), ""))
    def fill(dialog):
        dialog.name.setText("Blue")
        dialog.choose()
        assert dialog.reference
        dialog.rounds.setCurrentIndex(0)
        dialog.builder.setCurrentIndex(next(builders))
        return QDialog.DialogCode.Accepted
    monkeypatch.setattr(workshop.Brief, "exec", lambda _: QDialog.DialogCode.Rejected)
    page.build.click()
    assert not api._sdk.sent and not window.store.project["characters"]
    monkeypatch.setattr(workshop.Brief, "exec", fill)
    builders = iter((1, 0))  # first free shapes, then a detailed body
    replies = iter((QDialog.DialogCode.Rejected, QDialog.DialogCode.Accepted))
    monkeypatch.setattr(workshop.Results, "exec", lambda _: next(replies))
    page.build.click()
    wait(qt, window)
    assert not window.store.project["characters"] and not window.failures
    page.build.click()
    wait(qt, window)
    assert not window.failures and not window.store.problems()
    assert page.cards["actor"].picture_path().is_file()
    assert page.cards["actor"].export.isVisible()
    assert "reference.png" not in (window.store.folder / "project.json").read_text(encoding="utf8")
    window.show_page("Idea")
    assert window.pages["Idea"].keep_builds.isChecked()
    window.undo_action.trigger()
    assert not window.store.project["characters"]


def test_local_ensemble_and_blocking_ui(window, monkeypatch):
    from PySide6.QtWidgets import QInputDialog
    from aniforge.app.blocking import Blocking
    window.new_project()
    window.show_page("Characters")
    page = window.pages["Characters"]
    for name in ("Dawn", "Noon", "Dusk", "Night"):
        monkeypatch.setattr(QInputDialog, "getText", lambda *args: (name, True))
        page.add_local()
    cast = window.store.project["characters"]
    assert len(cast) == 4 and len(page.cards) == 4
    shot = window.store.project["shots"][0]
    assert shot["visible"] == ["actor"]
    stage = Blocking(page, window.store.project, shot)
    for fields in stage.fields.values():
        fields[0].setChecked(True)
    choose(stage.focus, cast[2]["id"])
    choose(stage.style, "manga")
    stage.accept()
    assert stage.result() and stage.project["shots"][0]["focus_on"] == cast[2]["id"]
    window.store.apply(stage.project)
    window.show_page("Idea")
    idea = window.pages["Idea"]
    idea.add_role("hi-IN")
    idea.reorder(cast[-1]["id"])
    assert len(idea.cast_inputs) == 5
    restored = Store(window.store.folder).project
    assert restored["characters"][-2]["id"] == cast[-1]["id"]
    assert restored["shots"][0]["visible"] == [a["id"] for a in cast]
    assert restored["shots"][0]["look"] == "manga"
    assert window.failures == []


def test_animation_looks_and_lens_overrides(window):
    from PySide6.QtGui import QImage
    from aniforge.app.blocking import Blocking

    project = Store.copy_of(SAMPLES / "afterglow", window.home).project
    for name in ("impact", "nocturne", "waterlight", "jewel"):
        assert not QImage(str(ART / f"{name}.jpg")).isNull()
        assert name in window.pages["Idea"].style.cards
        for lens in (True, False, None):
            stage = Blocking(window, project, project["shots"][0])
            choose(stage.style, name)
            choose(stage.cinematic, lens)
            stage.accept()
            assert stage.result(), stage.problem.text()
            project = stage.project
            shot = project["shots"][0]
            assert shot["look"] == name and shot.get("cinematic") is lens
            assert ("cinematic" in shot) == (lens is not None)


def test_afterglow_opens_as_an_editable_offline_copy(window):
    menu = window.menuBar().actions()[0].menu()
    next(action for action in menu.actions() if action.text() == "Open Afterglow").trigger()
    assert window.store.folder.parent == window.home
    assert window.store.project["title"] == "Afterglow"
    assert not window.store.project["lines"]
    job = window.store.build("final")
    assert [s["look"] for s in job["shots"]] == ["waterlight", "nocturne", "impact", "jewel"]
    assert job["frames"] == 144 and job["resolution"] == [1920, 1080]
    assert not window.failures


def test_unlimited_idea_and_explicit_long_duration(qt, window):
    window.new_project()
    window.show_page("Idea")
    page = window.pages["Idea"]
    assert page.automatic.isChecked() and not page.length.isEnabled()
    page.text.show_text("Rin turns. " * 65 + "Rin smiles.")
    review = page.begin_direction("OFFLINE TEST FIXTURE")
    assert review.data["interview"]["limit"] is None
    review.save_interview(dict(review.data["interview"], delegated=True))
    assert len(review.prepare()["shots"]) == 66
    page.automatic.setChecked(False)
    assert page.length.isEnabled()
    page.length.setValue(300)
    assert page.begin_direction("OFFLINE TEST FIXTURE").data["interview"]["limit"] == 300
    assert Store(window.store.folder).project["max_seconds"] is None


def test_local_director_keeps_idea_choices_without_services(qt, window, monkeypatch):
    from aniforge.app.review_dialog import DirectorDialog
    from aniforge.app.review import Review
    window.new_project()
    window.show_page("Idea")
    monkeypatch.setattr(window, "sarvam", lambda: pytest.fail("Local interview made a service call"))
    page = window.pages["Idea"]
    page.text.show_text("Mira meets her brother on a rainy bridge.")
    page.style.choose("waterlight")
    page.auto_style.setChecked(False)
    page.automatic.setChecked(False)
    page.length.setValue(20)
    review = page.begin_direction("OFFLINE TEST FIXTURE")
    assert review.data["interview"]["style"] == "waterlight"
    dlg = DirectorDialog(window,review)
    dlg.reply("feeling","Suspicion")
    dlg.reject()
    reopened = Review(window.home,window.store)
    assert reopened.data["interview"]["answers"]["feeling"] == "Suspicion"
    dlg = DirectorDialog(window,reopened)
    dlg.reply(None,"")
    assert reopened.data["plan"]["limit"] == 20
    assert all(s["look"] == "waterlight" for s in reopened.data["plan"]["shots"])
    assert not window.store.project["shots"]
    dlg.reject()
