"""Characters: a body that follows poses, a face that follows the voice, hair and cloth that follow both.

The character maker's body is built here from simple shapes. It stands in for the CC0 models,
which are not downloaded yet, and uses the same choices, sliders and colours.
"""

import math
import random

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

import moves
from look import STYLE, CLOTH_SHADE, INK, SKIN_SHADE, add_outline, flat, linear, mesh_object, move_points, tint, toon

LEFT, FORWARD, UP = Vector((1, 0, 0)), Vector((0, -1, 0)), Vector((0, 0, 1))
CHILDREN = {"leftUpperArm": "leftLowerArm", "leftLowerArm": "leftHand", "rightUpperArm": "rightLowerArm", "rightLowerArm": "rightHand",
            "leftUpperLeg": "leftLowerLeg", "leftLowerLeg": "leftFoot", "rightUpperLeg": "rightLowerLeg", "rightLowerLeg": "rightFoot"}


def toward(side, forward, up):
    return LEFT * side + FORWARD * forward + UP * up


def turned(axis, degrees):
    return Quaternion(axis, math.radians(degrees))


def reach(start, target, first, second, pole):
    """The bend of an arm or a leg: where the middle joint and the end go."""
    way = target - start
    far = min(max(way.length, abs(first - second) + 1e-4, .05), (first + second) * .999)
    way = way.normalized() if way.length > 1e-6 else -UP
    along = (first * first - second * second + far * far) / (2 * far)
    out = pole - way * pole.dot(way)
    out = out.normalized() if out.length > 1e-6 else FORWARD
    return start + way * along + out * math.sqrt(max(0, first * first - along * along)), start + way * far


def framed(along, ahead):
    """Three axes: along a limb, to where its knee points, and across."""
    along = along.normalized()
    ahead = ahead - along * ahead.dot(along)
    ahead = ahead.normalized() if ahead.length > 1e-6 else along.orthogonal().normalized()
    return Matrix((along, ahead, along.cross(ahead))).transposed()


class Body:
    """Moves any skeleton with the standard VRM bone names. `rest` holds where each bone starts."""

    moves, manner = moves, None  # how this kind of body moves, and its temperament

    def __init__(self, armature, roles, rest):
        self.rest = {name: Vector(at) for name, at in rest.items()}
        self.leg = (self.rest["leftUpperLeg"].z + self.rest["rightUpperLeg"].z) / 2
        self.arm = sum((self.rest[a] - self.rest[b]).length for a, b in (("leftUpperArm", "leftLowerArm"), ("leftLowerArm", "leftHand")))
        self.ankle = self.rest["leftFoot"].z
        self.bind(armature, roles)

    def bind(self, armature, roles):
        self.armature, self.roles = armature, roles
        self.order = sorted(armature.data.bones, key=lambda bone: len(bone.parent_recursive))
        self.names = {bone: role for role, bone in roles.items()}
        self.scale, self.outlined = 1.0, []
        self.restart()

    def armature_for(self, rest, parents):
        data = bpy.data.armatures.new(self.id)
        armature = bpy.data.objects.new(self.id, data)
        self.where.objects.link(armature)
        # Blender edits every selected skeleton at once, and an imported one is still selected. Its bones would be made anew,
        # and the ones that its Body holds would be gone.
        for thing in bpy.context.selected_objects:
            thing.select_set(False)
        bpy.context.view_layer.objects.active = armature
        bpy.ops.object.mode_set(mode="EDIT")
        for name in rest:
            bone = data.edit_bones.new(name)
            bone.head, bone.tail = rest[name], Vector(rest[name]) + Vector((0, 0, .06))
            if name in parents:
                bone.parent = data.edit_bones[parents[name]]
        bpy.ops.object.mode_set(mode="OBJECT")
        return armature

    def dress(self, thing, weights, outline=True, open_edge=False):
        """Ties an object to the skeleton. weights: {bone: one number or one for each point}."""
        count = len(thing.data.vertices)
        for name, values in weights.items():
            group = thing.vertex_groups.new(name=name)
            if np.isscalar(values):
                group.add(range(count), values, "REPLACE")
                continue
            steps = np.round(np.asarray(values) * 40).astype(int)
            for step in np.unique(steps[steps > 0]):
                group.add(np.flatnonzero(steps == step).tolist(), step / 40, "REPLACE")
        thing.parent = self.armature
        thing.modifiers.new("bones", "ARMATURE").object = self.armature
        if outline:
            add_outline(thing, open_edge)
            self.outlined.append(thing)
        return thing

    def solve(self, pose, aim=None):
        """Bone turns and places in the character's own space. `aim` is the height for the striking limb: (limb, height)."""
        rest, leg, turns, places = self.rest, self.leg, {}, {}
        root = turned(UP, pose["turn"]) @ turned(LEFT, pose["pitch"])
        middle = UP * leg
        origin = middle + toward(pose["side"], 0, pose["up"] * leg)

        def child(name, parent):
            places[name] = places[parent] + turns[parent] @ (rest[name] - rest[parent])

        turns["hips"] = root @ turned(UP, pose["hip_yaw"]) @ turned(FORWARD, -pose["hip_roll"]) @ turned(LEFT, pose["lean"] * .15)
        places["hips"] = origin + root @ (rest["hips"] - middle + toward(*pose["hips"]) * leg)
        turns["spine"] = root @ turned(LEFT, pose["lean"] * .55) @ turned(FORWARD, -pose["bend"] * .5) @ turned(UP, pose["hip_yaw"] + pose["twist"] * .5)
        child("spine", "hips")
        turns["chest"] = root @ turned(LEFT, pose["lean"]) @ turned(FORWARD, -pose["bend"]) @ turned(UP, pose["hip_yaw"] + pose["twist"])
        child("chest", "spine")
        turns["head"] = root @ turned(LEFT, pose["nod"]) @ turned(FORWARD, pose["tilt"]) @ turned(UP, pose["look"] + pose["hip_yaw"] * .15)
        turns["neck"] = turns["chest"].slerp(turns["head"], .5)
        child("neck", "chest")
        child("head", "neck")
        for side, sign, hand, foot, toes, knee, out in (("left", 1, "lh", "lf", "lt", "lk", "ly"), ("right", -1, "rh", "rf", "rt", "rk", "ry")):
            heading = root @ turned(UP, sign * (10 + pose[out]) + pose["hip_yaw"] * .6)
            for limb, upper, end, parent, scale in ((hand, f"{side}UpperArm", f"{side}Hand", "chest", self.arm), (foot, f"{side}UpperLeg", f"{side}Foot", "hips", leg)):
                child(upper, parent)
                lower = CHILDREN[upper]
                start, spot = places[upper], pose[limb]
                offset = toward(spot[0] * sign, spot[1], spot[2]) * scale
                if parent == "chest":
                    target, pole = start + root @ offset, root @ toward(sign * .55, -.55, -1)
                else:
                    target, pole = origin + root @ (offset + UP * (self.ankle - leg)), heading @ toward(pose[knee][0] * sign, *pose[knee][1:])
                first, second = (rest[lower] - rest[upper]).length, (rest[end] - rest[lower]).length
                if aim and aim[0] == limb and pose["aim"]:
                    target.z += (aim[1] - target.z) * pose["aim"]
                    # A higher target costs distance, never height. The step forward makes up for the distance.
                    way, limit = target - start, (first + second) * .995
                    flat, room = math.hypot(way.x, way.y), math.sqrt(max(.01, limit ** 2 - way.z ** 2))
                    if flat > room:
                        target = start + Vector((way.x * room / flat, way.y * room / flat, way.z))
                joint, tip = reach(start, target, first, second, pole)
                carried = turns[parent]
                for bone, begin, stop, nxt in ((upper, start, joint, lower), (lower, joint, tip, end)):
                    if parent == "hips":  # the knee is a hinge: thigh and shin both face the way it points
                        carried = (framed(stop - begin, pole) @ framed(rest[nxt] - rest[bone], FORWARD).transposed()).to_quaternion()
                    else:
                        was = carried @ (rest[nxt] - rest[bone]).normalized()
                        carried = was.rotation_difference((stop - begin).normalized()) @ carried
                    turns[bone], places[bone] = carried, begin
                places[end] = tip
                turns[end] = carried
                if parent == "hips":
                    # On the ground the sole decides how the foot stands. In the air the foot belongs to the shin.
                    free = min(1, max(0, (spot[2] - .03) / .22, abs(pose["pitch"]) / 40))
                    turns[end] = (heading @ turned(LEFT, pose[toes])).slerp(carried @ turned(LEFT, pose[toes]), free * free * (3 - 2 * free))
        return turns, places

    def stand(self, pose, place, facing, aim=None):
        """Works out where every bone is in the world, without moving anything yet.

        place: world position of the character's spot. facing: turn around the vertical, in degrees. aim: (limb, world height).
        """
        self.turns, self.places = self.solve(pose, (aim[0], aim[1] / self.scale) if aim else None)
        ahead = Vector((math.sin(math.radians(facing)), -math.cos(math.radians(facing)), 0))
        self.facing, self.world = facing, Matrix.LocRotScale(Vector(place) + ahead * pose["fwd"], turned(UP, facing), Vector((self.scale,) * 3))

    def point(self, role, offset=(0, 0, 0)):
        """Where a bone is in the world. The offset turns with the bone."""
        return self.world @ (self.places[role] + self.turns[role] @ Vector(offset))

    def tip(self, limb):
        """The bone of the hand or foot that strikes, in the world."""
        return self.point({"lh": "leftHand", "rh": "rightHand", "rf": "rightFoot"}[limb])

    def elbow(self, limb):
        """The joint before it."""
        return self.point({"lh": "leftLowerArm", "rh": "rightLowerArm", "rf": "rightLowerLeg"}[limb])

    def apply(self):
        self.armature.matrix_world = self.world
        turns, places, posed = self.turns, self.places, {}
        for bone in self.order:
            rest, parent = bone.matrix_local, bone.parent
            carried = posed[parent.name] @ parent.matrix_local.inverted() @ rest if parent else rest
            role = self.names.get(bone.name)
            if role in turns:
                now = Matrix.Translation(places[role]) @ turns[role].to_matrix().to_4x4() @ rest.to_3x3().to_4x4()
            else:
                now = carried
            posed[bone.name] = now
            self.armature.pose.bones[bone.name].matrix_basis = carried.inverted() @ now

    def restart(self):
        """Every shot starts with hair and cloth at rest, so a shot never depends on the one before it."""
        self.last, self.speed = None, Vector((0, 0, 0))
        self.springs = {}

    def show(self, face, t, wind=.35):
        """Moves the body to where `stand` put it, then the face, then what hangs on the body."""
        self.apply()
        now = self.point("chest")
        moved = (now - self.last[0]) / max(1e-3, t - self.last[1]) if self.last and t > self.last[1] else Vector((0, 0, 0))
        self.last, self.speed = (now, t), self.speed.lerp(moved, .6) if moved.length < 12 else self.speed
        self.express(face)
        self.flow(t, self.facing, wind)

    def head_point(self):
        return self.point("head", self.head_centre - np.array(self.rest["head"]))

    def express(self, face):
        """Each kind of character has its own way to show a face."""

    def flow(self, t, facing, wind):
        """And its own hair and cloth."""

    def aura(self, material, thick, texture, rising, back, where):
        """A burning shell around the whole character. `back` puts it behind the character."""
        shells = []
        for thing in self.outlined:
            shell = bpy.data.objects.new(f"{thing.name} aura", thing.data)
            where.objects.link(shell)
            shell.visible_shadow = False
            for slot in shell.material_slots:
                slot.link, slot.material = "OBJECT", material
            if thing.parent:
                shell.parent = thing.parent
                shell.modifiers.new("bones", "ARMATURE").object = self.armature
            for strength, pattern in ((thick * .45, None), (thick * 2.4, texture)):
                grow = shell.modifiers.new("grow", "DISPLACE")
                grow.strength, grow.mid_level, grow.texture = strength / (self.scale if thing.parent else 1), 0 if pattern is None else .35, pattern
                if pattern:
                    grow.texture_coords, grow.texture_coords_object = "OBJECT", rising
            shell.modifiers.new("behind", "NODES").node_group = back
            shells.append(shell)
        return shells

    def lines(self, width):
        """Outlines keep the same width on screen, near or far."""
        for thing in self.outlined:
            thing.modifiers["outline"].thickness = width / (self.scale if thing.parent else 1)


# --- shapes ---

def tube(path, sizes, n=18, close=True, axis=None):
    """A soft tube along points. sizes: (sideways, front to back) at each point."""
    path = np.asarray(path, float)
    points, faces = [], []
    ways = np.gradient(path, axis=0)
    for at, way, size in zip(path, ways, sizes):
        length = np.linalg.norm(way)
        way = way / length if length > 1e-8 else np.array((0., 0., 1.))
        helper = np.array((0, 0, 1.0)) if abs(way[1]) > .9 else np.array((0, 1.0, 0))
        u = np.cross(helper, way)
        if axis is not None:
            # Carry the width direction over the crown without twisting a flattened lock.
            projected = axis - np.dot(axis, way) * way
            if np.linalg.norm(projected) > 1e-6:
                u = projected
            axis = u / np.linalg.norm(u)
        u /= np.linalg.norm(u)
        v = np.cross(way, u)
        a, b = size if isinstance(size, (tuple, list)) else (size, size)
        angle = np.linspace(0, 2 * np.pi, n, endpoint=False)
        points.append(at + np.outer(np.cos(angle) * a, u) + np.outer(np.sin(angle) * b, v))
    rows = len(points)
    points = np.concatenate(points)
    for r in range(rows - 1):
        for i in range(n):
            j = (i + 1) % n
            faces.append((r * n + i, r * n + j, (r + 1) * n + j, (r + 1) * n + i))
    if close:
        faces += [tuple(reversed(range(n))), tuple(range((rows - 1) * n, rows * n))]
    return points, faces


def ball(centre, size, n=16, rings=10):
    angle = np.linspace(-np.pi / 2 * .96, np.pi / 2 * .96, rings)
    path = np.array(centre) + np.outer(np.sin(angle) * size[2], (0, 0, 1))
    return tube(path, [(max(.001, np.cos(a) * size[0]), max(.001, np.cos(a) * size[1])) for a in angle], n)


def join(shapes):
    points, faces, count = [], [], 0
    for p, f in shapes:
        points.append(p)
        faces += [tuple(i + count for i in face) for face in f]
        count += len(p)
    return np.concatenate(points), faces


def mirrored(shape):
    points, faces = shape
    return points * (-1, 1, 1), [tuple(reversed(f)) for f in faces]


def points_of(mesh):
    points = np.empty(len(mesh.vertices) * 3, np.float32)
    mesh.vertices.foreach_get("co", points)
    return points.reshape(-1, 3).astype(float)


def melt(shape, size):
    """Joins overlapping shapes into one smooth skin."""
    raw = mesh_object("melt", *shape, [])
    for kind, settings in (("REMESH", {"mode": "VOXEL", "voxel_size": size}), ("SMOOTH", {"factor": .5, "iterations": 5})):
        change = raw.modifiers.new(kind, kind)
        for name, value in settings.items():
            setattr(change, name, value)
    done = bpy.data.meshes.new_from_object(raw.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    result = points_of(done), [tuple(p.vertices) for p in done.polygons]
    old = raw.data
    bpy.data.objects.remove(raw)
    bpy.data.meshes.remove(old)
    bpy.data.meshes.remove(done)
    return result


def along(points, a, b):
    """Distance to a line from a to b, and how far along it."""
    a, b = np.array(a), np.array(b)
    way = b - a
    f = np.clip((points - a) @ way / (way @ way), 0, 1)
    return np.linalg.norm(points - a - f[:, None] * way, axis=1), f


# --- the character maker ---

SHAPES = {
    "female": {"hips": .90, "spine": .99, "chest": 1.12, "neck": 1.330, "head": 1.366, "shoulder": (.128, .012, 1.298), "arm": (.240, .222), "thigh": .080, "skull": 1.13,
               "torso": [(.79, .085, .070, 0), (.85, .140, .100, .004), (.91, .148, .104, .006), (.98, .120, .088, 0), (1.04, .108, .080, 0), (1.12, .124, .094, -.004),
                         (1.19, .134, .110, -.012), (1.26, .134, .094, -.004), (1.315, .100, .068, .004), (1.35, .050, .048, .008), (1.44, .044, .046, .004)],
               "upper_leg": (.084, .074, .054), "lower_leg": (.054, .058, .036), "upper_arm": (.046, .042, .037), "lower_arm": (.037, .037, .027), "hand": .92},
    "male": {"hips": .92, "spine": 1.01, "chest": 1.15, "neck": 1.385, "head": 1.420, "shoulder": (.178, .012, 1.350), "arm": (.268, .248), "thigh": .088, "skull": 1.08,
             "torso": [(.81, .095, .080, 0), (.88, .142, .106, .004), (.95, .144, .106, .004), (1.04, .138, .100, 0), (1.12, .150, .108, -.004), (1.21, .176, .122, -.008),
                       (1.30, .184, .114, -.002), (1.365, .140, .082, .004), (1.41, .068, .062, .008), (1.50, .058, .060, .004)],
             "upper_leg": (.092, .082, .060), "lower_leg": (.060, .066, .040), "upper_arm": (.060, .056, .046), "lower_arm": (.047, .048, .034), "hand": 1.12},
}
# sleeve: how far the cloth goes down the arm (0 to 1), wide: extra width at its end, skirt: length in metres and flare, legs: extra width of the trousers
OUTFITS = {"outfit_1": {"sleeve": .86, "wide": .010, "skirt": (.24, .085), "legs": .006, "boots": .36}, "outfit_2": {"sleeve": .84, "wide": .034, "skirt": (.62, .150), "legs": .010, "boots": .30},
           "outfit_3": {"sleeve": .10, "wide": .004, "skirt": None, "legs": .010, "boots": .26}, "outfit_4": {"sleeve": .66, "wide": .026, "skirt": (.17, .060), "legs": .012, "boots": .16}}

# brow turn, brow height, eye opening, iris size, mouth corners, mouth size, look down, eyes happily closed
FACES = {"calm": (0, 0, 1, 1, .1, 1, 0, 0), "narrow_eyes_small_mouth": (.25, -.001, .58, 1, -.1, .62, .1, 0), "hard_brows_tight_mouth": (1, -.005, .78, .92, -.7, .95, 0, 0),
         "wide_mouth_hard_brows": (1.1, -.004, 1.08, .80, -.2, 1.55, 0, 0), "low_brows_eyes_down": (-.95, .002, .62, 1, -.8, .8, .45, 0), "wide_eyes": (-.6, .007, 1.28, .68, -.5, .9, 0, 0),
         "raised_brows": (-.25, .008, 1.08, .95, -.25, .8, 0, 0), "smile_soft_eyes": (-.2, .003, .80, 1.02, 1, 1.1, 0, .55), "hurt": (.7, -.004, .16, 1, -.9, 1.2, .1, 0), "fight": (.85, -.004, .84, .92, -.35, .8, 0, 0)}
# width and height of the open mouth for each sound
MOUTHS = {"aa": (.92, 1.0), "ih": (1.15, .42), "ou": (.50, .55), "ee": (1.10, .62), "oh": (.62, .90)}


def hair_strand(root, way, fall, length, width, bend=0.0, rows=8):
    """A lock of hair: starts in one direction, then falls."""
    at, way, path, sizes = np.array(root, float), np.array(way, float), [], []
    way /= np.linalg.norm(way)
    for r in range(rows):
        f = r / (rows - 1)
        path.append(at.copy())
        size = width * (1 - f ** 2.2) * (.72 + .5 * f) + .0008
        sizes.append((size, size * .42))
        way = way + np.array((bend * .12, 0, -fall))
        way /= np.linalg.norm(way)
        at = at + way * length / (rows - 1)
    return tube(path, sizes, 7), np.repeat(np.linspace(0, 1, rows), 7)


class Person(Body):
    def __init__(self, character, collection, articulated=False):
        self.articulated = articulated
        self.fitting = character.get("fitting", {}) if STYLE.get("directed") else {}
        self.light = character.get("simplify", False)
        self.finish = STYLE.get("name") if "bounce" in STYLE and not self.light else None
        self.cinematic = character.get("cinematic", False) or "portrait" in character["source"]["parts"]
        self.parts = parts = character["source"]["parts"]
        self.fit = parts.get("portrait", {})
        self.id, self.where = character["id"], collection
        # Old projects keep their original strand pattern. A new design carries its own geometry.
        pattern = tuple(parts.get(k) for k in ("hair", "sweep", "wave", "volume", "spacing", "jaw"))
        self.random = random.Random(repr(pattern) if "volume" in parts else character["id"])
        shape, self.outfit = SHAPES[parts["body"]], OUTFITS[parts["outfit"]]
        span = parts.get("shoulders", 1)
        x, y, z = shape["shoulder"]
        shape = {**shape, "skull": shape["skull"] * parts.get("head_size", 1), "shoulder": (x * span, y, z),
                 "torso": [(at, w * (1 + (span - 1) * max(0, 1 - abs(z - at) / .22)), d, off)
                           for at, w, d, off in shape["torso"]]}
        self.outfit = dict(self.outfit)
        self.outfit["sleeve"] = min(.98, self.outfit["sleeve"] * parts.get("sleeves", 1))
        self.outfit["wide"] *= parts.get("cuffs", 1)
        if self.outfit["skirt"]:
            length, flare = self.outfit["skirt"]
            self.outfit["skirt"] = length * parts.get("hem", 1), flare * parts.get("flare", 1)
        if self.fit.get("tailored"):
            self.outfit.update(skirt=None, sleeve=.96, wide=.011)
        self.male, self.shape = parts["body"] == "male", shape
        self.build = parts.get("build", 1.0)
        rest = self._joints(shape)
        armature = self._skeleton(rest)
        super().__init__(armature, {name: name for name in rest if name not in ("leftToes", "rightToes")}, rest)
        self.scale = parts.get("height", 1.0)
        armature.scale = (self.scale,) * 3
        self._colours()
        self._body()
        self._head()
        self._hair()
        self._pieces()
        if self.fit:
            self._portrait_details()
        if character.get("eye_patch"):
            side = 1 if character["eye_patch"] == "left" else -1
            k = self.shape["skull"]
            centre = self.head_centre + np.array((side * .037, -.098, self.fit.get("eyes_y", -.01))) * k
            patch = ball(centre, (.032 * k, .009 * k, .026 * k))
            band = tube(self.head_centre + np.array([(-side * .083, -.038, .034), (0, -.103, .014),
                                                     (side * .040, -.097, -.008), (side * .085, -.026, -.016)]) * k,
                        [.0035] * 4, 8)
            obj = mesh_object(f"{self.id} eye patch", *join([patch, band]), flat("Patch", INK), where=self.where)
            self.dress(obj, {"head": 1.}, outline=False)
        for feature in parts.get("sculpt", []):
            self._sculpt(feature)

    def _sculpt(self, feature):
        """A tapered curve in centimetres, attached to a bone. Each design can have its own topology."""
        anchor = feature["anchor"]
        centre = self.head_centre if anchor == "head" else np.array(self.rest[anchor])
        controls = np.array([feature[key] for key in ("start", "bend", "end")]) / 100
        # Keep limb accents attached even when a design estimates the limb radius too generously.
        if anchor.startswith("left"):
            root = controls[0]
            limit = .034 if anchor == "leftFoot" else .046
            offset = np.clip(root, -limit, limit) - root
            controls += offset
        t = np.linspace(0, 1, 12)[:, None]
        curve = (1 - t) ** 2 * controls[0] + 2 * (1 - t) * t * controls[1] + t ** 2 * controls[2]
        width = np.linspace(feature["width"], feature["tip"], len(curve)) / 100
        material = toon(f"{self.id} detail", linear(feature["colour"]))
        for sign in (1, -1) if feature["mirror"] else (1,):
            joint = anchor.replace("left", "right") if sign < 0 else anchor
            path = (centre + curve) * (sign, 1, 1)
            geometry = tube(path, [(w, w * feature["thickness"]) for w in width], 9)
            item = mesh_object(f"{self.id} {joint} detail", *geometry, material, where=self.where)
            self.dress(item, {joint: 1.0})

    # --- building ---

    def _joints(self, s):
        rest = {name: (0, .004, s[name]) for name in ("hips", "spine", "chest", "neck", "head")}
        down = np.array((.66, .02, -.75)) / np.linalg.norm((.66, .02, -.75))
        for side, sign in (("left", 1), ("right", -1)):
            flip = np.array((sign, 1, 1))
            shoulder = np.array(s["shoulder"])
            elbow = shoulder + down * s["arm"][0]
            hand = elbow + down * s["arm"][1] + (0, -.012, 0)
            leg = s["hips"] - .035
            for name, at in ((f"{side}UpperArm", shoulder), (f"{side}LowerArm", elbow), (f"{side}Hand", hand), (f"{side}UpperLeg", (s["thigh"], 0, leg)),
                             (f"{side}LowerLeg", (s["thigh"] + .004, -.012, leg * .535)), (f"{side}Foot", (s["thigh"] + .006, .018, .078)), (f"{side}Toes", (s["thigh"] + .012, -.125, .022))):
                rest[name] = tuple(np.array(at) * flip)
        return rest

    def _skeleton(self, rest):
        parents = {"spine": "hips", "chest": "spine", "neck": "chest", "head": "neck"}
        for side in ("left", "right"):
            parents |= {f"{side}UpperArm": "chest", f"{side}LowerArm": f"{side}UpperArm", f"{side}Hand": f"{side}LowerArm",
                        f"{side}UpperLeg": "hips", f"{side}LowerLeg": f"{side}UpperLeg", f"{side}Foot": f"{side}LowerLeg"}
        return self.armature_for({name: rest[name] for name in ("hips", *parents)}, parents)

    def _colours(self):
        colour = {name: linear(self.parts[name]) for name in ("hair_colour", "eye_colour", "skin_colour", "outfit_colour", "piece_colour")}
        self.colour = colour
        cloth = colour["outfit_colour"]
        trim = tuple(c * .45 + .42 * t for c, t in zip(cloth[:3], (.9, .85, .75))) + (1,)
        if self.fit.get("tailored"):
            trim = tint(cloth, 1.1)
        zones = [("cloth", cloth, CLOTH_SHADE, None), ("cloth", trim, CLOTH_SHADE, .013), ("boot", tint(cloth, .34), CLOTH_SHADE, None)]
        if "hem" in self.parts:
            zones.extend([("panel", tint(cloth, .19), CLOTH_SHADE, None),
                          ("piping", trim, CLOTH_SHADE, None)])
        if "trouser_colour" in self.parts:
            zones.append(("trousers", linear(self.parts["trouser_colour"]), CLOTH_SHADE, None))
        if "gloves" in self.parts["pieces"]:
            zones.append(("glove", colour["piece_colour"], CLOTH_SHADE, None))
        self.skin = toon(f"{self.id} skin", colour["skin_colour"], SKIN_SHADE, .25, zones)
        self.cloth = toon(f"{self.id} cloth", cloth, zones=[("trim", trim, CLOTH_SHADE, None)])
        self.piece = toon(f"{self.id} pieces", colour["piece_colour"])
        hair = colour["hair_colour"]
        shine = tuple(min(1, c * 1.25 + .10) for c in hair[:3]) + (1,)
        hair_zones = [("shine", shine, (.62, .60, .80, 1), None)]
        if self.finish:
            hair_zones = [("strand", tint(hair, .53), CLOTH_SHADE, None),
                          ("shine", shine, (.62, .60, .80, 1), None),
                          ("glint", STYLE.get("rim", STYLE["edge"]), CLOTH_SHADE, None)]
        self.hair = toon(f"{self.id} hair", hair, (.52, .50, .70, 1), .13 if self.finish else .55, hair_zones)

    def weights(self, points):
        """How much each bone moves each point: the nearest ones, softly mixed."""
        r = self.rest
        bones = [("hips", r["hips"] - Vector((0, 0, .05)), r["spine"], .13), ("spine", r["spine"], r["chest"], .11), ("chest", r["chest"], r["neck"], .13), ("neck", r["neck"], r["head"], .05)]
        for side in ("left", "right"):
            for name, end, size in (("UpperArm", "LowerArm", .055), ("LowerArm", "Hand", .042), ("UpperLeg", "LowerLeg", .080), ("LowerLeg", "Foot", .056), ("Foot", "Toes", .040)):
                bones.append((side + name, r[side + name], r[side + end], size))
            hand = r[side + "Hand"]
            bones.append((side + "Hand", hand, hand + (hand - r[side + "LowerArm"]).normalized() * .09, .040))
        near = np.stack([along(points, a, b)[0] / size for _, a, b, size in bones])
        for number, (name, *_) in enumerate(bones):  # nothing crosses from one side to the other
            sign = 1 if name.startswith("left") else -1 if name.startswith("right") else 0
            if sign:
                near[number] += np.clip(-points[:, 0] * sign, 0, 1) * 60
        soft = np.exp(-(near - near.min(0)) * 5)
        soft[soft < .02] = 0
        return {name: w for (name, *_), w in zip(bones, soft / soft.sum(0))}

    def _hands(self, wrist, elbow):
        """Closed fists. In the resting pose the thumb points forward and the palm faces the body."""
        big = self.shape["hand"]
        out = (wrist - elbow) / np.linalg.norm(wrist - elbow)
        palm = np.cross((0, 1, 0), out)
        palm *= -np.sign(palm[0]) / np.linalg.norm(palm)
        spot = lambda far, forward, inward: wrist + (out * far + np.array((0, -1, 0)) * forward + palm * inward) * big
        shapes = [tube([spot(f, 0, .002) for f in (-.012, .008, .030, .052)], [(.020 * big, .024 * big), (.021 * big, .029 * big), (.020 * big, .036 * big), (.017 * big, .036 * big)], 14)]
        relaxed = list(shapes)
        for i in range(4):
            y = .0265 - .0175 * i
            size = (.0112 - .0008 * abs(i - 1)) * big
            length = (.074, .082, .075, .061)[i]
            relaxed.append(tube([spot(.04 + length * t, y * (1 + .48 * t), -.005 + .015 * t * t)
                                 for t in np.linspace(0, 1, 6)], [size, size, size, size * .94, size * .8, size * .45], 10))
            shapes.append(tube([spot(*p) for p in ((.040, y, -.008), (.066, y, -.009), (.080, y, .004), (.078, y, .020), (.060, y, .028), (.046, y, .022))], [size] * 6, 10))
        shapes.append(tube([spot(*p) for p in ((.012, .026, .006), (.034, .040, .016), (.056, .034, .032), (.066, .012, .036))], [.013 * big, .0125 * big, .0115 * big, .0095 * big], 10))
        relaxed.append(tube([spot(*p) for p in ((.012, .026, .006), (.032, .045, .015), (.047, .055, .02), (.062, .061, .024))],
                            [.013 * big, .0125 * big, .0115 * big, .008 * big], 10))
        # Keep matching rings along each finger so both poses use the same skinned mesh.
        points, faces = join(shapes) if self.articulated else melt(join(shapes), .0048)
        opened, _ = join(relaxed)
        self.fingers = []
        self.hands, self.joints = {}, {}
        for side, shape in (("left", (points, faces)), ("right", mirrored((points, faces)))):
            glove = np.full(len(points), 1.0)
            hand = mesh_object(f"{self.id} {side} hand", *shape, self.skin, attributes={"cloth": -glove, "boot": -glove, "glove": glove}, where=self.where)
            self.dress(hand, {f"{side}Hand": 1.0})
            if not self.articulated:
                continue
            target = opened if side == "left" else opened * (-1, 1, 1)
            if self.fitting:
                self.hands[side] = hand
                self.joints[side] = []
                move_points(hand, target)
                hand.shape_key_add(name="Open palm")
                start = len(shapes[0][0])
                for digit, (verts, _) in zip(("Index", "Middle", "Ring", "Little", "Thumb"), shapes[1:]):
                    # Each joint carries the downstream rings. Add the next joint's
                    # relative bend, so full closure reproduces the original fist.
                    end = start + len(verts)
                    rings = (shape[0][start:end] - target[start:end]).reshape(-1, 10, 3)
                    previous = np.zeros((10, 3))
                    keys = []
                    first = 0
                    for label, stop in zip(("Base", "Middle", "Tip"), (1, 3, 5) if digit != "Thumb" else (1, 2, 3)):
                        delta = np.zeros_like(rings)
                        delta[first:stop+1] = rings[first:stop+1] - previous
                        delta[stop+1:] = rings[stop] - previous
                        coords = target.copy()
                        coords[start:end] += delta.reshape(-1, 3)
                        key = hand.shape_key_add(name=f"{digit} {label}", from_mix=False)
                        key.data.foreach_set("co", coords.astype("f").ravel())
                        keys.append(key)
                        previous, first = rings[stop], stop+1
                    self.joints[side].append(keys)
                    self.fingers.extend(keys)
                    start = end
                continue
            hand.shape_key_add(name="Fist")
            key = hand.shape_key_add(name="Open palm")
            key.data.foreach_set("co", target.astype(np.float32).ravel())
            self.fingers.append(key)

    def _body(self):
        s, o, r, b = self.shape, self.outfit, self.rest, self.build
        self.head_centre = np.array(r["head"]) + (0, -.012, .118 * s["skull"])
        shapes = [tube([(0, y, z) for z, _, _, y in s["torso"]], [(a * b, c * b) for _, a, c, _ in s["torso"]], 24)]
        shoulder, elbow, hand = (np.array(r[f"left{n}"]) for n in ("UpperArm", "LowerArm", "Hand"))
        hip, knee, foot, toes = (np.array(r[f"left{n}"]) for n in ("UpperLeg", "LowerLeg", "Foot", "Toes"))
        u, l, ul, ll = s["upper_arm"], s["lower_arm"], s["upper_leg"], s["lower_leg"]
        span, cuff, wide = np.linalg.norm(elbow - shoulder), o["sleeve"], o["wide"]
        inward = shoulder + (-.045, 0, .012)
        if self.fit.get("tailored"):
            inward = shoulder + (-.096, 0, -.014)
            shoulder = shoulder + (0, 0, -.022)
        path, sizes = [inward], [u[0] * 1.02 * b]
        for f in np.linspace(.04, 1, 22):
            t = f * 2
            size = np.interp(t, (0, .5, 1, 1.35, 2), (*u, l[1], l[2])) * b
            if f < cuff:
                size += .005 + wide * (f / cuff) ** 1.6
            path.append(shoulder + (elbow - shoulder) * min(t, 1) + (hand - elbow) * max(0, t - 1))
            sizes.append(size)
        arm = [tube(path, sizes)]
        self._hands(hand, elbow)
        path, sizes = [hip + (-.01, .006, .05)], [ul[0] * 1.05 * b]
        for f in np.linspace(0, 1, 22):
            t = f * 2
            size = np.interp(t, (0, .55, 1, 1.35, 2), (*ul, ll[1], ll[2])) * b
            z = np.interp(t, (0, 1, 2), (hip[2], knee[2], foot[2]))
            if z > o["boots"]:
                size += o["legs"] * np.interp(t, (0, .5, 1.6), (.3, .8, 1.3))
            else:
                size += .009 + .006 * (z > o["boots"] - .03)
            path.append(hip + (knee - hip) * min(t, 1) + (foot - knee) * max(0, t - 1) + (0, .012 * math.sin(max(0, t - 1) * math.pi), 0))
            sizes.append(size)
        leg = [tube(path, sizes), tube([foot + (0, .040, -.034), foot + (0, .018, -.028), foot + (.002, -.045, -.034), toes + (0, .015, .010), toes + (0, -.035, .008), toes + (0, -.055, .004)],
                                       [(.026, .032), (.040, .048), (.042, .042), (.044, .032), (.036, .024), (.018, .014)], 14)]
        half = arm + leg
        points, faces = melt(join(shapes + half + [mirrored(x) for x in half]), .016 if self.light else .0105)
        far_arm = [along(points, r[f"{side}UpperArm"], r[f"{side}LowerArm"]) + along(points, r[f"{side}LowerArm"], np.array(r[f"{side}Hand"]) + (np.array(r[f"{side}Hand"]) - r[f"{side}LowerArm"]) * .45) for side in ("left", "right")]
        down_arm = np.full(len(points), -1.0)
        for upper, f, lower, g in far_arm:
            on_arm = (np.minimum(upper, lower) < .075) & (abs(points[:, 0]) > abs(shoulder[0]) - .01) & (points[:, 2] > .65)
            place = np.where(upper < lower, f * .5, .5 + g * .725)
            down_arm = np.where(on_arm, place, down_arm)
        neck = s["neck"] - .012
        around = np.hypot(points[:, 0], points[:, 1]) - (s["torso"][-1][1] + .014) * b
        notch = np.where((points[:, 1] < 0) & (abs(points[:, 0]) < .062), neck - (.062 - abs(points[:, 0])) * 1.7 - points[:, 2], 1)
        collar = np.minimum(np.maximum(neck - points[:, 2], around), notch)
        sleeve = (cuff - down_arm) * span * 2
        cloth = np.where(down_arm >= 0, np.minimum(sleeve, np.where(points[:, 2] > neck - .15, collar + .2, 1)), collar)
        boot = o["boots"] - points[:, 2]
        self.neck_line = neck
        attributes = {"cloth": cloth, "boot": boot, "glove": np.where(down_arm >= 0, (down_arm - .80) * span * 2, -1)}
        if "trouser_colour" in self.parts:
            attributes["trousers"] = np.minimum(s["spine"] - .035 - points[:, 2], -boot)
        if "hem" in self.parts:
            x, y, z = points.T
            waist = s["spine"]
            sash = .038 * self.parts["hem"] - abs(z - waist - .015)
            if self.parts["outfit"] == "outfit_2":
                lapel = .018 - np.minimum(abs(x - (z - neck + .15) * .54),
                                          abs(x + (z - neck + .15) * .54) + np.maximum(neck - .15 - z, 0))
            else:
                lapel = .025 - abs(abs(x) - (.075 + .035 * np.sin((z - waist) * 16)))
            panel = np.maximum(sash, np.where((y < 0) & (z > waist) & (down_arm < 0), lapel, -1))
            if not o["skirt"]:
                panel = np.maximum(panel, np.minimum(waist - z, -boot))
            attributes["panel"] = np.minimum(panel, cloth)
            attributes["piping"] = np.minimum(cloth, .008 - abs(sash))
        if self.finish:
            # Sculpt compressed cloth near the elbows, underarm and waist in rest space.
            # Skin weights carry the folds through the performance.
            x, y, z = points.T
            covered = np.clip(cloth / .02, 0, 1)
            sleeve_phase = 86 * down_arm + 37 * y + 12 * abs(x)
            tension = np.exp(-((down_arm - .49) / .22) ** 2)
            folds = np.sin(88 * (z - s["spine"]) - 20 * np.abs(x) + 6 * np.sin(x * 24))
            wrinkle = np.where(down_arm > 0, np.sin(sleeve_phase) * tension * .006,
                               folds * .003 * np.exp(-((z - s["spine"] - .088) / .086) ** 2))
            points[:, 1] += np.sign(y) * covered * wrinkle
        if self.fit.get("tailored"):
            attributes["panel"] = attributes["piping"] = np.full(len(points), -1.)
            attributes["cloth"] = np.maximum(cloth, neck + .015 - points[:, 2])
        skin = mesh_object(f"{self.id} body", points, faces, self.skin, attributes=attributes, where=self.where)
        self.dress(skin, self.weights(points))
        if o["skirt"] and not self.fitting.get("coat"):
            self._skirt(*o["skirt"])

    def _skirt(self, length, flare):
        rows, n, b = 9, 40, self.build
        top, waist = self.shape["spine"] + .015, [t for t in self.shape["torso"] if t[0] >= self.shape["spine"] - .02][0]
        angle = np.linspace(math.radians(-90 + 13), math.radians(270 - 13), n)
        points, trim = [], []
        for r in range(rows):
            f = r / (rows - 1)
            size = np.array((waist[1] * b + .012, waist[2] * b + .014)) + np.array((flare * .9 + .035, flare + .035)) * f ** .75
            fold = 1 + .035 * f * np.cos(angle * 9)
            points.append(np.stack([np.cos(angle) * size[0] * fold, np.sin(angle) * size[1] * fold + .004, np.full(n, top - (length + .06) * f)], 1))
            trim.append(np.maximum(.018 - (1 - f) * (length + .06), np.array([.01 if i in (0, n - 1) else -.012 for i in range(n)])))
        faces = [(r * n + i, (r + 1) * n + i, (r + 1) * n + i + 1, r * n + i + 1) for r in range(rows - 1) for i in range(n - 1)]
        points = np.concatenate(points)
        skirt = mesh_object(f"{self.id} skirt", points, faces, self.cloth, attributes={"trim": np.concatenate(trim)}, where=self.where)
        f = np.clip((top - points[:, 2] - .05) / .40, 0, 1) ** .8 * .82
        left = np.clip(.5 + points[:, 0] / .16, 0, 1)
        self.dress(skirt, {"hips": 1 - f, "leftUpperLeg": f * left, "rightUpperLeg": f * (1 - left)}, open_edge=True)

    def _head(self):
        k, n, rings = self.shape["skull"], 40, 34
        up = np.linspace(-np.pi / 2 * .985, np.pi / 2 * .985, rings)
        points = []
        for a in up:
            z, ring = math.sin(a), math.cos(a)
            angle = np.linspace(0, 2 * np.pi, n, endpoint=False)
            x, y = np.cos(angle) * ring, np.sin(angle) * ring
            low = max(0, -z)
            jaw = 1 - (.50 if self.male else .58) * low ** (2.0 if self.male else 1.7)
            jaw *= 1 + (self.parts.get("jaw", 1) - 1) * min(1, low * 1.7)
            if self.fit:
                jaw *= 1 + .35 * low ** 3
            elif self.finish:
                jaw *= 1 + .22 * low ** 3
            front = y < 0
            if self.fitting:
                # Ease the orbital plane into the temple before ray casting the
                # drawing. The profile and all eyelid layers share this surface.
                mask = math.exp(-((z + .11) / .38) ** 4) * (1 - np.cos(angle)**6)
                y = np.where(front, y - (ring + y) * mask * self.fitting["orbit_flatness"], y)
            x = x * .086 * self.fit.get("width", 1) * jaw * (1 - .06 * np.where(front, abs(y), 0))
            y = np.where(front, y * (.093 - .018 * low), y * (.108 - .060 * low ** .8)) - .012 * low
            z = z * .108 if z > 0 else z * (.118 if self.male else .112)
            points.append(np.stack([x, y, np.full(n, z)], 1))
        points = np.concatenate(points) * k
        smooth_skull = points.copy()
        nose = np.exp(-((points[:, 0] / (.0085 * k)) ** 2 + ((points[:, 2] + .036 * k) / (.012 * k)) ** 2)) * (points[:, 1] < 0)
        points[:, 1] -= nose * (.0095 if self.male else .0075) * k
        faces = [(r * n + i, r * n + (i + 1) % n, (r + 1) * n + (i + 1) % n, (r + 1) * n + i) for r in range(rings - 1) for i in range(n)]
        faces += [tuple(reversed(range(n))), tuple(range((rings - 1) * n, rings * n))]
        self.skull = points
        ears = [ball((sign * .088 * k * self.fit.get("width", 1), .014 * k, -.012 * k), (.010 * k, .018 * k, .026 * k), 10, 8) for sign in (1, -1)]
        shape = join([(points, faces), *ears])
        skin = self.colour["skin_colour"]
        zones, attributes, wash = [], {}, None
        if self.finish:
            # Place the fringe shadow and flushed cheeks in head space, so they turn with the face.
            x, y, z = shape[0].T / k
            blush = (skin[0], skin[1] * .77, skin[2] * .85, 1)
            attributes["blush"] = np.exp(-((abs(x)-.049)/.025)**2 - ((z+.036)/.012)**2) * (y < 0)
            wash = ("blush", blush)
            fringe = .025 + .010 * np.sin(x * 162) - .014 * (abs(x) / .079)**2
            attributes["fringe"] = np.minimum(-y, z - fringe)
            zones = [("fringe", tint(skin, .68), SKIN_SHADE, None)]
        plain = toon(f"{self.id} face", skin, SKIN_SHADE, .15, zones, wash=wash)
        head = mesh_object(f"{self.id} head", shape[0] + self.head_centre, shape[1], plain, attributes=attributes, where=self.where)
        # A round face catches light in blotches. Softer directions keep the shadow edge clean.
        around = shape[0] / (np.linalg.norm(shape[0], axis=1)[:, None] + 1e-9)
        head.data.normals_split_custom_set_from_vertices((around * (1, 1, .55) / np.linalg.norm(around * (1, 1, .55), axis=1)[:, None]).tolist())
        self.dress(head, {"head": 1.0})
        # The nose would throw a ragged shadow on the cheek. A smaller head without a nose, which no camera sees, casts the shadow.
        head.visible_shadow = False
        shade = mesh_object(f"{self.id} head shade", smooth_skull * .97 + self.head_centre, faces, plain, where=self.where)
        shade.visible_camera = False
        self.dress(shade, {"head": 1.0}, outline=False)
        self._face(points, k)

    def _face(self, skull, k):
        """Eyes, brows and mouth are flat drawings laid on the head, redrawn for every pose."""
        from mathutils.bvhtree import BVHTree
        n = 40
        faces = [(r * n + i, r * n + (i + 1) % n, (r + 1) * n + (i + 1) % n, (r + 1) * n + i) for r in range(33) for i in range(n)]
        tree = BVHTree.FromPolygons(skull.tolist(), faces)
        self.grid_x, self.grid_z = np.linspace(-.085 * k, .085 * k, 61), np.linspace(-.115 * k, .085 * k, 61)
        self.grid = np.array([[(tree.ray_cast((x, -1, z), (0, 1, 0))[0] or Vector((0, -.02, 0))).y for z in self.grid_z] for x in self.grid_x])
        eye, line = self.colour["eye_colour"], (*(c * .10 + i * .90 for c, i in zip(self.colour["hair_colour"][:3], INK[:3])), 1)
        colours = [("white", (.90, .92, .97, 1)), ("iris", tint(eye, .75)), ("iris low", tuple(min(1, c * 1.6 + .10) for c in eye[:3]) + (1,)), ("pupil", tint(eye, .10)), ("shine", (1, 1, 1, 1)),
                   ("line", INK), ("brow", line), ("mouth", (.17, .012, .025, 1)), ("tongue", (.62, .13, .14, 1)), ("nose", tuple(a * b for a, b in zip(self.colour["skin_colour"][:3], SKIN_SHADE)) + (1,))]
        if self.finish:
            accent = STYLE.get("rim", STYLE["edge"])
            iris_light = tuple(min(1., c * 1.75 + a * .16) for c, a in zip(eye[:3], accent)) + (1.,)
            colours.extend([("iris light", iris_light), ("reflection", tuple(v * .64 for v in accent[:3]) + (1.,)),
                            ("crease", tint(self.colour["skin_colour"], .48)),
                            ("sclera shade", (.48, .50, .63, 1)), ("highlight", (1.6, 1.6, 1.6, 1))])
        self.face_slots = {name: i for i, (name, _) in enumerate(colours)}
        drawing = self._draw({"face": "calm", "strength": 1, "mouth": {}, "blink": 0, "look": 0})
        points, all_faces, slots, count = [], [], [], 0
        self.eye_side = []
        self.iris_indices = {1: [], -1: []}
        for name, flat_points, layer, kind in drawing:
            m = len(flat_points)
            centre = flat_points[:, 0].mean()
            sign = int(np.sign(centre)) if abs(centre) > .008*k else 0
            self.eye_side.extend([sign] * m)
            if name == "iris":
                self.iris_indices[sign].extend(range(count, count+m))
            all_faces += [(count + i, count + i + 1, count + i + 1 + m // 2, count + i + m // 2) for i in range(m // 2 - 1)] if kind == "strip" else [tuple(range(count, count + m))]
            slots += [self.face_slots[name]] * (len(all_faces) - len(slots))
            points.append(self._lay(flat_points, layer if self.finish else 0))
            count += m
        self.eye_side = np.asarray(self.eye_side)
        self.face = mesh_object(f"{self.id} drawing", np.concatenate(points) + self.head_centre, all_faces, [flat(f"{self.id} {name}", colour) for name, colour in colours], smooth=False, where=self.where)
        self.face.data.polygons.foreach_set("material_index", slots)
        self.face.visible_shadow = False
        self.dress(self.face, {"head": 1.0}, outline=False)

    def _lay(self, points, lift):
        x, z = np.clip(points[:, 0], self.grid_x[0], self.grid_x[-1]), np.clip(points[:, 1], self.grid_z[0], self.grid_z[-1])
        fx, fz = (x - self.grid_x[0]) / (self.grid_x[1] - self.grid_x[0]), (z - self.grid_z[0]) / (self.grid_z[1] - self.grid_z[0])
        i, j = np.minimum(fx.astype(int), 59), np.minimum(fz.astype(int), 59)
        a, b = fx - i, fz - j
        g = self.grid
        y = g[i, j] * (1 - a) * (1 - b) + g[i + 1, j] * a * (1 - b) + g[i, j + 1] * (1 - a) * b + g[i + 1, j + 1] * a * b
        return np.stack([points[:, 0], y - .0012 - lift * .00055, points[:, 1]], 1)

    def _draw(self, want):
        """Every drawn shape as (colour, 2D points, layer, kind). The number of points never changes."""
        k, male = self.shape["skull"], self.male
        calm, goal = np.array(FACES["calm"], float), np.array(FACES[want["face"]], float)
        turn, high, wide, iris, corners, size, down, smile = calm + (goal - calm) * (.45 + .55 * want["strength"])
        if self.fit:
            smile *= .38
        wide = max(.03, wide * (1 - want["blink"]))
        w, h, middle, level = (.0205, .0145, .0370, -.010) if male else (.0218, .0210, .0355, -.014)
        level = self.fit.get("eyes_y", level)
        if self.finish and not self.fit:
            # Wider, tapered lids and smaller whites give close-ups a less startled resting pose.
            h *= .78 if self.finish in ("nocturne", "impact") else .88
            w *= 1.05
            wide *= .94
            smile *= .42
        w *= self.parts.get("eyes", 1)
        h *= self.parts.get("eyes", 1) * self.parts.get("opening", 1)
        middle = min(.072 - w, middle * self.parts.get("spacing", 1))
        slope = .0028 + self.parts.get("tilt", 0) * .010
        iris *= self.parts.get("eyes", 1)
        out = []

        def strip(a, b):
            return np.concatenate([a, b])

        def fan(x, z, a, b, count=18, squeeze=None):
            angle = np.linspace(0, 2 * np.pi, count, endpoint=False)
            points = np.stack([x + np.cos(angle) * a, z + np.sin(angle) * b], 1)
            return squeeze(points) if squeeze else points

        for sign in (1, -1):
            u = np.linspace(-1, 1, 17)
            top = lambda q: level + h * wide * np.clip(1 - np.abs(q) ** 2.4, 0, 1) ** .62 + slope * q
            low = lambda q: level - h * (.62 * min(1, wide * 1.15) - 1.0 * smile * .75) * np.clip(1 - np.abs(q) ** 2.2, 0, 1) ** .8 + slope * q
            x = middle + u * w
            upper, lower = top(u), np.minimum(low(u), top(u))
            place = lambda a, b: np.stack([sign * a, b], 1) * k

            def inside(points):
                q = np.clip((points[:, 0] - middle) / w, -.97, .97)
                return np.stack([middle + q * w, np.clip(points[:, 1], np.minimum(low(q), top(q)), top(q))], 1)

            see = want["look"] * sign * .005
            cx, cz = middle - .0015 + see, level + .0005 - down * .006
            rx, rz = (.0088, .0112) if male else (.0118, .0168)
            if self.finish:
                rx *= 1.08
                rz *= .83
                cz += h * smile * .5
                # Build every glint in eye coordinates and clip to the moving eyelid.
                def facet(name, a, b, width, height, layer):
                    pts = fan(cx + a * rx * iris, cz + b * rz * iris, rx * width * iris, rz * height * iris, 28, inside)
                    out.append((name, place(*pts.T), layer, "fan"))

                out.append(("sclera shade", strip(place(x, upper), place(x, upper * .71 + lower * .29)), 1.35, "strip"))
                facet("line", 0, 0, 1.04, 1.03, 2)
                facet("iris", 0, -.035, .92, .91, 2.6)
                facet("iris low", 0, -.36, .78, .55, 3)
                facet("iris light", 0, -.59, .57, .29, 3.5)
                if self.fitting:
                    arc = np.linspace(-.64, .64, 20)
                    edge = -.24 - .56 * np.sqrt(1 - arc**2)
                    for layer, colour, lift in ((3.7, "reflection", 0), (3.8, "iris light", .065)):
                        def band(d):
                            return place(*inside(np.stack([cx + arc*rx*iris, cz + (edge+lift+d)*rz*iris], 1)).T)
                        out.append((colour, strip(band(0), band(.052*(1-(arc/.64)**2))), layer, "strip"))
                facet("iris", 0, -.14, .64, .48, 4)
                facet("pupil", 0, .09, .44, .58, 4.5)
                facet("reflection", .28 * sign, .46, .53, .10, 5)
                facet("highlight", -.42 * sign, .43, .235, .17, 5.5)
                facet("shine", .52 * sign, -.41, .105, .082, 5.5)
                if self.finish == "jewel":
                    facet("highlight", -.12 * sign, .34, .055, .20, 5.7)
                    facet("highlight", -.12 * sign, .34, .22, .04, 5.7)
                    facet("shine", -.38 * sign, -.48, .085, .065, 5.5)
                    for a in np.linspace(-1.08, 1.08, 9):
                        direction = np.array([math.sin(a), -math.cos(a)])
                        radial = np.array([.69 * direction + v * np.array([direction[1], -direction[0]])
                                           for v in (-.036, .036)] + [.48 * direction])
                        points = inside((cx, cz) + radial * (rx, rz) * iris)
                        out.append(("iris light", place(*points.T), 4.4, "fan"))
                # A split line over the lid, tapering at both ends.
                arc = np.linspace(-.69, .86, 15)
                fold = top(arc) + .0078 - .003 * arc ** 2
                taper = .0010 * np.sin(np.linspace(0, math.pi, len(arc)))
                out.append(("crease", strip(place(middle + arc * w, fold),
                                            place(middle + arc * w, fold + taper)), 3, "strip"))
                for j in range(3 if self.finish == "impact" else 2):
                    a = .84 - j * .16
                    z = min(top(a), low(a))
                    start = middle + a * w
                    tick = np.array([(start - .0008, z), (start + .0035, z - .003), (start + .0006, z)])
                    out.append(("line", place(*tick.T), 6, "fan"))
            else:
                for name, points, layer in (
                        ("iris", fan(cx, cz, rx * iris, rz * iris, squeeze=inside), 2), ("iris low", fan(cx, cz - rz * .42 * iris, rx * .72 * iris, rz * .48 * iris, squeeze=inside), 3),
                        ("pupil", fan(cx, cz + .001, rx * .46 * iris, rz * .52 * iris, squeeze=inside), 4), ("shine", fan(cx - sign * .0042, cz + rz * .46, rx * .30, rz * .24, 12, inside), 5),
                        ("shine", fan(cx + sign * .0040, cz - rz * .45, rx * .15, rz * .12, 10, inside), 5)):
                    out.append((name, place(points[:, 0], points[:, 1]), layer, "fan"))
            if self.cinematic or self.finish:
                # A narrow upper lash and a lower crescent keep the iris readable in close views.
                if not self.finish:
                    arc = np.linspace(-.94, .94, 17)
                    iris_x = cx + arc * rx * iris
                    edge = cz - np.sqrt(1 - arc ** 2) * rz * iris
                    lower_arc = inside(np.stack([iris_x, edge], 1))
                    upper_arc = inside(np.stack([iris_x, edge + .0014], 1))
                    out.append(("line", strip(place(*lower_arc.T), place(*upper_arc.T)), 4, "strip"))
                for j in range(3):
                    a = .83 - .13 * j
                    start = middle + a * w
                    z = top(np.array([a]))[0]
                    lash = np.array([(start - .0014, z), (start + .0034, z + .006 - j * .0006), (start + .0007, z)])
                    out.append(("line", place(*lash.T), 7, "fan"))
            for a, b in ((0, .34), (.34, .67), (.67, 1)):  # short pieces, so the white follows the round face
                out.append(("white", strip(place(x, upper + (lower - upper) * a), place(x, upper + (lower - upper) * b)), 1, "strip"))
            thick = (.0016 + .0036 * np.clip((u + 1) / 2, 0, 1) ** .8) * (.85 if male else 1.25)
            if self.finish:
                thick *= (.78 + .24 * np.sin((u + 1) * math.pi / 2)) * (1 - np.abs(u) ** 9 * .95)
            wing = np.where(u > .85, (u - .85) * (.050 if self.finish else .030), 0)
            out.append(("line", strip(place(x + wing, upper + thick + wing * .5), place(x + wing, upper - .0006 + wing * .4)), 6, "strip"))
            lash = np.linspace(.15, 1, 9)
            lx = middle + lash * w
            out.append(("line", strip(place(lx, np.minimum(low(lash), top(lash)) + .0003), place(lx, np.minimum(low(lash), top(lash)) - .0008)), 6, "strip"))
            v = np.linspace(-1, 1, 11)
            bx = middle + .001 + v * w * 1.08
            arch = level + h + .0125 + high * 1.2 + .0030 * (1 - v ** 2) + turn * .0075 * v - .0015 * max(0, turn)
            full = (.0030 if male else .0016) * (1 - .75 * np.clip(v, 0, 1)) + .0004
            full *= self.parts.get("brow", 1) * (1 + .5 * self.parts.get("maturity", 0))
            age = self.parts.get("maturity", 0)
            if age > .25:
                brow_line = arch + full + .004
                out.append(("nose", strip(place(bx, brow_line), place(bx, brow_line + .0016 * age)), 2, "strip"))
                for offset in (0, .005):
                    crease = level - .75 * h - .004 - offset + .003 * v ** 2 + slope * v
                    out.append(("nose", strip(place(bx, crease), place(bx, crease - .002 * age)), 2, "strip"))
                cheek = .047 + .012 * v
                line = -.042 - .012 * v
                out.append(("nose", strip(place(cheek, line), place(cheek - .002 * age, line)), 2, "strip"))
            out.append(("brow", strip(place(bx, arch + full), place(bx, arch - full)), 7, "strip"))
        if self.finish and not self.fit:
            out.append(("crease", np.array([(-.0006, -.028), (-.0046, -.040), (.0004, -.043),
                                           (-.0026, -.039)]) * k, 3, "fan"))
            out.append(("shine", np.array([(.0005, -.037), (.0018, -.034), (.002, -.038)]) * k, 3, "fan"))
        if self.fit:
            out.append(("nose", np.array([(-.004, -.022), (-.009, -.038), (.002, -.041), (.007, -.038), (-.003, -.035)]) * k, 2, "fan"))
        out.append(("nose", np.array([(.0010, -.043), (.0062, -.0445), (.0010, -.0462)]) * k, 1, "fan"))
        sounds = {name: want["mouth"].get(name, 0) for name in MOUTHS}
        total = sum(sounds.values())
        if total > .02:
            mw, mh = (sum(MOUTHS[s][i] * v for s, v in sounds.items()) / total for i in (0, 1))
            gap = min(1, total) * mh * size
            mw = .72 + (mw - .72) * min(1, total * 1.5)
        else:
            mw, gap = .72, want.get("gap", 0)
        half, tall, at = .0165 * mw * (.75 + .25 * size), .0230 * gap, -.0700 if male else -.0655
        if self.finish and not self.fit:
            half *= 1.26
        if self.fit:
            at = self.fit["level"]
            half = self.fit["mouth"] * (.72 + .28 * corners) * mw / .85
            tall = max(tall, .009 * max(0, corners - .12))
        u = np.linspace(-1, 1, 15)
        curve = at + .0042 * corners * (u ** 2 - .4)
        upper, lower = curve + tall * .30 * (1 - u ** 4), curve - tall * .85 * np.clip(1 - np.abs(u) ** 2.6, 0, 1)
        place = lambda a, b: np.stack([a * half, b], 1) * k
        for a, b in ((0, .34), (.34, .67), (.67, 1)):
            out.append(("mouth", strip(place(u, upper + (lower - upper) * a), place(u, upper + (lower - upper) * b)), 1, "strip"))
        out.append(("tongue", strip(place(u * .72, np.maximum(lower, lower + tall * .32 * (1 - u ** 2))), place(u * .72, lower + tall * .05)), 2, "strip"))
        teeth = np.maximum(upper - .0040 * min(1, max(gap, tall / .023) * 2.2), lower)
        out.append(("white", strip(place(u * .86, upper), place(u * .86, teeth)), 2, "strip"))
        line = .0011
        if self.finish and not self.fit:
            # Break the lip line near the light and taper it to the corners.
            line *= (.82 + .50 * abs(u) - .52 * np.exp(-((u+.24)/.24)**2)) * (1 - u**10)
            lip = at - .011 - .85 * tall
            out.append(("nose", np.array([(-.006, lip), (.006, lip+.001), (-.001, lip-.002)]) * k, 2, "fan"))
            out.append(("shine", np.array([(-.004, lip+.004), (.001, lip+.0045), (-.002, lip+.005)]) * k, 2, "fan"))
        out.append(("line", strip(place(u * 1.03, upper + line), place(u * 1.03, upper - line * .3)), 3, "strip"))
        out.append(("line", strip(place(u, lower + line * .2), place(u, lower - line * (.8 if gap > .05 else .1))), 3, "strip"))
        return out

    def _layered_fringe(self, locks, length):
        """Separate swept locks, fine split ends and loose strands, all in head space."""
        scale = self.shape["skull"]
        t = np.linspace(0, 1, 16)
        u = t[:, None]
        def lock(a, b, c, d, width, flex):
            curve = ((1-u)**3 * a + 3 * (1-u)**2 * u * b + 3 * (1-u) * u**2 * c + u**3 * d)
            taper = (.58 + .58 * np.sin(t * math.pi)) * (1 - t ** 2.4) + .008
            radii = [(scale * width * r, scale * width * r * .33) for r in taper]
            axis = np.array((d[1], -d[0], 0.))
            locks.append((tube(curve * scale, radii, 9, axis=axis), np.repeat(t * flex, 9)))

        # A shallow asymmetric part exposes the brows. Longer outer locks frame the eyes.
        for tip, height, width in ((-.082, -.048, .014), (-.070, -.019, .013),
                (-.051, .025, .019), (-.041, .013, .011), (-.019, .022, .015),
                (-.005, -.006, .011), (.016, .019, .016), (.037, .033, .013),
                (.060, .014, .016), (.071, -.013, .010), (.076, -.041, .012)):
            bend = .021 if tip > .01 else -.020
            depth = -.106 + 5.6 * tip ** 2
            start = -.012 + tip * .33
            a = (start, -.006, .117 - abs(start)*.20)
            b = (tip * .64, -.070, .125)
            c = (tip + bend, depth - .020, .058)
            d = (tip, depth - .005, height)
            lock(a, b, c, d, width, .30)
            split = (tip + bend * .42, depth - .006, height - .009)
            lock(a, b, (tip + bend * 1.24, depth - .023, .047), split, width * .23, .34)
        for side in (-1, 1):
            for i in range(10):
                f = i / 9
                loose = i in (1, 3, 8)
                z = (.132 + .042 * math.sin(i * 8.3) + .043 * f) * length
                lock((.052 * side, -.022 + .054 * f, .082),
                     ((.112 + .012 * f) * side, -.085 + f * .11, .066),
                     ((.067 + .064 * f) * side, -.058 + .085 * f, -.084),
                     ((.102 + .053 * f - .030 * math.cos(7 * f)) * side, -.063 + f * .125, -z),
                     .00125 if loose else .009 + .014 * f, .82 + .12 * f)
            for i in range(2):
                lock((-.014, -.017, .105), (.048 * side, -.031, .148 - .015 * i),
                     ((.116 + .015 * i) * side, -.054, .087),
                     ((.093 + i * .012) * side, -.054, .017 + .028 * i), .00045, .38)

        # A continuous inner sheet keeps the background from showing through the hair.
        # Sweep the outer locks across the sheet and stagger their tips in profile.
        angles = np.linspace(-1.82, 1.82, 49)
        rings = []
        for v in t:
            a = angles + .13 * np.sin(v * 5 + angles * 2)
            radius = .093 + .021 * v + .006 * np.sin(6 * v + a)
            z = .045 - (.045 + (.123 + .016 * np.sin(a * 6)) * length) * v
            rings.append(np.stack([radius * np.sin(a), radius * np.cos(a) * 1.08 + .023 * v, z], 1))
        n = len(angles)
        faces = [(i, i+1, i+1+n, i+n) for i in range(n*(len(t)-1)) if i % n != n-1]
        locks.append(((np.concatenate(rings) * scale, faces), np.repeat(t * .78, n)))
        for i, a in enumerate(np.linspace(-1.8, 1.8, 25)):
            def polar(radius, offset, z):
                return (math.sin(a + offset) * radius, math.cos(a + offset) * radius * 1.09, z)
            reach = (.146 + .034 * math.sin(7.1 * i) + .014 * math.cos(i * 2.6)) * length
            curl = .16 * math.sin(i * 1.8)
            lock(polar(.012, 0, .113), polar(.129, .32, .108),
                 polar(.099, -.22, -.056), polar(.138 + .013 * math.cos(i), curl, -reach),
                 .019 + .005 * math.cos(i * 2), .86)

    def _hair(self):
        k, long, rnd = self.shape["skull"], self.parts.get("hair_length", 1.0), self.random
        cap = self.skull * (1.10, 1.10, 1.09)
        n, rings = 40, 34
        cap[:, 1] += .002
        hairline = np.where(cap[:, 1] < 0, .052 * k - .020 * k * np.clip(abs(cap[:, 0]) / (.07 * k), 0, 1) ** 2, -.055 * k)
        side = np.clip((cap[:, 1] + .03 * k) / (.07 * k), 0, 1)
        hairline = np.where(cap[:, 1] < 0, hairline, .032 * k * (1 - side) + -.060 * k * side)
        cap[:, 2] = np.maximum(cap[:, 2], hairline)
        faces = [(r * n + i, r * n + (i + 1) % n, (r + 1) * n + (i + 1) % n, (r + 1) * n + i) for r in range(rings - 1) for i in range(n)]
        faces = [f for f in faces if any(cap[i, 2] > hairline[i] + 1e-6 for i in f)]
        locks = [((cap, faces), np.zeros(len(cap)))]
        jitter = lambda a: rnd.uniform(-a, a)
        cut = self.parts["hair"]
        volume = self.parts.get("volume", 1)
        if self.fit.get("swept"):
            for i in range(13):
                t = i / 12
                a = np.linspace(0, 1, 13)
                # Comb a bank of curved locks from the part towards the opposite temple.
                x = -.070 + .032 * t + (.138 - .014 * t) * a
                z = .048 + .041 * t + (.051 - .017 * t) * np.sin(a * math.pi) - (.014 + .026 * t) * a * a
                y = -.084 + .093 * t ** 2 + .025 * (a - .26) ** 2
                path = np.stack([x, y, z], 1) * k
                sizes = [(.018 * k * (.08 + math.sin(math.pi * u) ** .6), .014 * k * (1 - u * .84)) for u in a]
                locks.append((tube(path, sizes, 9), np.zeros(len(a) * 9)))
            for j in range(9):
                t = j / 8
                root = np.array((-.065 + t * .107, -.073 + .014 * t, .065 + .009 * math.sin(t * math.pi))) * k
                locks.append(hair_strand(root, (.66, -.48, .25 + .4 * t), .19, (.023 + .016 * t) * k, .006 * k))
            for sign in (-1, 1):
                for a in np.linspace(-.62, .85, 12):
                    root = np.array((sign * .070 * math.cos(a), .081 * math.sin(a), .067)) * k
                    locks.append(hair_strand(root, (sign * .22, .12, -.56), .17, (.071 + .010 * math.cos(a * 7)) * k, .013 * k))
        elif cut in ("topknot", "twin_buns", "curls"):
            if cut == "curls":
                for row in range(4):
                    count = 16 - row * 3
                    for i in range(count):
                        a = 2 * math.pi * (i + .5 * row) / count
                        radius = .09 - .018 * row
                        centre = np.array((radius * math.sin(a), -radius * math.cos(a),
                                           .012 + row * .035 + .056 * math.cos(a) + jitter(.01))) * k
                        size = (.032 + jitter(.006)) * k * volume
                        curl = ball(centre, (size, size, size * long), 10, 7)
                        locks.append((curl, np.full(len(curl[0]), .2)))
            else:
                for sign in ((0,) if cut == "topknot" else (-1, 1)):
                    x, y, z = sign * .088, .018 if sign else .044, .092 if sign else .136
                    radius = .055 * volume
                    bun = ball(np.array((x, y, z)) * k, np.array((radius, radius, radius * long)) * k)
                    locks.append((bun, np.zeros(len(bun[0]))))
                    for i in range(11):
                        a = i * 2 * math.pi / 11
                        locks.append(hair_strand(np.array((x, y, z)) * k, (math.cos(a), math.sin(a), .7),
                                                 .45, radius * 1.6 * k, .015 * k, jitter(.8)))
                for sign in (-1, 1):
                    locks.append(hair_strand(np.array((.078 * sign, -.028, .050)) * k, (.12 * sign, -.3, -1),
                                             .3, long * .127 * k, .013 * k, .28 * sign))
        elif cut == "hair_male":
            for ring, count, size in ((.15, 9, .112), (.42, 11, .120), (.72, 10, .110), (.98, 7, .10)):
                for i in range(count):
                    a = math.radians(-168 + 336 * i / (count - 1) + jitter(7)) if ring > .2 else math.radians(-75 + 150 * i / (count - 1) + jitter(4))
                    low = math.cos(ring * math.pi / 2)
                    root = np.array((math.sin(a) * low * .084, -math.cos(a) * low * .090, .036 + ring * .066)) * k
                    way = root / np.linalg.norm(root) * .55 + np.array((0, .75, .42 + .35 * ring))
                    locks.append(hair_strand(root, way, .13, size * (.75 + .35 * long) * k * (1 + jitter(.16)), .024 * k, jitter(1)))
            for sign in (1, -1):
                locks.append(hair_strand(np.array((sign * .082, -.030, .035)) * k, (sign * .25, -.1, -1), .1, .070 * k, .012 * k))
                locks.append(hair_strand(np.array((sign * .040, -.082, .064)) * k, (sign * .7, -.75, .25), .55, .080 * k, .013 * k, sign * .6))
            for i in range(9):
                a = math.radians(100 + 160 * i / 8)
                locks.append(hair_strand(np.array((math.sin(a) * .082, -math.cos(a) * .095, -.015)) * k, (math.sin(a) * .5, -math.cos(a) * .7, -.7), .2, .095 * long * k, .022 * k, jitter(.6)))
        elif self.finish:
            self._layered_fringe(locks, long)
        else:
            for x, w, size in ((-.066, .013, .100), (-.046, .015, .084), (-.026, .016, .078), (-.006, .014, .086), (.014, .015, .072), (.034, .016, .080), (.054, .015, .092), (.070, .012, .102)):
                locks.append(hair_strand(np.array((x * .82, -.060 + abs(x) * .35, .092 - abs(x) * .32)) * k, (x * 5, -1.0, .10), .46, size * 1.22 * k, w * 1.15 * k, x * 9))
            for i in range(14):  # the parting: locks lie over the crown on all sides but the front
                a = math.radians(55 + 250 * i / 13 + jitter(5))
                locks.append(hair_strand(np.array((math.sin(a) * .018, -math.cos(a) * .018 + .012, .1125)) * k, (math.sin(a), -math.cos(a), .12), .235, .150 * k, .024 * k, jitter(.8)))
            for sign in (1, -1):
                for y, size, w in ((-.030, .150, .011), (-.004, .215, .018), (.018, .205, .020)):
                    locks.append(hair_strand(np.array((sign * .083, y, .034)) * k, (sign * .16, -.18, -1), .30, size * long * k, w * k, -sign * .12))
            for level, count, size in ((.052, 11, .225), (.010, 12, .185), (-.030, 11, .145)):
                for i in range(count):
                    a = math.radians(84 + 192 * i / (count - 1) + jitter(4))
                    locks.append(hair_strand(np.array((math.sin(a) * .088, -math.cos(a) * .104, level)) * k, (math.sin(a) * .42, -math.cos(a) * .55, -.60), .34, size * long * k * (1 + jitter(.12)), .025 * k, jitter(1)))
        points, faces = join([shape for shape, _ in locks])
        flex = np.concatenate([f for _, f in locks])
        # Deform the free ends in head space. Roots stay on the skull through every pose.
        phase = 61 * points[:, 2] / k + 18 * points[:, 1] / k
        points[:, 0] += flex * (points[:, 0] * (volume - 1) + k * (.078 * self.parts.get("sweep", 0)
                              + .025 * self.parts.get("wave", 0) * np.sin(phase)))
        points[:, 2] += flex * (volume - 1) * np.maximum(points[:, 2], 0)
        jag = (.002 if self.fit else .006) * k * np.sign(np.sin(np.arctan2(points[:, 0], -points[:, 1]) * 22))
        shine = np.where(points[:, 2] > 0, .0065 * k - abs(points[:, 2] - .070 * k + jag * .8), -1)
        attributes = {"shine": shine}
        if self.finish:
            # Index along each lock rather than screen pixels so highlights move with the rig.
            angle = np.arctan2(points[:, 0], -points[:, 1])
            z = points[:, 2] / k
            strand = np.sin(32 * angle + z * 45) + .43 * np.sin(57 * angle)
            band = z - .064 + .014 * np.cos(angle * 3) + .004 * np.sin(21 * angle)
            attributes["strand"] = strand - .45
            attributes["shine"] = .005 + .0045 * strand - abs(band)
            attributes["glint"] = .0026 * np.cos(angle * 12) - abs(band - .009)
        hair = mesh_object(f"{self.id} hair", points + self.head_centre, faces, self.hair, attributes=attributes, where=self.where)
        hair.visible_shadow = False
        self.dress(hair, {"head": 1.0})
        self.hair_object, self.hair_rest, self.hair_flex = hair, points + self.head_centre, flex[:, None] ** 1.7

    def _portrait_details(self):
        k = self.shape["skull"]
        ink = flat(f"{self.id} frames", linear("#232838"))
        hair = flat(f"{self.id} facial hair", self.colour["hair_colour"])

        def detail(name, shape, material, face=True):
            points, faces = shape
            if face:
                points = points + self.head_centre
            obj = mesh_object(f"{self.id} {name}", points, faces, material, where=self.where)
            obj.visible_shadow = False
            self.dress(obj, {"head": 1.0} if face else self.weights(points), outline=False)

        if self.fit["glasses"]:
            level = self.fit["eyes_y"] * k
            middle = self.parts["spacing"] * .037 * k
            shapes = []
            for sign in (-1, 1):
                rim = []
                for angle in np.linspace(0, 2 * math.pi, 49):
                    x, z = [math.copysign(abs(v) ** .62, v) for v in (math.cos(angle), math.sin(angle))]
                    offset = middle + x * .030 * k
                    rim.append((sign * offset, -.105 * k + offset ** 2 * 3.1, level + (.022 * z + .002 * x) * k))
                shapes.append(tube(rim, [.0025 * k if z > level + .012 else .00155 * k for _, _, z in rim], 8))
                shapes.append(tube([rim[0], (sign * .080 * k, -.065 * k, level + .008),
                                    (sign * .089 * k, .018 * k, level + .009)], [.0028, .0032, .002], 8))
            bridge = middle - .029 * k
            shapes.append(tube([(-bridge, -.105 * k, level + .006), (0, -.108 * k, level + .009),
                                (bridge, -.105 * k, level + .006)], [.0028] * 3, 8))
            detail("spectacles", join(shapes), ink)
        if self.fit["beard"]:
            # Wrap the beard around the actual jaw rings so it stays flush through turns.
            vertices, faces = [], []
            for row in range(12):
                for column in range(25):
                    angle = math.pi * (column / 24 - .5)
                    boundary = -.078 + .020 * math.sin(angle) ** 2 + .053 * abs(math.sin(angle)) ** 7
                    z = -.117 + (boundary + .117) * row / 11
                    section = self.skull.reshape(34, 40, 3)
                    pos = np.interp(z * k, section[:, 0, 2], np.arange(34))
                    lo = min(32, int(pos))
                    ring = section[lo] + (section[lo + 1] - section[lo]) * (pos - lo)
                    index = 20 + column * 20 / 24
                    a = int(index)
                    v = ring[a % 40] * (1 - index + a) + ring[(a + 1) % 40] * (index - a)
                    vertices.append(v * (1.035, 1.035, 1.025))
                    j = len(vertices) - 1
                    if row and column:
                        faces.append((j - 26, j - 25, j, j - 1))
            detail("beard", (np.array(vertices), faces), hair)
            strokes = []
            for p in vertices[-25:]:
                tip = p + (0, .001, self.random.uniform(.0006, .0028))
                strokes.append(tube([p, tip], [.0019, .0002], 5))
            detail("stubble", join(strokes), hair)
        if self.fit["moustache"]:
            curves = []
            for sign in (-1, 1):
                t = np.linspace(0, 1, 16)
                lip = self.fit["level"] + .012 - .010 * t ** 3
                pixels = np.stack([sign * (.001 + t * self.fit["mouth"] * 1.05), lip], 1) * k
                curves.append(tube(self._lay(pixels, 5), (.001 + .003 * np.sin(t * math.pi)).tolist(), 8))
            detail("moustache", join(curves), hair)
        if self.fit["tailored"]:
            rows = np.array(self.shape["torso"])
            white = toon(f"{self.id} shirt", linear(self.fit["shirt"]))
            collar = toon(f"{self.id} collar", tint(linear(self.fit["shirt"]), 1.28))
            lapel = toon(f"{self.id} lapel", tint(self.colour["outfit_colour"], 1.55))

            def panel(name, levels, material, extra):
                vertices, faces = [], []
                for r, (drop, left, right) in enumerate(levels):
                    z = self.shape["neck"] - drop
                    w, d, y = [np.interp(z, rows[:, 0], col) for col in rows.T[1:]]
                    for j, x in enumerate(np.linspace(left, right, 9)):
                        front = y - d * self.build * math.sqrt(max(.05, 1 - (x / (w * self.build)) ** 2))
                        vertices.append((x, front - extra, z))
                        n = len(vertices) - 1
                        if j and r:
                            faces.append((n - 10, n - 1, n, n - 9))
                detail(name, (np.array(vertices), faces), material, False)

            panel("shirt", [(0, -.053, .053), (.05, -.068, .068), (.105, -.063, .063),
                            (.17, -.057, .057), (.25, -.044, .044), (.34, -.025, .025)], white, .009)
            for sign in (-1, 1):
                def side(rows):
                    return [(z, *sorted((sign * a, sign * b))) for z, a, b in rows]
                panel("lapel", side([(0, .053, .069), (.05, .064, .111), (.079, .061, .093),
                                     (.088, .060, .119), (.17, .052, .09), (.25, .039, .063), (.34, .019, .030)]), lapel, .014)
                panel("collar", side([(-.002, .035, .05), (.044, .006, .063), (.082, .048, .059)]), collar, .024)
            panel("knot", [(.042, -.022, .022), (.052, -.019, .019), (.077, -.013, .013)], self.piece, .03)
            panel("tie", [(.074, -.014, .014), (.084, -.012, .012),
                          (.106, -.015, .015), (.17, -.019, .019), (.25, -.025, .025),
                          (.285, -.026, .026), (.31, -.001, .001)], self.piece, .019)

    def expression_keys(self):
        """Bake editable facial targets for use outside the AniForge player."""
        neutral = dict(face="calm", strength=1, mouth={}, blink=0, look=0)
        self.express(neutral)
        self.face.shape_key_add(name="Basis")
        poses = {"Smile": dict(face="smile_soft_eyes"), "Blink": dict(blink=1),
                 "Look left": dict(look=-1), "Look right": dict(look=1),
                 **{sound: dict(mouth={sound: 1}) for sound in MOUTHS}}
        for name, change in poses.items():
            target = self.face.shape_key_add(name=name, from_mix=False)
            drawing = [self._lay(points, layer) for _, points, layer, _ in self._draw({**neutral, **change})]
            target.data.foreach_set("co", (np.concatenate(drawing) + self.head_centre).astype("f").ravel())

    def _folded_scarf(self, neck):
        # Crossed bias folds dip in front and bunch up behind the jaw.
        n = 80
        angle = np.linspace(0, math.tau, n, endpoint=False)
        rings = []
        for i in range(17):
            v = i / 16
            ridge = .006 * np.sin(15 * v + 2 * np.sin(angle * 2 + 1.4 * v)) + .0025 * np.cos(31 * v - 3 * angle)
            sag = (1 - np.sin(angle)) ** 2 * .015
            x = (.085 + ridge + .056 * (1 - v)) * np.cos(angle) * self.build
            y = (.082 + ridge + .076 * (1 - v)) * np.sin(angle) * self.build - .001
            z = neck - .025 + .086 * v - sag * (1.05 - .71 * v) + .014 * np.cos(angle + v * 2.9)
            rings.append(np.stack([x, y, z], 1))
        faces = [(r+i, r+(i+1)%n, r+(i+1)%n+n, r+i+n) for r in range(0, n*16, n) for i in range(n)]
        vertices = np.concatenate(rings)
        weights = {"chest": .6, "neck": .4}
        seams = np.concatenate([np.sin(16 * i/16 + 2 * np.sin(angle * 2 + 1.4 * i/16)) + .81 for i in range(17)])
        cloth = self.colour["piece_colour"]
        folded = toon(f"{self.id} dyed fabric", tint(cloth, .55), zones=[("drape", cloth, CLOTH_SHADE, None)])
        wrap = mesh_object(f"{self.id} wrapped scarf", vertices, faces, folded, attributes={"drape": seams}, where=self.where)
        self.dress(wrap, weights, open_edge=True)
        trim = toon(f"{self.id} scarf seam", tint(self.colour["piece_colour"], .42))
        hems = [tube(np.vstack([ring, ring[0]]), [width] * (n+1), 6, False)
                for ring, width in ((rings[0], .002), (rings[-1], .004))]
        self.dress(mesh_object(f"{self.id} scarf seam", *join(hems), trim, where=self.where), weights, outline=False)

    def _pieces(self):
        pieces, s, b = self.parts["pieces"], self.shape, self.build
        self.tails, self.cape = [], None
        neck, chest = s["neck"], s["chest"]
        if "belt" in pieces:
            waist = [t for t in s["torso"] if t[0] >= s["spine"] - .01][0]
            angle = np.linspace(0, 2 * np.pi, 33)
            ring = [(math.cos(a) * (waist[1] * b + .016), math.sin(a) * (waist[2] * b + .018) + .004, s["spine"] + .012) for a in angle]
            self.dress(mesh_object(f"{self.id} belt", *tube(ring, [(.011, .024)] * 33, 8, False), self.piece, where=self.where), {"hips": .5, "spine": .5})
        if "shoulder_armour" in pieces:
            x, y, z = s["shoulder"]
            plates = []
            for layer in range(3):
                centre, size = np.array((x + .012 + layer * .020, y, z + .022 - layer * .036)), np.array((.072, .084, .058)) * b * (1.05 - layer * .03)
                p, f = ball(centre, size, 18, 12)
                p[:, 2] = np.maximum(p[:, 2], centre[2] - .006)
                plates.append((p, f))
            for side, shape in (("left", join(plates)), ("right", mirrored(join(plates)))):
                self.dress(mesh_object(f"{self.id} {side} armour", *shape, self.piece, where=self.where), {"chest": .45, f"{side}UpperArm": .55})
        if "scarf" in pieces:
            if self.finish:
                self._folded_scarf(neck)
            else:
                angle = np.linspace(0, 2 * np.pi, 41)
                rings = []
                for lift, wide, thick in ((-.006, .080, .027), (.030, .070, .025)):
                    path = [(math.cos(a) * wide * 1.02, math.sin(a) * wide * .92 + .004 - .006 * math.sin(-a), neck + lift + .010 * math.sin(a) + .004 * math.sin(3 * a)) for a in angle]
                    rings.append(tube(path, [(thick * .75, thick)] * 41, 12, False))
                self.dress(mesh_object(f"{self.id} scarf", *join(rings), self.piece, where=self.where), {"chest": .6, "neck": .4})
            for offset, length, width in ((.030, .62, .052), (-.012, .50, .045)):
                self.tails.append(self._cloth(f"{self.id} tail", (offset, .085, neck + .004), length, width, 12, 3))
        if "cape" in pieces:
            self.cape = self._cloth(f"{self.id} cape", (0, .085, neck - .035), .98, .40, 12, 13)
            angle = np.linspace(0, 2 * np.pi, 41)
            path = [(math.cos(a) * .105 * b, math.sin(a) * .088 * b + .006, neck - .018 + .016 * math.sin(a)) for a in angle]
            self.dress(mesh_object(f"{self.id} collar", *tube(path, [(.020, .030)] * 41, 10, False), self.piece, where=self.where), {"chest": 1.0})

    def _cloth(self, name, anchor, length, width, rows, columns):
        faces = [(r * columns + i, (r + 1) * columns + i, (r + 1) * columns + i + 1, r * columns + i + 1) for r in range(rows - 1) for i in range(columns - 1)]
        thing = mesh_object(name, np.zeros((rows * columns, 3)), faces, self.piece, outline=True, open_edge=True, where=self.where)
        self.outlined.append(thing)
        return {"thing": thing, "anchor": Vector(anchor), "length": length, "width": width, "rows": rows, "columns": columns, "phase": self.random.uniform(0, 6)}

    # --- every new pose ---

    def express(self, face):
        if self.joints:
            for side, digits in self.joints.items():
                curls = face.get(side + "_curl", [[1-face.get("open_hand", 0)]*3]*5)
                for keys, values in zip(digits, curls):
                    for key, value in zip(keys, values):
                        key.value = value
        else:
            for key in self.fingers:
                key.value = face.get("open_hand", 0)
        drawing = [self._lay(points, layer) for _, points, layer, _ in self._draw(face)]
        move_points(self.face, np.concatenate(drawing) + self.head_centre)

    def spring(self, obj, target, t, frequency):
        strength = self.fitting.get("spring", 0)
        if not strength:
            return target
        previous, pos, speed = self.springs.get(obj, (t, target.copy(), np.zeros_like(target)))
        dt = t - previous
        if dt < 0 or dt > .25:
            pos, speed = target.copy(), np.zeros_like(target)
        elif dt > 0:
            steps = math.ceil(dt * 120)
            for _ in range(steps):
                speed += ((target-pos)*frequency**2 - speed*1.45*frequency) * (dt/steps)
                pos += speed * (dt/steps)
        self.springs[obj] = (t, pos, speed)
        return target + strength*(pos-target)

    def flow(self, t, facing, wind):
        """Hair, scarf and cape hang down, trail behind the movement and wave in the wind."""
        back = self.turns["head"].inverted() @ (turned(UP, -facing) @ (-self.speed)) * .030
        back = back * min(1, .10 / max(.10, back.length))
        drop = self.turns["head"].inverted() @ Vector((0, 0, -1)) - Vector((0, 0, -1))
        wave = np.array((math.sin(t * 3.1) * .008, math.sin(t * 2.3 + 1) * .010 + .006, 0)) * (wind / .35)
        if self.finish:
            # Tips lag the roots. Adjacent clumps respond at different phases.
            phase = self.hair_rest[:, 0] * 29 - self.hair_flex[:, 0] * 2.5
            breeze = np.stack([np.sin(4.2 * t + phase), np.cos(3.7 * t + phase), np.sin(5 * t + phase) * .3], 1)
            wave = wave + breeze * (.024 * wind)
        displacement = np.array(back) + np.array(drop) * .05 + wave
        move_points(self.hair_object, self.hair_rest + self.hair_flex * self.spring(self.hair_object, displacement, t, 24))
        for cloth in [*self.tails, *([self.cape] if self.cape else [])]:
            self._hang(cloth, t, wind)

    def _hang(self, cloth, t, wind):
        rows, columns, scale = cloth["rows"], cloth["columns"], self.scale
        turn = self.world.to_quaternion() @ self.turns["chest"]
        across, behind = turn @ LEFT, turn @ Vector((0, 1, 0))
        rest = self.rest["chest"]
        at = self.world @ (self.places["chest"] + self.turns["chest"] @ (cloth["anchor"] - rest))
        broad = cloth is self.cape
        step, points = cloth["length"] * scale / (rows - 1), []
        for r in range(rows):
            f = r / (rows - 1)
            half = cloth["width"] * scale * ((.36 + .30 * f ** .7) if broad else .5 * (1 - .25 * f))
            for i in range(columns):
                q = i / (columns - 1) * 2 - 1
                fold = .030 * f * math.sin(q * 7 + t * 2.2 + cloth["phase"]) if broad else 0
                wrap = -.075 * (abs(q) ** 2) * (1 - .5 * f) if broad else 0
                points.append(at + across * (q * half) + behind * ((fold + wrap) * scale))
            swing = math.sin(t * 4.2 - r * .62 + cloth["phase"])
            way = Vector((0, 0, -1)) + behind * ((.10 if broad else .42) + wind * (.30 + .35 * swing) * (.5 + f)) + across * (.10 * math.sin(t * 2.7 - r * .5)) - self.speed * (.13 if broad else .30)
            at = at + way.normalized() * step
            at.z = max(at.z, .02)
        if self.fitting:
            points = np.asarray(points).reshape(rows, columns, 3)
            points = (points[0] + self.spring(cloth["thing"], points-points[0], t, 18)).reshape(-1, 3)
        move_points(cloth["thing"], points)
