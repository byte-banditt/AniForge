"""A character as a list of choices: what it is, how it is built, its colours and its temperament.

A Sarvam model fills this in from the user's words, the renderer sculpts and rigs it. Every choice comes from a fixed list and
every number has limits, so a design is only ever data. Standard library only: the app, the tests and Blender all import this.
"""

import re

COLOUR = re.compile(r"#[0-9a-fA-F]{6}")

STANCES = {
    "person": "a human being, or somebody who looks human: elf, angel, demon, cat girl",
    "upright": "stands on two legs with arms but is no human: robot, golem, goblin, lizard man, panda who fights like a person",
    "four_legs": "walks on four legs: cat, wolf, horse, bear, dragon, robot dog",
    "bird": "two legs and wings instead of arms: eagle, owl, crane, phoenix",
    "serpent": "a long body without legs: snake, naga, sea serpent, eastern dragon",
    "swimmer": "fish, shark, whale, dolphin. It swims through the air",
    "floating": "hangs in the air without legs: ghost, spirit, drone, jellyfish",
}
# The animal whose bones, proportions and head are nearest. "human" only for a face like a person's.
LIKES = {"four_legs": ("cat", "dog", "fox", "horse", "deer", "bull", "bear", "rabbit", "elephant", "lizard", "dragon"), "bird": ("eagle", "owl", "songbird", "heron", "hen"),
         "serpent": ("snake", "dragon", "lizard"), "swimmer": ("fish", "shark", "whale")}
ANY_HEAD = tuple(dict.fromkeys((*LIKES["four_legs"], *LIKES["bird"], "snake", *LIKES["swimmer"], "human")))
LIKES |= {"person": ("human",), "upright": ANY_HEAD, "floating": ANY_HEAD}

CHOICES = {
    "stance": tuple(STANCES),
    "like": ANY_HEAD,
    "covering": ("skin", "fur", "feathers", "scales", "metal", "stone"),
    "markings": ("none", "stripes", "bands", "spots", "rosettes", "patches", "socks", "points", "ridge"),
    "belly": ("light", "same", "plates"),
    "eyes": ("round", "narrow", "slit", "glowing", "single", "many"),
    "ears": ("none", "pointed", "round", "long", "floppy", "horse", "elephant", "fin", "elf"),
    "horns": ("none", "short", "curved", "swept", "spiral", "antlers", "single"),
    "teeth": ("none", "fangs", "sharp", "tusks"),
    "mane": ("none", "lion", "horse", "crest", "beard", "hair"),
    "back": ("none", "spikes", "plates", "fin", "shell"),
    "wings": ("none", "feathered", "leather", "insect", "mechanical"),
    "tail": ("none", "short", "thin", "tufted", "bushy", "horse", "thick", "feathers", "fish", "stinger"),
    "feet": ("paws", "claws", "talons", "hooves", "boots"),
    "manner": ("steady", "proud", "fierce", "playful", "shy", "heavy", "sly", "graceful", "weary", "mechanical"),
    # People only.
    "body": ("woman", "man", "girl", "boy"),
    "hair": ("ponytail", "long", "bob", "short", "spiky", "bun", "twin_tails", "bald"),
    "outfit": ("long_coat", "jacket", "kurta", "robe", "armour", "dress"),
}
WEAR = ("collar", "scarf", "armour")
# lowest, highest, normal
SLIDERS = {
    "size": (.25, 2.6, 1.0), "bulk": (.6, 1.6, 1.0), "legs": (.55, 1.4, 1.0), "length": (.7, 1.5, 1.0), "neck": (.6, 1.6, 1.0), "head": (.75, 1.6, 1.0),
    "muzzle": (.5, 1.5, 1.0), "eye_size": (.6, 1.6, 1.0), "ear_size": (.5, 1.8, 1.0), "horn_size": (.5, 1.8, 1.0), "tail_length": (.4, 1.6, 1.0), "wing_span": (.5, 1.6, 1.0),
}
COLOURS = {
    "main": "#b58a5a", "second": "#efe2c8", "mark": "#4a3626", "accent": "#d9cfb8", "hair": "#4a3626", "eyes": "#c98a2b", "outfit": "#2f5d73", "trousers": "#2b2a35",
}
FIELDS = (*CHOICES, "wear", "whiskers", *SLIDERS, "colours")


def blank(**changes):
    """A complete design. What is not said is normal."""
    first = {name: options[0] for name, options in CHOICES.items()}
    first |= {"stance": "four_legs", "like": "dog", "covering": "fur", "hair": "ponytail"}
    colours = {**COLOURS, **changes.pop("colours", {})}
    return {**first, "wear": [], "whiskers": False, **{name: normal for name, (_, _, normal) in SLIDERS.items()}, "colours": colours, **changes}


def check_design(design):
    """Plain sentences about everything that is wrong. An empty list means "fine"."""
    if not isinstance(design, dict):
        return ["design must be an object."]
    problems = []
    if set(design) != set(FIELDS):
        wrong = sorted(set(design) ^ set(FIELDS))
        return [f"design has missing or unknown fields: {', '.join(map(str, wrong))}."]
    for name, options in CHOICES.items():
        if not isinstance(design[name], str) or design[name] not in options:
            problems.append(f"{name}: {design[name]!r} is not available. Use one of: {', '.join(options)}.")
    for name, (low, high, _) in SLIDERS.items():
        value = design[name]
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not low <= value <= high:
            problems.append(f"{name} must be {low} to {high}.")
    if type(design["whiskers"]) is not bool:
        problems.append("whiskers must be true or false.")
    wear = design["wear"]
    if not isinstance(wear, list) or any(not isinstance(w, str) or w not in WEAR for w in wear) or len(set(wear)) != len(wear):
        problems.append(f"wear must be a list from: {', '.join(WEAR)}.")
    colours = design["colours"]
    if not isinstance(colours, dict) or set(colours) != set(COLOURS) or any(not isinstance(c, str) or not COLOUR.fullmatch(c) for c in colours.values()):
        problems.append(f"colours must name {', '.join(COLOURS)}, each as a colour such as #a3262a.")
    if not problems and design["like"] not in LIKES[design["stance"]]:
        problems.append(f"like: {design['like']} cannot be combined with {design['stance']}. Use one of: {', '.join(LIKES[design['stance']])}.")
    return problems


def design_schema():
    """The fixed answer format for the model that designs characters."""
    def closed(properties):
        return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}
    text, colour = {"type": "string", "minLength": 1}, {"type": "string", "pattern": f"^{COLOUR.pattern}$"}
    wish = closed({"wish": text, "expressed_by": {"type": "string", "enum": [*FIELDS, "nothing"]}, "nearest": text})
    fields = {name: {"type": "string", "enum": list(options)} for name, options in CHOICES.items()}
    fields |= {"wear": {"type": "array", "items": {"type": "string", "enum": list(WEAR)}, "minItems": 0, "maxItems": len(WEAR)}, "whiskers": {"type": "boolean"}}
    fields |= {name: {"type": "number", "minimum": low, "maximum": high} for name, (low, high, _) in SLIDERS.items()}
    fields["colours"] = closed(dict.fromkeys(COLOURS, colour))
    return closed({"wishes": {"type": "array", "items": wish, "minItems": 1, "maxItems": 12}, "design": closed(fields)})


def settle(design):
    """Small slips of a model are put right instead of paying for a second answer: a number just outside, or a head that does not go with the stance."""
    if not isinstance(design, dict):
        return design
    design = dict(design)
    for name, (low, high, _) in SLIDERS.items():
        value = design.get(name)
        if isinstance(value, (int, float)) and not isinstance(value, bool) and value == value:
            design[name] = round(min(high, max(low, value)), 3)
    if isinstance(design.get("wear"), list) and all(isinstance(w, str) for w in design["wear"]):
        design["wear"] = list(dict.fromkeys(design["wear"]))
    stance = design.get("stance")
    if stance in LIKES and design.get("like") not in LIKES[stance]:
        design["like"] = LIKES[stance][0]
    if stance == "person":
        design["covering"] = "skin"
    if stance == "bird" and design.get("wings") == "none":
        design["wings"] = "feathered"
    if stance == "swimmer" and design.get("tail") != "fish":
        design["tail"] = "fish"
    if design.get("like") not in ("dragon", "fish"):  # these are barbels. A cat has its own fine whiskers anyway
        design["whiskers"] = False
    return design
