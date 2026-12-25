"""Sarvam 105B as writer and director: idea to script and shots, edits, and character choices.

The model only picks IDs from the catalogue. Its answer is data: it is checked, and never run.
"""

import json
import math
import re
import unicodedata

from ..shared import formats
from ..shared.formats import CATALOGUE, full_shot
from .client import Unfinished


class PlanError(ValueError):
    """The second try also failed. `plan` can still be opened and fixed by hand."""

    def __init__(self, problems, plan):
        super().__init__("\n".join(problems))
        self.problems, self.plan = problems, plan


def _menu(group):
    return "\n".join(f"- {name}: {item['label']}" + (f" ({item['kind']})" if "kind" in item else "") for name, item in CATALOGUE[group].items())


WRITER_RULES = f"""You write short, original anime fight scenes for the screen, in English. Answer only in the given JSON format.

- story: two or three sentences. Who wants what, how the fight turns, how it ends.
- style is how the pictures are drawn. Only when the idea itself asks for a look, an anime style, colours or a mood of the pictures, choose the closest one. Otherwise not_asked. Rain, night or a sad story alone is not a style.
{chr(10).join(f"  - {name}: {style['label']}, {style['look']}" for name, style in CATALOGUE['styles'].items())}
- characters: give each a fitting Indian first name. Never use names or designs from existing shows, games or films. description is how the character looks. It starts with "A man", "A woman", "A boy" or "A girl", then age, hair, eyes, clothes and their colours.
- They fight with bare hands. No weapons, neither in the lines nor in the looks, because the film cannot show them.
- lines: in the order they are spoken. who is 1 for the first character and 2 for the second. meaning is the spoken line in English.
- Lines sound like real people under pressure: short, natural, at most 9 words. Never describe the action.
- direction is how the line is spoken: {', '.join(CATALOGUE['directions'])}. Use several different ones, and let the scene build up.
- sound is {' or '.join(CATALOGUE['sounds'])}, only where it helps. Otherwise null."""

DIRECTOR_RULES = f"""You are the director. You turn a finished script into camera shots for a 3D animation app.
Answer only in the given JSON format. Use only these IDs.

Moves:
{_menu('moves')}
Cameras:
{_menu('cameras')}
Effects:
{_menu('effects')}

- You get a list of places in the film, in story order. Fill each place with one shot.
- opening shows the place and who is there, before anyone speaks. It lasts 2 to 3 seconds.
- line_01 and so on are the shots in which that line is spoken. The speaker is in idle, guard or power_up.
- fight_1 and so on are action without speech, 1.5 to 3 seconds each. Each has one attack, and the other character blocks, dodges or takes the hit. Use a different attack each time.
- final_fight has the biggest attack of the film.
- start is in seconds from the start of the shot, and smaller than its length. An answer to an attack starts at the same time as the attack.
- The app adds the hit reaction to every attack, so do not add it yourself.
- strength, 0 to 1, is how strongly the line is acted.
- Change the camera from shot to shot. Give every shot fitting effects: weather in all of them if the scene has it. impact_frame is for the one or two biggest hits only."""

# These show both fighters from head to foot. 105B also chose close cameras, which hid the kick.
FIGHT_CAMERAS = ("low_side_track", "wide_two", "orbit")

EDIT_RULES = """You change one shot as the user asks, and nothing else. summary is one short English sentence about the change.
Send back the whole line and the whole shot with the change already made in them. At least one value must be different from before. Leave the other values as they are.
A change of feeling, such as angrier, quieter or sadder, changes the direction of the line and the strength. The words stay the same unless the user asks for other words."""


def _ask(sarvam, name, schema, messages, build, max_tokens):
    """`build` turns the answer into (result, problems). A wrong answer gets one more try, with the list of problems.

    An answer that was cut off says nothing about the plan, so it is simply asked for again, at most twice.
    """
    result, problems, wrong, cut_off = None, [], 0, 0
    while wrong < 2:
        try:
            answer = sarvam.write(messages, name, schema, max_tokens)
        except Unfinished:
            cut_off += 1
            if cut_off > 2:
                raise
            continue
        try:
            result, problems = build(answer)
        except (KeyError, TypeError, IndexError, AttributeError, ValueError):
            problems = ["The answer does not follow the JSON format."]
        if not problems:
            return result
        wrong += 1
        messages = [*messages, {"role": "assistant", "content": json.dumps(answer, ensure_ascii=False)},
                    {"role": "user", "content": "Correct these problems and send the whole answer again:\n- " + "\n- ".join(problems)}]
    raise PlanError(problems, result)


def _name_id(name, taken):
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    plain = re.sub(r"[^a-z0-9]+", "_", plain).strip("_")[:24]
    if not formats.is_id(plain):
        plain = "character"
    return plain if plain not in taken else f"{plain}_{len(taken) + 1}"


def _shot(raw, shot_id, people, line=None, **more):
    """The full shot: the app adds the ID, and the target of each attack is always the other character."""
    actions = []
    for action in raw["actions"]:
        others = [p for p in people if p != action["who"]]
        attack = CATALOGUE["moves"][action["move"]]["kind"] == "attack"
        actions.append({"who": action["who"], "move": action["move"], "start": round(action["start"], 2), "target": others[0] if attack and others else None})
    return {**formats.SHOT_DEFAULTS, "id": shot_id, "line": line, "camera": raw["camera"], "actions": actions, "effects": list(dict.fromkeys(raw["effects"])),
            "seconds": round(raw["seconds"], 2), "strength": round(raw["strength"], 2), **more}


def _answers(actions):
    """Nobody blocks their own attack. When only one character attacks, the block, dodge or hit belongs to the other one."""
    attacks = [action for action in actions if action["target"]]
    if len({attack["who"] for attack in attacks}) != 1:
        return actions
    attacker, other = attacks[0]["who"], attacks[0]["target"]
    answers = [action for action in actions if CATALOGUE["moves"][action["move"]]["kind"] in ("defence", "reaction")]
    wrong = [action for action in answers if action["who"] == attacker]
    if len(wrong) < len(answers):  # the other one answers already
        return [action for action in actions if action not in wrong]
    return [{**action, "who": other} if action in wrong else action for action in actions]


def _places(line_ids, fights, long):
    """The shape of the film: an opening, talk, a first exchange in the middle, talk, the final fight, the last words."""
    middle, late = (len(line_ids) + 1) // 2 - 1, max(0, len(line_ids) - 2)
    slots = ["opening"]
    for number, line in enumerate(line_ids):
        slots.append(line)
        if fights and number == middle:
            slots += [f"fight_{n}" for n in range(1, 4 if long else 3)]
        if fights and number == late:
            slots.append("final_fight")
    return slots


def speaking_seconds(text):
    """A first guess, until the real voice is made. The pilot clips took about 0.3 seconds for each word."""
    return round(min(formats.MAX_SHOT, max(2.0, len(text.split()) * 0.4 + 1.2)), 2)


def _fit(shots, max_seconds):
    """Shorten the shots without speech, evenly and never below 1.5 seconds, when the film is a little too long."""
    silent = [shot for shot in shots if not shot["line"]]
    over = sum(shot["seconds"] for shot in shots) - max_seconds
    spare = sum(max(0, shot["seconds"] - 1.5) for shot in silent)
    if 0 < over <= spare:
        for shot in silent:
            old = shot["seconds"]
            shot["seconds"] = math.floor((old - max(0, old - 1.5) * over / spare) * 100) / 100
            for action in shot["actions"]:
                action["start"] = round(action["start"] * shot["seconds"] / old, 2)
    return shots


def _one_person(description):
    """105B sometimes adds the other character to a description. Only the first person is meant."""
    return re.split(r"(?<=[.;,]) +(?=An? (?:old |young )?(?:man|woman|boy|girl)\b)", description.strip())[0].rstrip(" ;,")


def write_script(sarvam, idea, max_seconds=30.0, languages=("hi-IN", "mr-IN")):
    """Story in English, then the words in one language at a time, then the shots.

    Asked for everything at once, 105B mixed up Hindi and Marathi and reused lines.
    """
    most = max(2, round(max_seconds / 6))

    def build_story(answer):
        characters, lines = [], []
        for person, language in zip(answer["characters"], languages, strict=True):
            characters.append({"id": _name_id(person["name"], [c["id"] for c in characters]), "name": person["name"].strip(),
                               "language": language, "description": _one_person(person["description"])})
        for number, line in enumerate(answer["lines"], 1):
            lines.append({"id": f"line_{number:02}", "who": characters[int(line["who"]) - 1]["id"], "direction": line["direction"],
                          "sound": line["sound"], "text": line["meaning"], "meaning": line["meaning"]})
        style = answer["style"] if answer["style"] in CATALOGUE["styles"] else None
        story = {"title": answer["title"], "story": answer["story"], "style": style, "characters": characters, "lines": lines}
        twins = ["Give each character a different name."] if len({c["name"].lower() for c in characters}) < len(characters) else []
        return story, twins + formats.check_characters(characters) + formats.check_lines(lines, [c["id"] for c in characters])

    story = _ask(sarvam, "story", formats.story_schema(len(languages), max(1, most - 1), most), [
        {"role": "system", "content": WRITER_RULES},
        {"role": "user", "content": f"Write {len(languages)} character(s) and {max(1, most - 1)} to {most} lines.\nThe idea:\n{idea}"}], build_story, 1200)
    characters, lines = story["characters"], story["lines"]

    for person in characters:
        own = [line for line in lines if line["who"] == person["id"]]
        if own and person["language"] != "en-IN":
            words = _translate(sarvam, story, person, own)
            for line in own:
                line["text"] = words[line["id"]]

    script = {"title": story["title"], "style": story["style"], "characters": characters, "lines": lines}
    people, ids = [c["id"] for c in characters], [line["id"] for line in lines]

    slots = _places(ids, fights=len(people) > 1, long=max_seconds >= 40)
    by_id = {line["id"]: line for line in lines}

    def build_shots(answer):
        shots, problems = [], []
        for number, slot in enumerate(slots, 1):
            line = by_id.get(slot)
            more = {"seconds": speaking_seconds(line["text"])} if line else {}
            shots.append(_shot(answer[slot], f"shot_{number:02}", people, line and line["id"], **more))
            if "fight" in slot and not any(action["target"] for action in shots[-1]["actions"]):
                problems.append(f"{slot}: this shot needs an attack.")
            if "fight" in slot:
                shots[-1]["actions"] = _answers(shots[-1]["actions"])
            before = shots[-2]["camera"] if number > 1 else None
            if "fight" in slot and (shots[-1]["camera"] not in FIGHT_CAMERAS or shots[-1]["camera"] == before):
                shots[-1]["camera"] = next(camera for camera in FIGHT_CAMERAS if camera != before)
        shots = _fit(shots, max_seconds)
        return {**script, "shots": shots}, problems + formats.check_shots(shots, ids, people, max_seconds)

    listing = "\n".join(f"{slot}: {by_id[slot]['who']} says, {by_id[slot]['direction']}: {by_id[slot]['meaning']}" if slot in by_id else slot for slot in slots)
    try:
        return _ask(sarvam, "shots", formats.shots_schema(people, slots), [
            {"role": "system", "content": DIRECTOR_RULES},
            {"role": "user", "content": f"Story: {story['story']}\nCharacters: {', '.join(people)}\nPlaces in the film:\n{listing}"}], build_shots, 2500)
    except PlanError as error:
        raise PlanError(error.problems, error.plan or {**script, "shots": []}) from None


def _translate(sarvam, story, person, own):
    language = formats.LANGUAGES[person["language"]]
    wanted = [line["id"] for line in own]

    def build(answer):
        words = {line: answer[line][language.lower()].strip() for line in wanted}
        return words, [f"{line}: write the words of this line in {language}." for line in wanted if not formats.in_script(words[line], person["language"])]

    listing = "\n".join(f"{line['id']} ({line['direction']}): {line['meaning']}" for line in own)
    return _ask(sarvam, "words", formats.words_schema(wanted, language), [
        {"role": "system", "content": f"You write film dialogue in {language}. Write only {language}, in its native script. Use everyday spoken {language}, "
         "as a native speaker would say it in that moment. Do not translate word by word. Keep each line at most 9 words. "
         "Write the complete words of every line. Answer only in the given JSON format."},
        {"role": "user", "content": f"Scene: {story['story']}\nSpeaker: {person['name']}, {person['description']}\nLines:\n{listing}"}], build, 600)


def apply_script(project, script, idea):
    """A new project dict with the script in it. Characters that keep their ID keep their looks.
    When the idea asks for no style, the film keeps the one it has."""
    made = {c["id"]: c.get("source") for c in project["characters"]}
    characters = [{**c, "source": made.get(c["id"])} for c in script["characters"]]
    style = script.get("style") or project.get("style", formats.DEFAULT_STYLE)
    return {**project, "title": script["title"], "style": style, "idea": idea, "characters": characters, "lines": script["lines"], "shots": script["shots"]}


def _with(items, new):
    return [new if item["id"] == new["id"] else item for item in items]


def change_line(project, line_id, **changes):
    """The project with one line changed. A line whose words or acting changed loses its old voice."""
    old = next(line for line in project["lines"] if line["id"] == line_id)
    new = {**old, **changes}
    if any(old.get(k) != new.get(k) for k in ("text", "direction", "sound", "who")):
        new["take"] = None
    return {**project, "lines": _with(project["lines"], new)}


def apply_edit(project, edit):
    """The project after an approved edit."""
    changed = {**project, "shots": _with(project["shots"], edit["shot"])}
    return change_line(changed, edit["shot"]["line"], **edit["new_line"]) if edit["new_line"] else changed


def propose_edit(sarvam, project, shot_id, wish):
    """{"summary", "shot", "new_line"} for one shot. Nothing is applied until the user approves."""
    shot = full_shot(next(s for s in project["shots"] if s["id"] == shot_id))
    line = next((l for l in project["lines"] if l["id"] == shot["line"]), None)
    people = [c["id"] for c in project["characters"]]

    def build(answer):
        new = {k: answer["line"][k] for k in spoken} if line else None
        edit = {"summary": answer["summary"], "shot": _shot(answer["shot"], shot_id, people, shot["line"], line_start=shot["line_start"]), "new_line": new if new != spoken else None}
        if edit["shot"] == shot and not edit["new_line"]:
            return edit, ["Nothing has changed. Apply what the user asks to the shot or to its line."]
        after = apply_edit(project, edit)
        return edit, (formats.check_lines(after["lines"], people)
                      + formats.check_shots(after["shots"], [l["id"] for l in after["lines"]], people, project["max_seconds"]))

    now = {k: v for k, v in shot.items() if k not in ("id", "line", "line_start")}
    spoken = {k: line[k] for k in ("direction", "sound", "meaning", "text")} if line else None
    language = next((formats.LANGUAGES[c["language"]] for c in project["characters"] if line and c["id"] == line["who"]), None)
    return _ask(sarvam, "edit", formats.edit_schema(people, line is not None), [
        {"role": "system", "content": f"{EDIT_RULES}\n\n{DIRECTOR_RULES}\n\nDirections for a line: {', '.join(CATALOGUE['directions'])}"},
        {"role": "user", "content": f"Characters: {', '.join(people)}\nThe shot now: {json.dumps(now, ensure_ascii=False)}\n"
         f"Its line now{', spoken by ' + line['who'] if line else ''}: {json.dumps(spoken, ensure_ascii=False)}" + (f" The words must stay in {language}." if language else "") + f"\nThe user asks: {wish}"}], build, 700)


def choose_parts(sarvam, description):
    """Character maker choices. Returns {"parts": ..., "not_available": [{"asked", "nearest"}]}."""
    menu = CATALOGUE["parts"]
    options = "\n".join(f"{slot}: " + ", ".join(f"{k} ({v['label']})" for k, v in menu[slot].items()) for slot in ("body", "hair", "outfit", "pieces"))
    sliders = "\n".join(f"{name}: {s['min']} to {s['max']}, normal is {s['default']}" for name, s in menu["sliders"].items())

    def build(answer):
        missing = [{"asked": w["wish"], "nearest": w["nearest"]} for w in answer["wishes"] if w["expressed_by"] == "nothing"]
        parts = answer["parts"]
        if not any(w["expressed_by"] == "skin_colour" for w in answer["wishes"]):
            parts = {**parts, "skin_colour": menu["colours"]["skin_colour"]["default"]}  # left alone, 105B makes everybody pale
        return {"parts": parts, "not_available": missing}, formats.check_parts(parts)

    return _ask(sarvam, "parts", formats.parts_schema(), [
        {"role": "system", "content": "You turn a description of an anime character into choices from a fixed parts list.\n"
         "First go through the description and list every single wish in it. expressed_by is the slot, slider or colour that can really show it. "
         "It is \"nothing\" for anything the list cannot show, such as an eye shape, a look on the face, a scar, a tattoo, a weapon or wings. "
         "nearest is what you choose instead, in a few English words.\n"
         "Then choose the parts. Add a piece only if the description asks for it or clearly suggests it. "
         "Colours are natural-looking hex codes such as #a3262a, never pure red, white or black. Eyes are brown, grey, green or blue unless described. Skin tones are realistic. "
         "Sliders stay at normal unless the description asks for it.\n" + options + "\n" + sliders},
        {"role": "user", "content": description}], build, 900)
