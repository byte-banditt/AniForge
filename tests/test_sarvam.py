import base64
import copy
import json
import threading
import typing
from pathlib import Path
from types import SimpleNamespace as Reply

import httpx
import pytest
from sarvamai.core.api_error import ApiError

from aniforge.sarvam import director
from aniforge.sarvam.budget import BudgetError, Ledger
from aniforge.sarvam.client import Sarvam, SarvamError
from aniforge.sarvam.voices import FLASH_WOMEN, Flash, Preview
from aniforge.shared import formats
from aniforge.shared.formats import CATALOGUE, check_project, new_project
from aniforge.shared.job import load_project

SHARED = Path(__file__).parents[1] / "aniforge/shared"
FILM = load_project(SHARED / "last_gate")
WAV = (SHARED / "sample_project/audio/line_04_test_tone.wav").read_bytes()


class FakeSdk:
    def __init__(self, answers=(), error=None):
        self.answers, self.error, self.sent = list(answers), error, []
        self.chat = Reply(completions_v2=self._chat)
        self.text_to_speech = Reply(convert=self._speak)
        self.speech_to_text = Reply(transcribe=self._listen)

    def _record(self, request):
        self.sent.append(request)
        if self.error:
            raise self.error

    def _chat(self, **request):
        self._record(request)
        content, reason = self.answers.pop(0), "stop"
        return Reply(choices=[Reply(finish_reason=reason, message=Reply(content=content if isinstance(content, str) else json.dumps(content)))],
                     usage=Reply(prompt_tokens=1000, completion_tokens=2000))

    def _speak(self, **request):
        self._record(request)
        return Reply(audios=[base64.b64encode(WAV).decode()])

    def _listen(self, **request):
        self._record(request)
        return Reply(transcript="नमस्ते", language_code="hi-IN")


@pytest.fixture
def make(tmp_path):
    def build(*answers, error=None, voice=None, **limits):
        return Sarvam(key="secret-key", ledger=Ledger(tmp_path / "ledger.jsonl", **limits), voice_model=voice or Flash(), sdk=FakeSdk(answers, error), studio=False)
    return build


def test_every_flash_voice_is_named_by_sarvam():
    from sarvamai.types.text_to_speech_speaker import TextToSpeechSpeaker
    known = {name for names in typing.get_args(TextToSpeechSpeaker) for name in typing.get_args(names)}
    assert {voice for voices in Flash().voices.values() for voice in voices} <= known
    assert FLASH_WOMEN <= set(Flash.bodies)


def test_budget_keeps_the_film_reserve(tmp_path):
    ledger = Ledger(tmp_path / "l.jsonl", limit=10, film_reserve=4)
    with ledger.request("a", 5):
        assert ledger.summary()["in_progress"] == 5
    with pytest.raises(BudgetError):
        with ledger.request("b", 2):
            pass
    with ledger.request("c", 3, "film"):
        pass
    state = ledger.summary()
    assert (state["spent"], state["film_reserve"], state["available"], state["available_for_film"]) == (8, 1, 1, 2)


def test_budget_after_failures(tmp_path):
    ledger = Ledger(tmp_path / "l.jsonl", limit=10, film_reserve=0)
    for error in (ApiError(status_code=400, body={}), ApiError(status_code=500, body={}), TimeoutError()):
        with pytest.raises(type(error)):
            with ledger.request("x", 2):
                raise error
    assert ledger.summary()["spent"] == 4  # the refused request is free, the two unclear ones count


def test_budget_holds_when_many_threads_ask_at_once(tmp_path):
    ledgers, done = [Ledger(tmp_path / "l.jsonl", limit=5, film_reserve=0) for _ in range(12)], []

    def spend(ledger):
        try:
            with ledger.request("x", 1):
                done.append(1)
        except BudgetError:
            pass

    threads = [threading.Thread(target=spend, args=(l,)) for l in ledgers]
    [t.start() for t in threads], [t.join() for t in threads]
    assert len(done) == 5 and ledgers[0].summary()["spent"] == 5


def test_nothing_is_sent_when_the_budget_is_gone(make, tmp_path):
    sarvam = make(limit=0.001, film_reserve=0)
    with pytest.raises(BudgetError):
        sarvam.speak("नमस्ते", "hi-IN", "ishita_hi_social", "shout", path=tmp_path / "a.wav")
    assert sarvam._sdk.sent == []


def test_speak_with_flash_sends_no_tags(make, tmp_path):
    sarvam = make()
    shout = sarvam.speak("ये वार!", "hi-IN", "ishita_hi_social", "shout", "laugh", 1.0, tmp_path / "a.wav")
    sarvam.speak("ये वार!", "hi-IN", "ishita_hi_social", "whisper", None, 1.0, tmp_path / "b.wav")
    first, second = sarvam._sdk.sent
    assert first["text"] == "ये वार!" and first["model"] == "bulbul:v4-flash"
    assert first["loudness"] > 2 > 1 > second["loudness"] and shout["seconds"] == 1.9
    assert first["request_options"]["max_retries"] == 0
    for direction in CATALOGUE["directions"]:
        r = Flash().request("x", "hi-IN", "v", direction, None, 1.0)
        assert 0.5 <= r["pace"] <= 2 and -0.5 <= r["pitch"] <= 0.5 and 0.1 <= r["loudness"] <= 2.5 and 0.01 <= r["temperature"] <= 1


def test_preview_model_stays_private(make, tmp_path):
    config = json.loads((Path(__file__).parents[1] / "preview.local.example.json").read_text(encoding="utf-8"))
    config["model"], config["directions"]["shout"], config["sounds"]["cough"] = "hidden-model-x", "<loud>{text}", "{text}<cough>"
    config["voices"] = {"hi-IN": ["hidden-voice"]}
    (tmp_path / "p.json").write_text(json.dumps(config))
    voice = Preview(tmp_path / "p.json")
    used = make(voice=voice).speak("वार", "hi-IN", "voice_1", "shout", "cough", path=tmp_path / "a.wav")
    assert "hidden-model-x" not in json.dumps(used) and "hidden-model-x" not in (tmp_path / "ledger.jsonl").read_text()
    assert "hidden-voice" not in json.dumps(used) and voice.voices == {"hi-IN": ["voice_1"]}
    request = voice.request("वार", "hi-IN", "voice_1", "shout", "cough", 1)
    assert request["text"] == "<loud>वार<cough>" and request["speaker"] == "hidden-voice"
    broken = make(voice=voice, error=ApiError(status_code=400, body={"error": {"message": "no access to hidden-model-x for secret-key"}}))
    with pytest.raises(SarvamError) as caught:
        broken.speak("वार", "hi-IN", "voice_1", "shout", path=tmp_path / "a.wav")
    assert "hidden" not in str(caught.value) and "secret-key" not in str(caught.value) and caught.value.__cause__ is None


@pytest.mark.parametrize("error, words", [
    (ApiError(status_code=403, body={}), "API key"), (ApiError(status_code=402, body=None), "used up"),
    (ApiError(status_code=503, body="busy"), "HTTP 503"), (httpx.ConnectTimeout("x"), "internet"),
])
def test_errors_are_plain_sentences(make, tmp_path, error, words):
    with pytest.raises(SarvamError, match=words):
        make(error=error).speak("वार", "hi-IN", "v", "shout", path=tmp_path / "a.wav")


def test_listen(make):
    sarvam = make()
    assert sarvam.listen(SHARED / "sample_project/audio/line_04_test_tone.wav") == ("नमस्ते", "hi-IN")
    assert sarvam._sdk.sent[0]["model"] == "saaras:v4"


STORY = {"title": "The Gate", "story": "They fight.", "style": "not_asked", "characters": [{"name": "Tārā", "description": "d"}, {"name": "Rudra", "description": "d"}],
         "lines": [{"who": n % 2 + 1, "direction": "shout", "sound": None, "meaning": f"Line {n}"} for n in range(4)]}
HINDI = {"line_01": {"english": "x", "hindi": "रुको!"}, "line_03": {"english": "x", "hindi": "अब बस।"}}
MARATHI = {"line_02": {"english": "x", "marathi": "नाही!"}, "line_04": {"english": "x", "marathi": "जा आता."}}
SLOTS = ["opening", "line_01", "line_02", "fight_1", "fight_2", "line_03", "final_fight", "line_04"]


def raw_shot(slot, **change):
    move = "kick_high" if "fight" in slot else "guard"
    return {"seconds": 2.5, "camera": "fixed", "actions": [{"who": "tara", "move": move, "start": 0.2}], "effects": ["rain"], "strength": 0.7, **change}


def raw_shots(**changes):
    return {slot: raw_shot(slot, **changes.get(slot, {})) for slot in SLOTS}


@pytest.mark.parametrize("limit", [None, 80])
def test_silent_script_can_pass_one_minute(make, limit):
    story = {**STORY, "lines": [], "conflict": "conversation"}
    slots = ["opening", *[f"visual_{i}" for i in range(1, 19)], "visual_ending"]
    shots = {slot: raw_shot(slot, seconds=4) for slot in slots}
    api = make(story, shots)
    script = director.write_script(api, "Tara waves. " * 20, limit, ["en-IN", "en-IN"], silent=True)
    assert sum(s["seconds"] for s in script["shots"]) == 80
    assert "at most Nones" not in str(api._sdk.sent)


def test_script_is_built_by_the_app_from_small_answers(make):
    sarvam = make(STORY, HINDI, MARATHI, raw_shots())
    script = director.write_script(sarvam, "idea")
    project = director.apply_script(new_project(), script, "idea")
    assert check_project(project) == [] and [c["id"] for c in project["characters"]] == ["tara", "rudra"]
    assert [line["text"] for line in project["lines"]] == ["रुको!", "नाही!", "अब बस।", "जा आता."]
    assert [shot["line"] for shot in project["shots"]] == [None, "line_01", "line_02", None, None, "line_03", None, "line_04"]
    assert [shot["actions"][0]["target"] for shot in project["shots"]] == [None, None, None, "rudra", "rudra", None, "rudra", None]
    assert sarvam.ledger.summary()["spent"] == pytest.approx(4 * (0.01 + 0.05))


def test_the_style_comes_from_the_idea_and_else_stays(make):
    script = director.write_script(make({**STORY, "style": "manga"}, HINDI, MARATHI, raw_shots()), "a black-and-white manga fight")
    project = director.apply_script(new_project(), script, "idea")
    assert project["style"] == "manga" and check_project(project) == []
    silent = director.write_script(make(STORY, HINDI, MARATHI, raw_shots()), "a fight")
    assert director.apply_script(project, silent, "idea")["style"] == "manga"
    assert new_project()["style"] == "cel" and all(f"- {name}: " in director.WRITER_RULES for name in CATALOGUE["styles"])


def test_both_fighters_are_seen_in_every_fight(make):
    close = raw_shots(fight_1={"camera": "low_angle"}, fight_2={"camera": "low_side_track"}, final_fight={"camera": "orbit"})
    shots = director.write_script(make(STORY, HINDI, MARATHI, close), "idea")["shots"]
    assert [shot["camera"] for shot in shots] == ["fixed", "fixed", "fixed", "low_side_track", "wide_two", "fixed", "orbit", "fixed"]


def test_nobody_blocks_their_own_attack(make):
    def act(*moves):
        return {"actions": [{"who": who, "move": move, "start": 0} for who, move in moves]}

    odd = raw_shots(fight_1=act(("tara", "kick_low"), ("tara", "block")), fight_2=act(("tara", "dodge"), ("tara", "punch_jab"), ("rudra", "block")),
                    final_fight=act(("tara", "block"), ("rudra", "final_blow"), ("tara", "kick_high")))
    shots = director.write_script(make(STORY, HINDI, MARATHI, odd), "idea")["shots"]
    assert [[(a["who"], a["move"]) for a in shots[n]["actions"]] for n in (3, 4, 6)] == [
        [("tara", "kick_low"), ("rudra", "block")], [("tara", "punch_jab"), ("rudra", "block")],
        [("tara", "block"), ("rudra", "final_blow"), ("tara", "kick_high")]]


def test_places_match_the_shape_of_the_film():
    assert director._places([f"line_0{n}" for n in range(1, 5)], True, False) == SLOTS
    assert director._places(["line_01"], True, False) == ["opening", "line_01", "fight_1", "fight_2", "final_fight"]
    assert director._places(["line_01", "line_02"], False, True) == ["opening", "line_01", "line_02"]


def test_a_film_that_is_a_little_too_long_loses_time_in_silent_shots(make):
    long = raw_shots(**{slot: {"seconds": 3} for slot in ("opening", "fight_1", "fight_2", "final_fight")})
    spoken = 4 * 2.0
    script = director.write_script(make(STORY, HINDI, MARATHI, long), "idea", spoken + 8)
    assert sum(s["seconds"] for s in script["shots"]) <= spoken + 8 and all(s["seconds"] >= 1.5 for s in script["shots"])
    with pytest.raises(director.PlanError, match="The limit is 13"):
        director.write_script(make(STORY, HINDI, MARATHI, long, long), "idea", spoken + 5)


def test_the_model_is_shown_the_format(make):
    sarvam = make(STORY, HINDI, MARATHI, raw_shots())
    director.write_script(sarvam, "idea")
    assert all('"properties"' in request["messages"][0]["content"] for request in sarvam._sdk.sent)


def test_a_bad_answer_gets_one_more_try_with_the_problems(make):
    peace = raw_shots(fight_1={"actions": []})
    sarvam = make(STORY, HINDI, MARATHI, peace, raw_shots())
    assert len(director.write_script(sarvam, "idea")["shots"]) == 8
    assert "fight_1: this shot needs an attack." in sarvam._sdk.sent[-1]["messages"][-1]["content"]


def test_two_characters_with_one_name_are_asked_for_again(make):
    twins = {**STORY, "characters": [{"name": "Tara", "description": "d"}, {"name": "Tara", "description": "d"}]}
    sarvam = make(twins, STORY, HINDI, MARATHI, raw_shots())
    assert [c["name"] for c in director.write_script(sarvam, "idea")["characters"]] == ["Tārā", "Rudra"]
    assert "different name" in sarvam._sdk.sent[1]["messages"][-1]["content"]


def test_a_plan_that_fails_twice_goes_to_the_user(make):
    bad = raw_shots(opening={"camera": "drone"})
    sarvam = make(STORY, HINDI, MARATHI, bad, bad, raw_shots())
    with pytest.raises(director.PlanError, match="'drone' is not in the catalogue") as caught:
        director.write_script(sarvam, "idea")
    assert len(caught.value.plan["shots"]) == 8 and len(sarvam._sdk.sent) == 5


def test_a_cut_off_answer_is_asked_for_again_but_not_for_ever(make):
    assert director.write_script(make("{", STORY, "not json", "", HINDI, MARATHI, raw_shots()), "idea")
    sarvam = make(*["{"] * 9)
    with pytest.raises(SarvamError, match="agreed format"):
        director.write_script(sarvam, "idea")
    assert len(sarvam._sdk.sent) == 3


def test_words_must_be_in_the_right_script(make):
    empty = {"line_01": {"english": "x", "hindi": "..."}, "line_03": {"english": "x", "hindi": "Bas."}}
    sarvam = make(STORY, empty, HINDI, MARATHI, raw_shots())
    assert director.write_script(sarvam, "idea")["lines"][0]["text"] == "रुको!"
    assert "line_01: write the words of this line in Hindi." in sarvam._sdk.sent[2]["messages"][-1]["content"]


def test_junk_from_the_model_is_refused(make):
    for junk in ([], {}, {**STORY, "lines": [{"who": 9}]}, {**STORY, "characters": []}, {**STORY, "lines": "import os"}):
        with pytest.raises(director.PlanError, match="format"):
            director.write_script(make(junk, junk), "idea")


def test_names_become_safe_ids():
    assert [director._name_id(n, []) for n in ("Tārā", "../../etc", "तारा", "A B", "9lives")] == ["tara", "etc", "character", "a_b", "character"]
    assert director._name_id("Tara", ["tara"]) == "tara_2"


def raw_edit(shot_id, **change):
    shot = next(s for s in FILM["shots"] if s["id"] == shot_id)
    line = next((l for l in FILM["lines"] if l["id"] == shot["line"]), None)
    keep = {k: shot[k] for k in ("seconds", "camera", "effects", "strength")} | {"actions": [{k: a[k] for k in ("who", "move", "start")} for a in shot["actions"]]}
    answer = {"summary": "s", "shot": {**keep, **{k: v for k, v in change.items() if k in keep}}}
    return answer | ({"line": {k: change.get(k, line[k]) for k in ("direction", "sound", "meaning", "text")}} if line else {})


def test_edit_changes_one_shot_and_drops_the_old_voice(make):
    project = copy.deepcopy(FILM)
    project["lines"][1]["take"] = "take_1"
    edit = director.propose_edit(make(raw_edit("shot_03", direction="shout", strength=1.0)), project, "shot_03", "angrier")
    after = director.apply_edit(project, edit)
    assert after["lines"][1]["direction"] == "shout" and after["lines"][1]["take"] is None
    assert project["lines"][1]["take"] == "take_1"  # the original is untouched, so undo works
    assert [s["id"] for s, old in zip(after["shots"], project["shots"]) if s != old] == ["shot_03"]


def test_edit_of_the_picture_keeps_the_voice(make):
    project = copy.deepcopy(FILM)
    project["lines"][1]["take"] = "take_1"
    after = director.apply_edit(project, director.propose_edit(make(raw_edit("shot_03", camera="orbit")), project, "shot_03", "circle her"))
    assert after["lines"][1]["take"] == "take_1" and after["shots"][2]["camera"] == "orbit"


def test_edit_that_changes_nothing_is_not_accepted(make):
    sarvam = make(raw_edit("shot_08"), raw_edit("shot_08", effects=["rain", "dust"]))
    assert "dust" in director.propose_edit(sarvam, FILM, "shot_08", "more dust")["shot"]["effects"]
    assert "Nothing has changed" in sarvam._sdk.sent[1]["messages"][-1]["content"]


def test_parts(make):
    parts = FILM["characters"][0]["source"]["parts"]
    wishes = [{"wish": "wings", "expressed_by": "nothing", "nearest": "cape"}, {"wish": "tall", "expressed_by": "height", "nearest": "tall"}]
    assert director.choose_parts(make({"wishes": wishes, "parts": parts}), "wings")["not_available"] == [{"asked": "wings", "nearest": "cape"}]

    pale = {**parts, "skin_colour": "#f5f5dc"}
    assert director.choose_parts(make({"wishes": wishes, "parts": pale}), "tall")["parts"]["skin_colour"] == "#e3b591"
    wishes.append({"wish": "pale skin", "expressed_by": "skin_colour", "nearest": "pale"})
    assert director.choose_parts(make({"wishes": wishes, "parts": pale}), "tall, pale skin")["parts"]["skin_colour"] == "#f5f5dc"


def test_schemas_only_offer_what_the_catalogue_has():
    alone = json.dumps(formats.shots_schema(["tara"], ["opening"]))
    assert "punch_jab" not in alone and "punch_jab" in json.dumps(formats.shots_schema(["tara", "rudra"], ["opening"]))


def test_account_billed_preview_with_directed_speech(make, tmp_path, monkeypatch):
    from aniforge import config
    path = tmp_path / "preview.json"
    monkeypatch.setattr(config, "PREVIEW_FILE", path)
    data = json.loads(Path("preview.local.example.json").read_text(encoding="utf-8"))
    data.update(model="local-model", account_billing=True, credits_per_1000_characters=None)
    data["directions"]["happy"] = "<bright>{text}"
    path.write_text(json.dumps(data))
    client = make(voice=Preview())
    used = client.speak("Hello", "hi-IN", "voice_1", "happy", path=tmp_path / "line.wav",
                        performance={"pitch": .11, "pace": 1.05})
    sent = client._sdk.sent[0]
    assert sent["text"] == "<bright>Hello" and sent["model"] == "local-model"
    assert used["settings"] == {"pitch": .11, "pace": 1.05}
    assert client.ledger.summary()["unpriced_characters"] == len(sent["text"])
    assert "local-model" not in json.dumps(used)
    with pytest.raises(ValueError):
        client.speak("x" * 499, "hi-IN", "voice_1", "happy", path=tmp_path / "x.wav")
    assert len(client._sdk.sent) == 1


@pytest.mark.parametrize("given, kept", [
    ("A man, 45, silver hair, a white kurta. A man, 40, black hair, a blue shirt.", "A man, 45, silver hair, a white kurta."),
    ("A girl, 16, brown hair; A boy, 15, short hair", "A girl, 16, brown hair"),
    ("A woman, 30, with a scarf. A scar over one eye.", "A woman, 30, with a scarf. A scar over one eye."),
    ("A boy, 12, who carries a man's sword.", "A boy, 12, who carries a man's sword."),
])
def test_a_description_is_about_one_person(given, kept):
    assert director._one_person(given) == kept


def test_studio_silent_film_routes_and_bills_each_model(make):
    from test_direction import PLACE
    story = {**STORY, "lines": [], "conflict": "conversation", "style": "manga", "characters": STORY["characters"][:1]}
    plan = {slot: raw_shot(slot, actions=[{"who": "tara", "move": move, "start": 0}], effects=["energy_glow"])
            for slot, move in zip(("opening", "visual_1", "visual_2", "visual_ending"), ("walk", "wonder", "think", "bow"))}
    api = make(story, PLACE, plan, {}, {})
    api.studio = True
    script = director.write_script(api, "Through ice", 15, ["hi-IN"], silent=True)
    assert script["lines"] == [] and len(script["shots"]) == 4
    assert all(not s["effects"] and s["line"] is None for s in script["shots"])
    assert not check_project(director.apply_script(new_project(), script, "Through ice"))
    for name in ("parts", "edit"):
        api.write([{"role": "system", "content": "test"}], name, {}, 100)
    sent = api._sdk.sent
    assert [r["model"] for r in sent] == ["sarvam-105b", "glm5.3-flash", "deepseekv4.1-flash-1214",
                                           "glm5.3-flash", "deepseekv4.1-flash-1214"]
    assert [r["reasoning_effort"] for r in sent] == ["low", "low", "none", "low", "none"]
    assert api.ledger.summary()["spent"] == pytest.approx(.06 + 2 * .1035 + 2 * .124)


def test_review_is_one_bounded_glm_request(make):
    from PySide6.QtCore import QBuffer, QIODevice
    from PySide6.QtGui import QImage
    picture = QImage(48, 32, QImage.Format.Format_RGB32)
    picture.fill(0)
    output = QBuffer()
    output.open(QIODevice.OpenModeFlag.WriteOnly)
    assert picture.save(output, "PNG")
    data = bytes(output.data())
    valid = {"observation": "Face cropped", "suggestion": "Pull back"}
    api = make(valid, {}, {**valid, "suggestion": "a" * 321})
    with pytest.raises(ValueError):
        director.review_still(api, data)
    api.studio = True
    for bad in (b"bad", data[:16] + (769).to_bytes(4, "big") + data[20:]):
        with pytest.raises(ValueError):
            director.review_still(api, bad)
    assert not api._sdk.sent
    assert director.review_still(api, data) == valid
    sent, = api._sdk.sent
    assert sent["model"] == "glm5.3-flash"
    assert sent["messages"][-1]["content"][1]["image_url"]["url"].endswith(base64.b64encode(data).decode())
    for _ in range(2):
        with pytest.raises(ValueError, match="incomplete"):
            director.review_still(api, data)
    assert len(api._sdk.sent) == 3
    api.ledger.limit = 0
    with pytest.raises(BudgetError):
        director.review_still(api, data)
    assert len(api._sdk.sent) == 3
