"""Local Idea director. The interview is independent of the open screenplay."""
import math
import re
from copy import deepcopy

from ..shared import formats
from ..shared.job import digest
from .characters import default_parts

RENDER_VERSION = 6
FITTING = dict(orbit_flatness=.68, spring=1., coat_ease_mm=22)

QUESTIONS = {
    "cast": ("Who is in the scene? Separate names with commas.", ["Rei", "Rei, Noor"]),
    "place": ("Where do we find them?", ["Bridge", "Forest", "City gate", "Theatre"]),
    "feeling": ("What should the first reaction reveal?", ["Relief", "Suspicion", "Fear", "Wonder"]),
    "design": ("What do they wear? Use one description per role, separated by semicolons.",
               ["Scarf", "Raincoat", "Gold brooch", "Six wings"]),
    "ending": ("What changes at the end?", ["A smile", "A retreat", "A wave"]),
}
DEFAULTS = dict(cast="Rei", place="Hill shrine", feeling="Wonder", design="Scarf", ending="A smile")
PLACES = ("night market", "wind farm", "clock shop", "clock tower", "city gate", "forest", "bridge",
          "theatre", "stage", "river", "port", "shrine", "station", "courtyard", "doorway", "mountain")
MOODS = {"happy": "smile|relief|joy|happy|grin", "fear": "fear|nervous|afraid|slip|fall",
         "angry": "rage|angry|fury", "sad": "tears|sad|grief", "confused": "suspici|doubt|unsure",
         "shout": "wonder|surprise|recogniz|shock"}
MOVES = {"run": "sprint|race|run", "walk": "walk|step", "bow": "bow", "recoil": "retreat|recoil|slip",
         "wave": "wave", "offer": "offer|lift|raise|reach", "think": "suspic|doubt|ponder",
         "wonder": "wonder|shock", "sway": "dance|sway", "jump": "jump|leap", "guard": "brace|guard"}


def match(text, choices, default=None):
    return next((k for k, pattern in choices.items() if re.search(r"\b(?:" + pattern + ")", text, re.I)), default)


def interview(prompt, languages, style=None, limit=None, cast=(), previous=None):
    if not prompt.strip():
        raise ValueError("Describe a scene first.")
    found = {}
    names = re.findall(r"\b[A-Z][a-z]{1,20}\b", prompt)
    names = list(dict.fromkeys(n for n in names if n.lower() not in
                 "the then from on in at after before under two one her his she he they rain as finally and".split()))
    for role in re.findall(r"\b(?:her|his|their) (brother|sister|friend|father|mother)\b", prompt, re.I):
        if role.title() not in names:
            names.append(role.title())
    if cast or names:
        found["cast"] = ", ".join(c["name"] for c in cast) or ", ".join(names)
    if place := next((w for w in PLACES if w in prompt.lower()), None):
        found["place"] = place
    features = re.findall(r"\b(?:raincoat|brooch|(?:(?:\d+|two|four|six|eight)[ -])?wings?|scarf|armour|cape|horns?|tail)\b",
                          prompt.lower())
    if features:
        found["design"] = " ".join(dict.fromkeys(features))
    if mood := match(prompt, MOODS):
        found["feeling"] = mood
    if re.search(r"\b(smiles?|waves?|leaves?|finally|escapes?|retreats?|ends?|wins?|catches|returns?)\b", prompt, re.I):
        found["ending"] = re.split(r"[.!?\n]+", prompt.strip(" .!?\n"))[-1].strip()
    if previous:
        style = style or previous["style"]
    return dict(prompt=prompt.strip(), languages=languages, style=style, limit=limit, roles=list(cast),
                inferred=found, answers=dict((previous or {}).get("answers", {})), delegated=False)


def question(data):
    if not data["delegated"]:
        for key in QUESTIONS:
            if key not in data["answers"] and key not in data["inferred"]:
                return key


def answer(data, key, value, replace=False):
    value = value.strip()
    if key not in QUESTIONS or len(value) > 500:
        raise ValueError("Choose a question and keep answers under 500 characters.")
    old = {**data["inferred"], **data["answers"]}.get(key)
    if old and old != value and not replace:
        raise ValueError(f"Confirm replacing {old!r} with {value!r}.")
    data["answers"][key] = value


def identity(name):
    return "d_" + digest(name.strip().casefold())[:12]


def actor(name, design, language, index):
    seed = int(digest(name)[:6], 16)
    male = bool(re.search(r"\b(man|male|boy|brother)\b", design, re.I))
    parts = default_parts()
    palette = ["#144456", "#831e46", "#304069", "#cd6138", "#396e73", "#523063"]
    hair = match(design, {"twin_buns": "buns", "curls": "curl", "topknot": "topknot|bun",
                          "hair_male": "short", "hair_female": "long"}, "hair_male" if male else "hair_female")
    parts.update(body="male" if male else "female", hair=hair,
                 outfit="outfit_4" if male or "coat" in design else "outfit_1",
                 pieces=[p for p in formats.CATALOGUE["parts"]["pieces"] if p.replace("_", " ") in design.lower()],
                 eye_colour=["#4aaac1", "#ca7737", "#8362ba", "#30987c"][seed % 4],
                 hair_colour=match(design, {"#dac5a9": "blond", "#b1b7cd": "silver", "#813448": "auburn",
                                            "#262139": "black"}, ["#32243d", "#452132", "#19273b"][seed % 3]),
                 outfit_colour=match(design, {"#c84136": "red", "#1e5884": "blue", "#e7a332": "yellow",
                                              "#297870": "green", "#faf0cf": "white"}, palette[seed % len(palette)]),
                 skin_colour=["#f8c4a5", "#c68058", "#f3af8e", "#e1a27e"][(seed // 4) % 4],
                 piece_colour="#e7ab57" if index else "#ed5046", height=1.025 if male else .98,
                 sweep=(seed % 11 - 5) / 10, opening=.85 + seed % 4 * .05, jaw=.86 + seed % 5 * .06,
                 wave=.25 + seed % 4 * .18, volume=1.06, tilt=.12 if male else -.12)
    # Use the existing sculpt tool when the slot catalogue has no suitable part.
    for feature, anchor, points, colour in (
        ("horn", "head", [[6,0,8],[10,3,15],[8,6,21]], "#f6dbb4"),
        ("tail", "hips", [[0,8,1],[0,26,-4],[3,34,13]], parts["hair_colour"]),
    ):
        if feature in design:
            shape = dict(anchor=anchor, start=points[0], bend=points[1], end=points[2],
                         width=2.1, tip=.25, thickness=.85, colour=colour, mirror=feature=="horn")
            if not formats.check_sculpt([shape]):
                parts.setdefault("sculpt", []).append(shape)
    return dict(id=identity(name), name=name, language=language, description=design, source=dict(type="maker", parts=parts))


def location(name):
    kind = match(name, {"canal": "market|river|port|canal", "clock": "clock|workshop", "stage": "stage|theatre|curtain",
                        "ridge": "farm|mountain|wind", "gate": "gate|doorway", "woods": "forest|woods"}, "bridge")
    layers = []

    def row(shape, colour, x, depth, z, h, width, span=0, count=1):
        layers.append(dict(kind=shape, colour=colour, x=x, depth=depth, base=z, height=h,
                           width=width, span=span, count=count))

    dark = kind in ("canal", "clock", "stage")
    row("moon" if dark else "sun", "#fff5c8", -3, 23, 2, 2.1, 2.1)
    row("peak", "#393d68" if dark else "#857799", 0, 21, 0, 5, 8, 38, 9)
    if kind == "canal":
        row("pagoda", "#243260", 0, 15, 0, 6, 3.5, 32, 6)
        row("house", "#3f325d", 0, 9, 0, 3, 2.6, 27, 10)
        row("cloud", "#654679", 0, 19, 3, 1.7, 6, 36, 10)
    elif kind in ("clock", "stage"):
        row("wall", "#321f3a" if kind == "clock" else "#692448", 0, 7, 0, 7, 20)
        row("column", "#834550", 0, 5, 0, 6, .28, 14, 8)
        row("lantern", "#ffb35a", 0, 4, 2.15, .25, .16, 13, 20)
    elif kind in ("woods", "gate"):
        row("pine", "#285267", 0, 8, 0, 5, 2.4, 26, 17)
        if kind == "gate":
            row("arch", "#c24c39", 0, 4, 0, 3.1, 3)
    else:
        row("cloud", "#f9dfc8", 0, 16, 3, 1.4, 5, 30, 7)
        row("peak" if kind == "ridge" else "tower", "#535472", 0, 11, 0, 2.2, 3, 32, 15)
        row("beam", "#343450", 0, 4, .88, .11, 20)
        row("column", "#343450", 0, 4, 0, .88, .1, 20, 16)
    return dict(kind=kind, season="summer", weather="clear", damage=False, objects={},
                set=dict(name=name, sky="#101437" if dark else "#4278aa", horizon="#94486c" if dark else "#ffbc81",
                         surface="metal" if kind == "canal" else "wood" if dark else "stone", ground="#393451" if dark else "#777088",
                         sun=-64 if dark else 42, shade=1.02, ink=.82, layers=layers))


def plan(data, library=None):
    if question(data):
        raise ValueError("Answer the next question or delegate.")
    prompt = data["prompt"]
    chosen = {**data["inferred"], **{k: v for k, v in data["answers"].items() if v}}
    choices = {**DEFAULTS, **chosen}
    names = [s.strip() for s in choices["cast"].split(",") if s.strip()]
    if not 1 <= len(names) <= 16:
        raise ValueError("Use 1 to 16 named roles. Split larger ensembles into scenes.")
    designs = choices["design"].lower().split(";")
    roles = {identity(c["name"]): c for c in data["roles"]}
    library = library or {}
    cast = []
    for i, name in enumerate(names):
        lang = data["languages"][min(i, len(data["languages"]) - 1)]
        design = designs[min(i, len(designs)-1)].strip()
        person = deepcopy(roles.get(identity(name)) or library.get(identity(name)))
        if not person:
            person = actor(name, design, lang, i)
        elif "design" in chosen and design and person.get("description") != design:
            # Tailor a draft without replacing the saved identity or rebuilding its face.
            if (person.get("source") or {}).get("type") != "maker":
                raise ValueError(f"Revise {name} in Characters before changing this existing design.")
            parts = person["source"]["parts"]
            new = actor(name, design, lang, i)["source"]["parts"]
            for key in ("pieces", "piece_colour"):
                parts[key] = new[key]
            if "raincoat" in design:
                parts["outfit"] = new["outfit"]
            if re.search(r"\b(red|blue|green|white|yellow)\b", design):
                parts["outfit_colour"] = new["outfit_colour"]
            if "sculpt" in new:
                shapes = parts.setdefault("sculpt", [])
                shapes.extend(shape for shape in new["sculpt"] if shape not in shapes)
            person["description"] = design
        if person["source"]["type"] == "maker":
            person.setdefault("fitting", FITTING.copy())
        cast.append(dict(person, language=lang))
    style = data["style"] or match(prompt, {k: k for k in formats.CATALOGUE["styles"]},
                                   match(prompt, {"impact": "run|race|fight", "waterlight": "rain|water",
                                                  "nocturne": "night|dark"}, "jewel"))
    places = {}
    beats = [s.strip() for s in re.split(r"[.!?\n]+", prompt) if s.strip()]
    if len(beats) == 1:
        beats.append(choices["feeling"])
    if choices["ending"] not in beats:
        beats.append(choices["ending"])
    shots = []
    events = []
    here = choices["place"]
    for i, beat in enumerate(beats):
        if "place" not in data["answers"]:
            here = next((w for w in PLACES if w in beat.lower()), here)
        place = identity(here)
        if place not in places:
            places[place] = deepcopy(library.get("place/" + place) or location(here))
        if re.search(r"\b(?:broken|ruined|damaged|destroyed|repaired|rebuilt)\s+(?:railing|gate|bridge|wall)\b", beat, re.I):
            damaged = not re.search(r"\b(?:repaired|rebuilt)\b", beat, re.I)
            events.append(dict(place=place, time=i+1, change=dict(damage=damaged)))
        present = [c["id"] for c in cast if re.search(r"\b" + re.escape(c["name"]) + r"\b", beat, re.I)]
        present.sort(key=lambda key: beat.casefold().index(next(c["name"] for c in cast if c["id"] == key).casefold()))
        visible = present or [c["id"] for c in cast]
        focus = visible[0]
        move = match(beat, MOVES)
        gesture = match(beat, {"catch": "catch|grasp|grab|clasp hands", "pin": "pin|fasten",
                               "turn": "turn|recogniz|glance|look away", "cross": "cross|drift|float"}, "rest")
        if gesture in ("catch", "pin") and len(cast) > 1:
            visible = present[:2] if len(present) > 1 else [focus, next(c["id"] for c in cast if c["id"] != focus)]
        mood = match(beat, MOODS, match(choices["feeling"], MOODS, "neutral") if not i else "neutral")
        if i == 0 and data["answers"].get("feeling"):
            mood = match(choices["feeling"], MOODS, mood)
        camera = "wide_two" if not i else "push_in_slow" if i == len(beats)-1 else "close_up"
        if mood == "fear" and not move:
            camera = "push_in_gentle"
        if move == "run":
            camera = "low_side_track"
        elif gesture in ("catch", "pin", "cross"):
            camera = "drift_slight"
            move = None
        marks = {k: dict(x=(n - (len(visible)-1)/2) * (.65 if gesture == "pin" else .99 if gesture == "catch" else 1.19),
                         y=0, yaw=18 if n == 0 else -25) for n, k in enumerate(visible)}
        actions = []
        if move:
            for n, k in enumerate(visible if move == "run" else [focus]):
                actions.append(dict(who=k, move=move, start=0))
                if move == "run":
                    marks[k].update(yaw=90, x=1.8 - n * 1.1, y=.36 * n)
        if gesture == "catch":
            marks[visible[0]]["yaw"] = 58
            marks[visible[-1]]["yaw"] = -58
        if gesture == "pin":
            marks[visible[0]]["yaw"] = 74
        prop = "lantern" if "lantern" in beat.lower() else None
        if prop:
            camera = "orbit"
        frames = 24 + min(24, len(beat.split()) * 2) + (12 if gesture in ("turn", "pin", "cross") else 0)
        if move == "walk" and places[place]["kind"] == "gate":
            marks[focus]["yaw"] = 0
            frames, camera = 76, "wide_two"
        quote = re.search(r'["“]([^"”]+)["”]',beat)
        if quote:
            frames = max(frames,24 + 8*len(quote[1].split()))
        shots.append(dict(id=f"s{i+1:02}", beat=beat, place=place, story_time=i+1, local={},
                          frames=frames, camera=camera, visible=visible, focus_on=focus, marks=marks,
                          expressions={focus: mood}, actions=actions, look=style, dialogue=quote[1] if quote else "",
                          performance=gesture, prop=prop, gaze=.65 if mood != "sad" else -.5, turn=60 if gesture == "turn" else 9,
                          correction=True, effects=[]))
    if re.search(r"\brain", prompt, re.I):
        for shot in shots:
            shot["local"]["weather"] = "rain"
    if data["limit"] is not None and sum(s["frames"] for s in shots) > data["limit"] * formats.FPS:
        raise ValueError(f"The beats exceed {data['limit']} seconds. Split before {shots[len(shots)//2]['beat']!r} or choose unlimited timing.")
    return dict(story=prompt, title=beats[0][:65], choices=choices, assumptions={k: v for k, v in DEFAULTS.items() if k not in chosen},
                style=style, cast=cast, places=places, events=events, shots=shots, limit=data["limit"])


def resolve(place, past, events, shot):
    state = deepcopy(place)
    changes = sorted([e for e in past + events if e["place"] == shot["place"] and e["time"] <= shot["story_time"]],
                     key=lambda e: e["time"])
    for patch in [e["change"] for e in changes] + [shot["local"]]:
        if not isinstance(patch, dict) or set(patch) - {"weather", "season", "damage", "objects"}:
            raise ValueError("Change weather, season, damage or object positions only.")
        for field, value in patch.items():
            if field == "objects":
                state[field].update(value)
            else:
                state[field] = value
    if (state["weather"] not in ("rain", "clear") or state["season"] not in ("winter", "summer", "spring", "autumn")
            or type(state["damage"]) is not bool or len(state["objects"]) > 32):
        raise ValueError("Check weather, season, damage and objects.")
    for name, xyz in state["objects"].items():
        if not formats.is_id(name) or len(xyz) != 3 or not all(formats.is_number(v) and abs(v) <= 30 for v in xyz):
            raise ValueError("Give each prop a short ID and [x, y, z] within 30 metres.")
    setting = state["set"]
    if state["damage"]:
        for layer in setting["layers"]:
            if layer["kind"] in ("arch", "beam", "wall"):
                layer.update(kind="rock", height=.55, width=1.2, count=5, span=4)
    if state["season"] != "summer":
        setting["ground"] = {"winter": "#cee3eb", "autumn": "#ac5337", "spring": "#669173"}[state["season"]]
        if state["season"] == "winter":
            setting["surface"] = "snow"
    return state


def wings(count, half_width=.48):
    """Sweep all six tapered panels through a one metre doorway, in metres."""
    if count != 6:
        raise ValueError("Available rig: six wings. Revise the design or keep the draft for custom modelling.")
    attempts = []
    for fold in (48, 78, 84):
        clearance = float("inf")
        for frame in range(41):
            amount = min(1., frame / 10, (40 - frame) / 6)
            for row in range(3):
                angle = math.radians((fold + 2 * row) * amount)
                span = .16 + (.72 - row * .06) * math.cos(angle) + .04
                if 10 <= frame <= 34:
                    clearance = min(clearance, half_width - span)
        attempts.append(dict(fold=fold, clearance=round(clearance, 4), poses=41))
        if clearance >= .02:
            break
    if clearance < .02:
        raise ValueError(f"Wing tips at doorway frame 14: {attempts}. Widen the doorway or shorten the panels.")
    return attempts


def designs(cast):
    result = {}
    for person in cast:
        description = person.get("description", "").lower()
        spec = dict(coat="raincoat" in description, jewel="brooch" in description)
        if person["source"]["type"] == "maker":
            fitting = person.get("fitting", {})
            if not isinstance(fitting, dict) or fitting.keys() - FITTING.keys():
                raise ValueError("Use orbit_flatness, spring and coat_ease_mm for fitting.")
            spec.update({**FITTING, **fitting})
            for field, lo, hi in (("coat_ease_mm", 10, 55), ("orbit_flatness", 0, .8), ("spring", 0, 1)):
                if not formats.is_number(spec[field]) or not lo <= spec[field] <= hi:
                    raise ValueError(f"Choose {field} between {lo} and {hi}.")
        if "wing" in description:
            spec["tests"] = wings(6 if re.search(r"\b(six|6)[ -]wing", description) else 0)
        result[person["id"]] = spec
    return result


def compile_cut(plan, past=()):
    """Only shot dependencies enter the renderer. No private library or interview in job.json."""
    project = dict(formats.new_project(plan["title"]), style=plan["style"], characters=deepcopy(plan["cast"]))
    if not all((c.get("source") or {}).get("type") in ("maker", "build", "design") for c in project["characters"]):
        raise ValueError("Local director supports built rigs. Use Characters for imported models.")
    if not 1 <= len(project["characters"]) <= 16 or not plan["shots"]:
        raise ValueError("Use 1 to 16 actors and at least one shot.")
    if plan["limit"] is not None and (not formats.is_number(plan["limit"]) or plan["limit"] <= 0):
        raise ValueError("Choose a positive film length or leave it unlimited.")
    project["max_seconds"] = plan["limit"]
    for person in project["characters"]:
        if person["source"]["type"]=="maker":
            person["source"]["parts"] = {**default_parts(), **person["source"]["parts"]}
    specs = designs(project["characters"])
    workshop = {c["id"] for c in project["characters"] if c["source"]["type"] != "maker"}
    for key, place in plan["places"].items():
        if not formats.is_id(key):
            raise ValueError("Use a short ID for each place.")
        if place["kind"] not in ("bridge","gate","stage","ridge","woods","canal","clock"):
            raise ValueError("Choose bridge, gate, stage, ridge, woods, canal or clock as a base set.")
        problems = formats.check_setting(place["set"])
        if problems:
            raise ValueError(problems[0])
    for event in plan["events"]:
        if not formats.is_number(event["time"]):
            raise ValueError("Give each world change a numeric story time.")
        resolve(plan["places"][event["place"]], [], [], dict(place=event["place"], story_time=0, local=event["change"]))
    directions = {}
    pins = [(s["story_time"], s["visible"][-1]) for s in plan["shots"] if s["performance"] == "pin"]
    for shot in plan["shots"]:
        state = resolve(plan["places"][shot["place"]], list(past), plan["events"], shot)
        if shot.get("prop") not in (None,"lantern"):
            raise ValueError("Available hand prop: lantern. Place simple set props under objects.")
        if (type(shot["frames"]) is not int or not formats.is_number(shot["turn"]) or abs(shot["turn"]) > 85
                or not formats.is_number(shot["gaze"]) or abs(shot["gaze"]) > 1
                or shot["performance"] not in ("turn", "catch", "pin", "cross", "rest")
                or type(shot["correction"]) is not bool or not isinstance(shot["dialogue"], str)):
            raise ValueError("Check integer frames, turn (±85°), gaze (±1), correction and performance.")
        if shot["performance"] in ("pin", "catch") and len(shot["visible"]) != 2:
            raise ValueError("Stage this interaction with two visible actors.")
        if (shot["performance"] in ("pin", "catch") and workshop.intersection(shot["visible"])
                or shot.get("prop") and shot["focus_on"] in workshop):
            raise ValueError("Hand contact requires maker rigs. Choose another gesture for a Workshop role.")
        effects = list(shot["effects"])
        if state["weather"] == "rain" and "rain" not in effects:
            effects.append("rain")
        row = {k: shot[k] for k in ("id", "story_time", "camera", "focus_on", "visible", "marks", "actions", "expressions", "look")}
        project["shots"].append(dict(row, seconds=shot["frames"]/24, cinematic=True, effects=effects))
        controls = {k: shot[k] for k in ("performance", "turn", "gaze", "correction", "dialogue")}
        wardrobe = {k: dict(specs[k]) for k in shot["visible"]}
        for time, recipient in sorted(pins, reverse=True):
            if recipient in wardrobe:
                wardrobe[recipient]["jewel"] = shot["story_time"] > time
        directions[shot["id"]] = dict(controls, prop=shot.get("prop"), world=state, wardrobe=wardrobe, version=RENDER_VERSION)
    total = sum(s["frames"] for s in plan["shots"])
    if plan["limit"] is not None and total > formats.FPS * plan["limit"]:
        raise ValueError(f"{total} frames exceed the limit. Split before {plan['shots'][len(plan['shots'])//2]['id']} or revise timing.")
    problems = formats.check_project(project)
    if problems:
        raise ValueError("\n".join(problems))
    return project, directions


def timeline(shots):
    start = 0
    for shot in shots:
        yield start, start + shot["frames"], shot
        start += shot["frames"]


def changes(old, new, past=()):
    before, after = compile_cut(old, past), compile_cut(new, past)

    def rows(cut, compiled):
        project, controls = compiled
        cast = {c["id"]: c for c in project["characters"]}
        return {s["id"]: (a, b, s, controls[s["id"]], [cast[k] for k in s["visible"]])
                for a, b, s in timeline(cut["shots"])}
    left, right = rows(old, before), rows(new, after)
    return [k for k in dict.fromkeys([*left, *right]) if left.get(k) != right.get(k)]


def design_review(cast):
    """Search the maker catalogue, sculpt anchors and tested motion recipes locally."""
    report = []
    for person in cast:
        name = person["name"]
        if (person.get("source") or {}).get("type") != "maker":
            report.append(f"{name} uses an existing design. New tailoring needs a maker rig.")
            continue
        description = person.get("description", "").lower()
        supported = set("male female man woman girl boy long short hair blond silver black auburn curls buns topknot red blue green yellow white scarf cape belt gloves shoulder armour raincoat brooch six 6 wings horns horn tail and a with in".split())
        supported.update(formats.CATALOGUE["parts"]["pieces"])
        other = sorted(set(re.findall(r"[\w]+", description)) - supported)
        if other:
            report.append(f"{name} · no verified part or sculpt for {', '.join(other)}. Review the nearest maker design.")
        if "wing" in description:
            try:
                tests = designs([person])[person["id"]]["tests"]
                history = ", ".join(f"{attempt['fold']}° ({attempt['clearance']:+.3f} m)" for attempt in tests)
                report.append(f"{name} · six panels, hinge sweep at doorway {history}. Verify silhouettes on the board.")
            except ValueError as error:
                report.append(f"{name} · {error}")
    return report


def continuity_notes(plan, past):
    """Show the context of each cut, including the story-time state of each set."""
    _, notes = compile_cut(plan, past)
    lines = []
    previous = None
    for start, end, s in timeline(plan["shots"]):
        state = notes[s["id"]]["world"]
        items = ", ".join(f"{key} {xyz}" for key,xyz in state["objects"].items())
        direction = " · flashback" if previous and previous["story_time"] > s["story_time"] else ""
        if previous:
            for actor in set(s["marks"]) & set(previous["marks"]):
                old, new = previous["marks"][actor], s["marks"][actor]
                if previous["place"] == s["place"] and abs(old["x"]-new["x"]) > .75:
                    name = next(c["name"] for c in plan["cast"] if c["id"] == actor)
                    direction += f" · check {name}'s position"
        lines.append(f"{s['id']}  [{start}, {end})  {s['camera']}  ·  time {s['story_time']}  "
                     f"{state['set']['name']}  {state['season']}  {state['weather']}  "
                     f"{'damaged' if state['damage'] else 'intact'} {items}{direction}")
        previous = s
    return lines


def retime(plan, index, frames, keep_length):
    """Balance a fixed cut against neighboring shots, in nearest-first order."""
    draft = deepcopy(plan)
    shot = draft["shots"][index]
    delta = frames - shot["frames"]
    shot["frames"] = frames
    if keep_length:
        for i in sorted(range(len(draft["shots"])), key=lambda i: abs(i-index)):
            if i == index or not delta:
                continue
            nearby = draft["shots"][i]
            change = min(nearby["frames"]-24,max(delta,nearby["frames"]-192))
            nearby["frames"] -= change
            delta -= change
        if delta:
            raise ValueError("The other shots cannot absorb this change. Allow a different running time or split the cut.")
    return draft


def manual_reference():
    """Fixed technical lookup. Never give the HTTP client project data or follow redirects."""
    from http.client import HTTPSConnection, HTTPException
    path = "/manual/en/latest/animation/constraints/transform/limit_rotation.html"
    client = HTTPSConnection("docs.blender.org", timeout=3)
    try:
        client.request("GET", path, headers={"Accept": "text/html"})
        response = client.getresponse()
        if response.status == 200 and b"Limit Rotation" in response.read(196608):
            return "Blender Manual · Limit Rotation. For hinged parts, check local rotation limits on the parent bone. https://docs.blender.org" + path
    except (HTTPException, OSError):
        pass
    finally:
        client.close()
    return "Blender Manual unavailable. The local rig and design remain editable."
