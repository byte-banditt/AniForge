"""Runs inside the real Blender. Checks the promises of the renderer that a picture cannot prove, without rendering:
every blow touches, both bodies stop, feet stay above the ground, and every camera, move, direction and effect works.
With the argument "imported", the fights are fought by the two pixiv characters, and by one of them against one of ours.
With "woman" or "boy", by designed people. With "walkers", "birds" or "others",
by designed creatures against people and against each other."""

import itertools
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "aniforge" / "blender"), str(ROOT / "aniforge" / "shared")]
sys.dont_write_bytecode = True

from mathutils import Vector  # noqa: E402

from design import blank, check_design  # noqa: E402
from moves import ATTACKS, MOVES  # noqa: E402
from shoot import TIP, Shot, Studio  # noqa: E402

catalogue = json.loads((ROOT / "aniforge/shared/catalogue.json").read_text(encoding="utf-8"))
problems, worst = [], 0.0


def maker(name, body, height, build, outfit, pieces):
    return {"id": name, "name": name, "source": {"type": "maker", "parts": {
        "body": body, "hair": f"hair_{body}", "outfit": outfit, "pieces": pieces, "height": height, "build": build, "hair_length": 1.0,
        "hair_colour": "#222222", "eye_colour": "#884422", "skin_colour": "#e3b591", "outfit_colour": "#2d3a55", "piece_colour": "#b3202c"}}}


def imported(name, file):
    return {"id": name, "name": name, "source": {"type": "vrm", "file": f"HairSample_{file}.vrm"}}


def designed(name, **changes):
    design = blank(**changes)
    assert not check_design(design), check_design(design)
    return {"id": name, "name": name, "source": {"type": "design", "design": design}}


def shot(actions=(), camera="fixed", effects=(), direction=None, focus=("a",), frames=48):
    return {"id": "s", "frames": frames, "actions": [dict(zip(("who", "move", "start", "target"), action)) for action in actions], "camera": camera, "effects": list(effects),
            "line": "l" if direction else None, "line_start": .25, "direction": direction, "strength": 1.0, "mouth": None, "seed": 7, "focus": list(focus)}


def check(condition, text):
    if not condition:
        problems.append(text)


pieces = list(catalogue["parts"]["pieces"])
FROM_OUTSIDE = sys.argv[-1] == "imported"
pairs = [(("female", .9, .9), ("male", 1.1, 1.1)), (("male", 1.0, 1.0), ("female", 1.0, 1.0)), (("male", 1.1, 1.1), ("male", .9, .9))]
fighters = [(maker("a", *one, f"outfit_{number + 1}", pieces), maker("b", *two, "outfit_4", pieces[:number])) for number, (one, two) in enumerate(pairs)]
if FROM_OUTSIDE:
    pairs = [("Female", "maker"), ("Female", "Male")]
    fighters = [(imported("a", "Female"), maker("b", "male", 1.1, 1.1, "outfit_4", pieces)), (imported("a", "Female"), imported("b", "Male"))]
man = maker("b", "male", 1.1, 1.1, "outfit_4", pieces)
WOMAN = dict(stance="person", like="human", covering="skin", body="woman", hair="long", outfit="armour", size=1.75)
KINDS = {
    "woman": {"woman, man": (designed("a", **WOMAN), man)},
    "boy": {"woman, boy": (designed("a", **WOMAN), designed("b", stance="person", like="human", covering="skin", body="boy", hair="spiky", outfit="kurta", size=1.3))},
    "walkers": {"tiger, man": (designed("a", stance="four_legs", like="cat", covering="fur", size=1.0), man),
                "dragon, woman": (designed("a", stance="four_legs", like="dragon", covering="scales", wings="leather", size=1.6, neck=1.6), designed("b", **WOMAN))},
    "birds": {"eagle, man": (designed("a", stance="bird", like="eagle", covering="feathers", wings="feathered", size=1.3), man),
              "eagle, wolf": (designed("a", stance="bird", like="eagle", covering="feathers", wings="feathered", size=1.0), designed("b", stance="four_legs", like="dog", covering="fur", size=.9))},
    "others": {"robot, snake": (designed("a", stance="upright", like="human", covering="metal", size=1.9), designed("b", stance="serpent", like="snake", covering="scales", size=1.5)),
               "ghost, man": (designed("a", stance="floating", like="dog", covering="fur", eyes="glowing", size=1.2), man)},
}
if sys.argv[-1] in KINDS:
    pairs, fighters = [name.split(", ") for name in KINDS[sys.argv[-1]]], list(KINDS[sys.argv[-1]].values())
CREATURES = sys.argv[-1] in ("walkers", "birds", "others")
for (one, two), characters in zip(pairs, fighters):
    studio = Studio({"mode": "still", "resolution": [640, 360], "fps": 24, "characters": characters}, ROOT / "aniforge/assets/pixiv")
    for move, (who, target), answer in itertools.product(ATTACKS, (("a", "b"), ("b", "a")), (None, "block", "dodge")):
        start = .5
        contact = start + MOVES[move]["contact"]
        actions = [(who, move, start, target)] + ([(target, answer, contact - .25, None)] if answer else [])
        scene = Shot(studio, shot(actions, "low_side_track"), catalogue)
        what = f"{one} {two}: {who} {move} against {answer or 'nothing'}"
        check(len(scene.hits) == (0 if answer == "dodge" else 1), f"{what}: {len(scene.hits)} hits")
        if answer != "dodge":
            attacker, defender = scene.actors[who], scene.actors[target]
            frame = round(scene.hits[0][0] * 24)
            aimed = "guard" if answer == "block" and MOVES[move]["target"] != "knee" else attacker.person.moves.MOVES[move]["target"]
            limb, places, aims = attacker.person.moves.MOVES[move]["limb"], [], []
            for n in range(frame - 2, frame + MOVES[move]["stop"]):
                scene.frame(n)
                places.append(attacker.person.tip(limb).copy())
                aims.append(defender.target(aimed)[0].copy())
            miss = places[2] + attacker.ahead * TIP.get(limb, 0) * attacker.person.scale - aims[2]
            gap, high = abs(miss.dot(attacker.ahead) + defender.target(aimed)[1]), abs(miss.z)
            worst = max(worst, gap, high)
            check(gap < (.05 if CREATURES else .02), f"{what}: {gap * 100:.0f} cm too short or too deep")
            check(high < (.30 if CREATURES else .02), f"{what}: {miss.z * 100:.0f} cm too high or low")  # a head or a paw is large
            check((places[-1] - places[2]).length + (aims[-1] - aims[2]).length < 1e-4, f"{what}: the hit does not stop")
        scene.remove()
    for move in MOVES:
        scene = Shot(studio, shot([("a", move, .3, "b" if move in ATTACKS else None)], frames=72), catalogue)
        for n in range(0, 72, 6):
            scene.frame(n)
            person = scene.actors["a"].person
            low = min(person.point(bone).z for bone in person.places)
            check(low > (-.08 if CREATURES else -.03), f"{move}, frame {n}: a joint is {-low * 100:.0f} cm below the ground")
        scene.remove()
for camera, direction in itertools.zip_longest(catalogue["cameras"], catalogue["directions"], fillvalue="neutral"):
    for focus in (("a",), ("b",), ("a", "b")):
        scene = Shot(studio, shot([("a", "power_up", .2, None)], camera, catalogue["effects"], direction, focus), catalogue)
        before = None
        for n in range(48):
            scene.frame(n)
            view = studio.camera.matrix_world.translation.copy()
            check(abs(view.x) < 8 and -8.2 < view.y < 4.9 and .1 < view.z < 4 or CREATURES and view.length < 16 and view.z > .1, f"{camera} {focus}: the camera leaves the courtyard at {[round(x, 1) for x in view]}")
            check(before is None or (view - before).length < (.2 if CREATURES else .12), f"{camera} {focus}: the camera jumps at frame {n}")
            before = view
        scene.remove()
alone = Studio({"mode": "still", "resolution": [640, 360], "fps": 24, "characters": [maker("a", "female", 1, 1, "outfit_1", [])]}, ROOT)
for camera in catalogue["cameras"]:
    scene = Shot(alone, shot([("a", "punch_jab", .2, None)], camera), catalogue)
    scene.frame(5)
    scene.remove()
for text in problems[:40]:
    print("PROBLEM", text)
print(f"CHECKED {len(problems)} problems, worst distance {worst * 100:.1f} cm")
sys.exit(bool(problems))
