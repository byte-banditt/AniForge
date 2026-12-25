"""Imported .vrm characters, versions 0 and 1. They get the same moves, colours and outlines as our own.

Blender reads the file as glTF, which it can do without an add-on. The character data inside says which bone is which.
Hair and clothes with their own bones follow the body stiffly for now.
"""

import json
import struct
import tempfile
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

from look import CLOTH_SHADE, add_outline, toon
from people import Body

NEEDED = ("hips", "spine", "head", "leftUpperArm", "leftLowerArm", "leftHand", "rightUpperArm", "rightLowerArm", "rightHand",
          "leftUpperLeg", "leftLowerLeg", "leftFoot", "rightUpperLeg", "rightLowerLeg", "rightFoot")
OLD_FACES = {"a": "aa", "i": "ih", "u": "ou", "e": "ee", "o": "oh", "joy": "happy", "sorrow": "sad", "fun": "relaxed"}
# Our face: the expressions of the file, and how strong
FACES = {"calm": {}, "narrow_eyes_small_mouth": {"blink": .3}, "hard_brows_tight_mouth": {"angry": .8}, "wide_mouth_hard_brows": {"angry": 1}, "low_brows_eyes_down": {"sad": .9},
         "wide_eyes": {"surprised": .9}, "raised_brows": {"surprised": .5}, "smile_soft_eyes": {"happy": .7}, "hurt": {"sad": .6, "blink": .8}, "fight": {"angry": .6}}


def read_glb(path):
    data = path.read_bytes()
    try:
        magic, version, _, length, kind = struct.unpack("<4sIIII", data[:20])
        content = json.loads(data[20:20 + length])
        if magic != b"glTF" or version != 2 or kind != 0x4E4F534A or not isinstance(content, dict):
            raise ValueError
    except (struct.error, ValueError, RecursionError):
        raise ValueError(f"{path.name} is not a readable .vrm file.") from None
    return content, data[20 + length:]


def write_glb(path, content, rest):
    raw = json.dumps(content, separators=(",", ":")).encode()
    raw += b" " * (-len(raw) % 4)
    path.write_bytes(struct.pack("<4sIIII", b"glTF", 2, 20 + len(raw) + len(rest), len(raw), 0x4E4F534A) + raw + rest)


def _character(content):
    """({role: node}, {expression: [(mesh, morph target, weight)]}, faces backwards) from either version."""
    extensions, nodes = content.get("extensions") or {}, content["nodes"]
    faces = {}
    if "VRMC_vrm" in extensions:
        data = extensions["VRMC_vrm"]
        roles = {role: bone["node"] for role, bone in data["humanoid"]["humanBones"].items()}
        for name, face in ((data.get("expressions") or {}).get("preset") or {}).items():
            faces[name] = [(nodes[bind["node"]]["mesh"], bind["index"], bind["weight"]) for bind in face.get("morphTargetBinds") or []]
        return roles, faces, False
    if "VRM" not in extensions:
        raise ValueError("The file has no VRM character in it.")
    data = extensions["VRM"]
    roles = {bone["bone"]: bone["node"] for bone in data["humanoid"]["humanBones"]}
    for face in (data.get("blendShapeMaster") or {}).get("blendShapeGroups") or []:
        name = (face.get("presetName") or "").lower()
        faces[OLD_FACES.get(name, name)] = [(bind["mesh"], bind["index"], bind["weight"] / 100) for bind in face.get("binds") or []]
    return roles, faces, True


def _rename(content):
    """Our own names for everything, so each thing can be found again after Blender's import, and no name in the file matters."""
    for kind, letter in (("nodes", "n"), ("meshes", "m"), ("materials", "c"), ("images", "i")):
        for number, item in enumerate(content.get(kind) or []):
            item["name"] = f"vrm_{letter}{number}"
    for mesh in content.get("meshes") or []:
        count = max((len(p.get("targets") or []) for p in mesh["primitives"]), default=0)
        mesh.setdefault("extras", {})["targetNames"] = [f"t{number}" for number in range(count)]


class Imported(Body):
    def __init__(self, character, collection, folder):
        path = (folder / character["source"]["file"]).resolve()
        if path.suffix.lower() != ".vrm" or not path.is_relative_to(folder.resolve()) or not path.is_file():
            raise ValueError(f"The model of {character['name']} is missing from the job folder.")
        content, rest = read_glb(path)
        if any("uri" in item for kind in ("buffers", "images") for item in content.get(kind) or []):
            raise ValueError(f"{path.name} points to files outside of itself. Such a model is not accepted.")
        try:
            roles, self.faces, backwards = _character(content)
            _rename(content)
        except (KeyError, IndexError, TypeError, AttributeError):
            raise ValueError(f"The character data in {path.name} is incomplete.") from None
        before = set(bpy.data.objects)
        existing_images = set(bpy.data.images)
        with tempfile.TemporaryDirectory() as place:
            copy = Path(place) / "model.glb"
            write_glb(copy, content, rest)
            try:
                bpy.ops.import_scene.gltf(filepath=str(copy))
            except RuntimeError as problem:
                raise ValueError(f"Blender could not read {path.name}: {str(problem).strip().splitlines()[-1]}") from None
        new = [thing for thing in bpy.data.objects if thing not in before]
        armature = max((thing for thing in new if thing.type == "ARMATURE"), key=lambda thing: len(thing.data.bones), default=None)
        names = {role: f"vrm_n{node}" for role, node in roles.items()}
        missing = [role for role in NEEDED if not armature or names.get(role, "") not in armature.data.bones]
        if missing:
            raise ValueError(f"The model of {character['name']} has no usable bone for: {', '.join(missing)}.")
        meshes = self._settle(new, armature, backwards, collection)
        rest = {role: armature.data.bones[name].head_local.copy() for role, name in names.items() if name in armature.data.bones}
        # Chest and neck may be missing in the file. The moves still need to know where they would be.
        rest.setdefault("chest", rest["spine"].lerp(rest["head"], .35))
        rest.setdefault("neck", rest["chest"].lerp(rest["head"], .75))
        keep = ("hips", "spine", "chest", "neck", "head", *NEEDED[3:])
        super().__init__(armature, {role: names[role] for role in keep if role in names and names[role] in armature.data.bones}, {role: rest[role] for role in keep})
        eyes = [rest[eye] for eye in ("leftEye", "rightEye") if eye in rest]
        middle = eyes[0].lerp(eyes[-1], .5).z if eyes else rest["head"].z + .075 * rest["head"].z / 1.4
        self.head_centre = np.array((0, rest["head"].y - .02, middle))
        # Blender suffixes duplicate names (.001 etc.) when two VRMs share a scene.
        images = {image.name.split(".")[0]: image for image in bpy.data.images if image not in existing_images}
        self._paint(content, meshes, images)
        self.shapes = {}
        for thing in meshes:
            if thing.data.shape_keys:
                self.shapes.setdefault(thing["mesh"], []).append(thing.data.shape_keys.key_blocks)

    def _settle(self, new, armature, backwards, collection):
        """Everything in one space: standing at zero, looking along -Y, moved only by the skeleton."""
        turn, meshes = Matrix.Rotation(np.pi, 4, "Z") if backwards else Matrix(), []
        bpy.context.view_layer.update()
        for thing in new:
            if thing.type != "MESH" or thing.name.startswith("Icosphere"):
                continue
            world, bone = turn @ thing.matrix_world, thing.parent_bone if thing.parent_type == "BONE" else None
            thing["mesh"] = thing.data.name.split(".")[0]
            if thing.data.users > 1:
                thing.data = thing.data.copy()
            thing.data.transform(world, shape_keys=True)
            if bone:  # a stiff part, such as a hat
                thing.vertex_groups.new(name=bone).add(range(len(thing.data.vertices)), 1, "REPLACE")
            if not any(change.type == "ARMATURE" for change in thing.modifiers):
                thing.modifiers.new("bones", "ARMATURE").object = armature
            thing.parent, thing.parent_type = armature, "OBJECT"
            thing.matrix_parent_inverse = thing.matrix_basis = Matrix()
            meshes.append(thing)
        armature.data.transform(turn @ armature.matrix_world)
        armature.parent = None
        armature.matrix_world = Matrix()
        armature.animation_data_clear()
        for thing in new:
            if thing is armature or thing in meshes:
                for one in list(thing.users_collection):
                    one.objects.unlink(thing)
                collection.objects.link(thing)
            else:
                bpy.data.objects.remove(thing)
        return meshes

    def _paint(self, content, meshes, images):
        """The file's colours and pictures in our two flat tones."""
        painted = {}
        for number, material in enumerate(content.get("materials") or []):
            look = material.get("pbrMetallicRoughness") or {}
            colour, picture = look.get("baseColorFactor") or [1, 1, 1, 1], None
            try:
                picture = images.get(f"vrm_i{content['textures'][look['baseColorTexture']['index']]['source']}")
            except (KeyError, IndexError, TypeError):
                pass
            clear = material.get("alphaMode", "OPAQUE") != "OPAQUE"
            made = toon(f"{self.armature.name} {number}", (*colour[:3], 1), CLOTH_SHADE, .35, texture=picture, cutout=(material.get("alphaCutoff", .5) if clear else None))
            made["see_through"] = clear and picture is not None
            painted[f"vrm_c{number}"] = made
        for thing in meshes:
            slots = thing.data.materials
            for index, old in enumerate(slots):
                slots[index] = painted.get(old.name.split(".")[0]) if old else None
            if not len(slots) or None in list(slots):
                plain = painted.setdefault("plain", toon(f"{self.armature.name} plain", (.8, .8, .8, 1)))
                if not len(slots):
                    slots.append(plain)
                for index in range(len(slots)):
                    slots[index] = slots[index] or plain
            add_outline(thing)
            self.outlined.append(thing)

    def express(self, face):
        want = {name: value * (.45 + .55 * face["strength"]) for name, value in FACES[face["face"]].items()}
        want["blink"] = max(want.get("blink", 0), face["blink"])
        want |= face["mouth"]
        if not face["mouth"]:
            want["aa"] = face.get("gap", 0) * .6
        total = {}
        for name, value in want.items():
            for mesh, index, weight in self.faces.get(name, ()):
                total[mesh, index] = total.get((mesh, index), 0) + value * weight
        for mesh, copies in self.shapes.items():
            for blocks in copies:
                for block in blocks[1:]:
                    block.value = min(1, total.get((int(mesh[5:]), int(block.name[1:])), 0))
