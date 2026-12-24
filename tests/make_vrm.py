"""Runs inside the real Blender and turns our own character into small .vrm files for the tests, so nothing has to be downloaded.

    ... --python tests/make_vrm.py -- FOLDER      writes new.vrm (version 1) and old.vrm (version 0)
"""

import json
import sys
from pathlib import Path

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "aniforge" / "blender"))
sys.dont_write_bytecode = True

import moves  # noqa: E402
from imported import read_glb, write_glb  # noqa: E402
from people import Person  # noqa: E402

folder = Path(sys.argv[sys.argv.index("--") + 1])
for thing in list(bpy.data.objects):
    bpy.data.objects.remove(thing)
character = json.loads((ROOT / "aniforge/shared/sample_project/project.json").read_text(encoding="utf-8"))["characters"][0]
character["source"]["parts"]["pieces"] = ["gloves"]
person = Person(character, bpy.context.scene.collection)
person.stand(moves.sample("idle", 0), (0, 0, 0), 0)
for thing in person.armature.children:
    for change in [m for m in thing.modifiers if m.type != "ARMATURE"]:
        thing.modifiers.remove(change)
    for index in range(len(thing.data.materials)):
        plain = bpy.data.materials.new("plain")
        plain.use_nodes = True
        colour = {"hair": "hair_colour", "head": "skin_colour"}.get(thing.name.split()[-1], "outfit_colour")
        plain.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (.9, .9, .9, 1) if "drawing" in thing.name and index in (0, 4) else (.02, .02, .03, 1) if "drawing" in thing.name else person.colour[colour]
        thing.data.materials[index] = plain
face = person.face


def points():
    values = np.empty(len(face.data.vertices) * 3)
    face.data.vertices.foreach_get("co", values)
    return values


FACES = {"aa": {"mouth": {"aa": 1}}, "blink": {"blink": 1}, "angry": {"face": "hard_brows_tight_mouth"}}
calm = {"face": "calm", "strength": 1, "mouth": {}, "blink": 0, "look": 0}
person.express(calm)
rest = points()
face.shape_key_add(name="Basis")
for name, change in FACES.items():
    person.express({**calm, **change})
    face.shape_key_add(name=name).data.foreach_set("co", points())
face.data.vertices.foreach_set("co", rest)
bpy.ops.object.select_all(action="DESELECT")
for thing in (person.armature, *person.armature.children):
    thing.select_set(True)
plain = folder / "plain.glb"
bpy.ops.export_scene.gltf(filepath=str(plain), export_format="GLB", use_selection=True, export_animations=False, export_morph=True)
content, rest = read_glb(plain)
plain.unlink()
number = {node["name"]: index for index, node in enumerate(content["nodes"])}
bones, drawing = {role: number[role] for role in person.names.values()}, number[face.name]

new = json.loads(json.dumps(content))
new["extensions"] = {"VRMC_vrm": {"specVersion": "1.0", "meta": {"name": "New", "authors": ["AniForge"], "licenseUrl": "https://vrm.dev/licenses/1.0/"},
                                  "humanoid": {"humanBones": {role: {"node": node} for role, node in bones.items()}},
                                  "expressions": {"preset": {name: {"morphTargetBinds": [{"node": drawing, "index": i, "weight": 1}]} for i, name in enumerate(FACES)}}}}
write_glb(folder / "new.vrm", new, rest)

# Version 0 looks the other way. Chest and neck are left out, because real files may lack them.
old = json.loads(json.dumps(content))
old["nodes"].append({"name": "turned", "children": old["scenes"][0]["nodes"], "rotation": [0, 1, 0, 0]})
old["scenes"][0]["nodes"] = [len(old["nodes"]) - 1]
old["extensions"] = {"VRM": {"meta": {"title": "Old", "licenseName": "CC0"},
                             "humanoid": {"humanBones": [{"bone": role, "node": node} for role, node in bones.items() if role not in ("chest", "neck")]},
                             "blendShapeMaster": {"blendShapeGroups": [{"presetName": name, "binds": [{"mesh": content["nodes"][drawing]["mesh"], "index": i, "weight": 100}]}
                                                                       for i, name in enumerate(("a", "blink", "angry"))]}}}
write_glb(folder / "old.vrm", old, rest)
