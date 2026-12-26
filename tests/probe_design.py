"""Runs inside the real Blender. Moves a designed person through every move, without rendering, and measures:
do the soles stay on the ground, do the legs stay inside the coat, and does every finger joint bend."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "aniforge" / "blender"), str(ROOT / "aniforge" / "shared")]
sys.dont_write_bytecode = True

import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Vector  # noqa: E402
from mathutils.bvhtree import BVHTree  # noqa: E402

from detailed import FINGERS, LINKS  # noqa: E402
from moves import MOVES, sample  # noqa: E402
from shoot import Studio  # noqa: E402

folder = Path(sys.argv[-1])
studio = Studio({"mode": "still", "resolution": [64, 64], "fps": 24, "characters": [json.loads((folder / "order.json").read_text(encoding="utf-8"))]}, folder)
person = next(iter(studio.people.values()))
for thing in person.outlined:
    thing.modifiers["outline"].show_viewport = False
body, skirt, *soles = (bpy.data.objects[f"{person.id} {name}"] for name in ("body", "skirt", "left sole", "right sole"))
rest = np.array([v.co for v in body.data.vertices])
legs = np.flatnonzero((rest[:, 2] > .45) & (rest[:, 2] < .93))[::4]
faces = [tuple(face) for face in person.skirt_faces.tolist()]


def moved(thing, scene):
    """Places and directions of all points, after the bones."""
    shown = thing.evaluated_get(scene)
    mesh, turn = shown.to_mesh(), np.array(shown.matrix_world)
    points, ways = (np.empty(len(mesh.vertices) * 3, np.float32) for _ in range(2))
    mesh.vertices.foreach_get("co", points)
    mesh.vertices.foreach_get("normal", ways)
    shown.to_mesh_clear()
    return points.reshape(-1, 3) @ turn[:3, :3].T + turn[:3, 3], ways.reshape(-1, 3) @ turn[:3, :3].T


calm = {"face": "calm", "strength": 1, "mouth": {}, "blink": 0, "look": 0}
lowest, outside, still = {}, {}, True
for move in MOVES:
    person.restart()
    for n in range(min(40, int(MOVES[move]["seconds"] * 24) + 1)):
        person.stand(sample(move, n / 24), (0, 0, 0), 0)
        person.show(calm, n / 24)
        if n % 3:
            continue
        scene = bpy.context.evaluated_depsgraph_get()
        scene.update()
        cloth = np.empty(len(skirt.data.vertices) * 3, np.float32)
        skirt.data.vertices.foreach_get("co", cloth)
        still = still and bool(np.isfinite(cloth).all())
        coat = BVHTree.FromPolygons(cloth.reshape(-1, 3).tolist(), faces)
        points, ways = moved(body, scene)
        through = 0
        for i in legs:
            _, way, _, _ = coat.ray_cast(Vector(points[i]), Vector(-ways[i]), .035)
            through += way is not None and way.dot(Vector(ways[i])) > .3
        outside[move] = max(outside.get(move, 0), 100 * through / len(legs))
        lowest[move] = min(lowest.get(move, 9), *(float(moved(sole, scene)[0][:, 2].min()) for sole in soles))

person.stand(sample("idle", 0), (0, 0, 0), 0)
bends = []
for side in ("left", "right"):
    for number in range(5):
        for joint in range(3):
            one = [[1.0 * ((finger, link) == (number, joint)) for link in range(3)] for finger in range(5)]
            person.show({**calm, "left_curl": one, "right_curl": one}, 0)
            name = f"{side}{list(FINGERS)[(number + 1) % 5]}{LINKS[joint]}"  # the director counts the thumb last
            before = f"{side}Hand" if joint == 0 else name.replace(LINKS[joint], LINKS[joint - 1])
            bends.append(person.turns[before].rotation_difference(person.turns[name]).angle)
print("MEASURED " + json.dumps({"lowest": lowest, "outside": outside, "finite": still, "bends": bends}))
