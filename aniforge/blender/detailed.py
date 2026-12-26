"""Detailed people: every part is worked out from tables of measurements, on a skeleton with fingers and helper bones.

A design (see aniforge/shared/design.py) chooses body, face, hair, outfit, colours and temperament. They stand next to the maker's
characters in people.py and move with the same poses. Lengths are metres, in the resting pose of a woman 1.64 m tall.
X is the character's left, -Y is forwards, Z is up.
"""

import math
import random

import bpy
import numpy as np
from mathutils import Quaternion, Vector
from mathutils.bvhtree import BVHTree
from types import SimpleNamespace

import look
from features import Features
from look import STYLE, flat, linear, mesh_object, move_points, tint
from paint import DARK_SHADE, HAIR_SHADE, SKIN_SHADE, WHITE_SHADE, line, paint, warm
from people import FACES, MOUTHS, Body
from sculpt import Strands, Table, ball, bend, between, column, cut, facing, lock, lock_faces, melt, rod, skin, slope, split, step, thicken, unit

# --- measurements ---

TALL, CHIN = .232, 1.385  # the head without hair, and how high the chin is
JOINTS = {"hips": (0, .004, .930), "spine": (0, .004, 1.025), "chest": (0, .006, 1.140), "neck": (0, .018, 1.330), "head": (0, .012, 1.400)}
# Fingers, in millimetres from the wrist: (along the hand, towards the thumb, towards the palm), and the half thickness there.
FINGERS = {"Thumb": ((16, 20, 7), (44, 41, 13), (69, 53, 15), (92, 60, 15), (12, 10, 8.6, 6.6)), "Index": ((82, 24, 0), (118, 28, 0), (139, 30, 0), (157, 31, 0), (8.6, 7.6, 6.9, 5.6)),
           "Middle": ((86, 7, -1), (126, 8, -1), (151, 8.5, -1), (170, 9, -1), (8.8, 7.8, 7.0, 5.7)), "Ring": ((82, -10, -1), (119, -13, -1), (142, -14.5, -1), (160, -15.5, -1), (8.4, 7.4, 6.7, 5.5)),
           "Little": ((74, -25, 0), (102, -31, 0), (119, -34, 0), (134, -36.5, 0), (7.6, 6.6, 6.0, 4.9))}
LINKS, HAND = ("Proximal", "Intermediate", "Distal"), .00094
# How far each finger joint bends, in degrees: at ease, and as a fist.
EASE = {"Thumb": (8, 12, 14), "Index": (14, 22, 12), "Middle": (20, 27, 15), "Ring": (25, 31, 17), "Little": (28, 34, 19)}
FIST = {"Thumb": (30, 38, 48), "Index": (80, 98, 58), "Middle": (84, 100, 60), "Ring": (86, 100, 60), "Little": (86, 98, 58)}
# Bones that turn half as far: between which two, and how much of the skin at the joint they carry.
HALVES = {"Shoulder": ("chest", "UpperArm", .75), "Elbow": ("UpperArm", "LowerArm", .8), "Hip": ("hips", "UpperLeg", .8), "Knee": ("UpperLeg", "LowerLeg", .8)}
SIDE_JOINTS = {"UpperArm": (.135, .012, 1.280), "UpperLeg": (.080, .004, .895), "LowerLeg": (.083, -.004, .492), "Foot": (.086, .020, .092), "Toes": (.092, -.078, .030)}
ARM_WAY, UPPER, LOWER = np.array((.50, .02, -.866)), .245, .225

# Share of the head's height: half width, where it is widest, front, back, and how flat the front is.
HEAD = Table((0, .0040, -.074, -.0785, -.069, 2), (.012, .0100, -.071, -.0825, -.056, 2), (.030, .0170, -.066, -.0862, -.042, 2),
             (.060, .0272, -.056, -.0890, -.026, 2.05), (.096, .0385, -.046, -.0925, .004, 2.15), (.135, .0480, -.040, -.0950, .040, 2.3),
             (.184, .0560, -.036, -.0965, .053, 2.5), (.254, .0624, -.034, -.0965, .061, 2.8), (.325, .0662, -.033, -.0955, .069, 3.1),
             (.386, .0688, -.031, -.0945, .077, 3.2), (.50, .0722, -.022, -.0955, .087, 2.8), (.62, .0745, -.010, -.0950, .092, 2.4),
             (.75, .0720, -.002, -.0880, .089, 2.2), (.86, .0615, .002, -.0700, .073, 2.1), (.94, .0440, .002, -.0470, .049, 2),
             (.985, .0225, 0, -.0230, .025, 2), (1, .0020, 0, -.0020, .002, 2))
# How far nose and lips stand out, and their half width.
PROFILE = Table((.070, 0, .010), (.095, -.0006, .011), (.108, .0014, .012), (.124, .0024, .013), (.137, .0002, .013), (.150, .0024, .013),
                (.165, .0034, .011), (.180, .0012, .009), (.205, .0008, .009), (.225, .0040, .0090), (.238, .0098, .0088), (.250, .0142, .0082),
                (.262, .0148, .0076), (.285, .0116, .0070), (.320, .0072, .0062), (.360, .0036, .0056), (.400, .0012, .0056), (.44, 0, .006))
# Height: middle, half width, front, back.
TORSO_ROWS = ((.790, 0, .006, .060, .055, .062), (.840, 0, .006, .128, .078, .092), (.885, 0, .006, .146, .082, .104), (.930, 0, .006, .138, .080, .092),
              (.980, 0, .006, .117, .075, .075), (1.035, 0, .004, .103, .070, .066), (1.090, 0, .002, .110, .076, .070), (1.140, 0, .004, .121, .082, .078),
              (1.190, 0, .006, .128, .084, .084), (1.240, 0, .010, .128, .074, .080), (1.285, 0, .014, .108, .058, .068), (1.312, 0, .018, .070, .046, .054),
              (1.335, 0, .019, .040, .037, .040), (1.360, 0, .017, .0335, .034, .035), (1.420, 0, .013, .0325, .034, .035), (1.465, 0, .006, .0300, .030, .036))
# Where the hair begins: angle from the front, share of the head's height.
HAIRLINE = ((0, 30, 50, 63, 72, 82, 95, 108, 125, 150, 180), (.80, .77, .68, .54, .43, .42, .44, .32, .23, .18, .16))
TIE = (180, 30)  # where the ponytail starts, as angles seen from the middle of the skull
LEG_ROWS = ((.030, .086, .020, .028, .032, .034), (.090, .086, .020, .028, .032, .034), (.140, .086, .018, .028, .030, .032), (.220, .085, .014, .034, .034, .040), (.320, .084, .010, .044, .042, .056),
            (.380, .084, .006, .047, .044, .060), (.450, .083, .002, .044, .046, .050), (.492, .083, -.004, .047, .052, .045), (.530, .083, -.003, .051, .055, .049),
            (.600, .083, 0, .059, .061, .058), (.700, .082, .002, .069, .069, .069), (.800, .081, .004, .078, .075, .080), (.860, .080, .004, .080, .077, .088), (.920, .072, .004, .064, .066, .080), (.960, .060, .004, .040, .050, .060))
LEG = Table(*LEG_ROWS)  # boots are the same for everybody

# The eye in millimetres from the middle of the iris: x towards the outer corner.
LID = (-16.5, -13.8, -8, -1, 6, 12.5, 17.5, 21)
UPPER_LID, LOWER_LID = (-4.2, 3.4, 9.6, 12.4, 11.9, 8.6, 3.4, -.6), (-4.2, -8.4, -11.2, -12.0, -11.4, -8.9, -5.2, -.6)
EYE_X, EYE_Z, IRIS, EYE_SIZE = .0378, .380 * TALL, (10.9, 13.6), 1.09


# --- who and what ---

BASE = 1.64  # how tall the tables are, with hair
# Width of shoulders, waist and hips, depth in front, neck, how large the head is, jaw, eyes, brows, lashes, bust.
BODIES = {"woman": dict(shoulders=1, waist=1, hips=1, front=1, neck=1, head=1, jaw=1, eyes=1, brow=1, lashes=1, bust=1),
          "man": dict(shoulders=1.17, waist=1.16, hips=.98, front=1.0, neck=1.24, head=.97, jaw=1.22, eyes=.82, brow=1.8, lashes=0, bust=0),
          "girl": dict(shoulders=.90, waist=1.02, hips=.88, front=.90, neck=.92, head=1.24, jaw=1.02, eyes=1.10, brow=.85, lashes=.8, bust=0),
          "boy": dict(shoulders=.94, waist=1.06, hips=.88, front=.92, neck=.94, head=1.24, jaw=1.05, eyes=1.02, brow=1.15, lashes=0, bust=0)}
# opens in front, length of the skirt, its width, collar, cuffs, how far the sleeve goes (1 elbow, 2 wrist) and how wide it is, what holds it, gloves, shoes
OUTFITS = {"long_coat": dict(opens=True, skirt=.56, flare=1, collar="lapel", cuffs="turned", sleeve=1.86, wide=0, belt="coat", gloves=True, shoes="high"),
           "jacket": dict(opens=True, skirt=0, flare=1, collar="lapel", cuffs="band", sleeve=1.93, wide=0, belt=None, gloves=False, shoes="low"),
           "kurta": dict(opens=False, skirt=.44, flare=.55, collar="stand", cuffs="band", sleeve=1.90, wide=.004, belt=None, gloves=False, shoes="low"),
           "robe": dict(opens=False, skirt=.70, flare=.70, collar="cross", cuffs=None, sleeve=1.74, wide=.048, belt="sash", gloves=False, shoes="low"),
           "armour": dict(opens=False, skirt=.26, flare=1.3, collar="stand", cuffs="turned", sleeve=1.84, wide=0, belt="leather", gloves=True, shoes="high"),
           "dress": dict(opens=False, skirt=.46, flare=2.5, collar="none", cuffs="band", sleeve=.62, wide=.012, belt="sash", gloves=False, shoes="low")}
FRINGES = ("full", "swept", "parted")


def figure(kind, bulk):
    """The tables of the trunk and the legs for another body."""
    b, thick = BODIES[kind], .40 + .60 * bulk
    rows = []
    for z, x, y, wide, front, back in TORSO_ROWS:
        across = np.interp(z, (.88, .98, 1.035, 1.14, 1.24, 1.285, 1.315, 1.335), (b["hips"], b["waist"], b["waist"], (b["waist"] + b["shoulders"]) / 2, b["shoulders"], b["shoulders"], (b["shoulders"] + b["neck"]) / 2, b["neck"]))
        fat = thick if z < 1.30 else .7 + .3 * thick
        rows.append((z, x, y, wide * across * fat, front * (b["front"] if z < 1.3 else b["neck"]) * fat, back * (b["neck"] if z > 1.32 else 1) * fat))
    legs = [(z, x, y, w * thick * (.5 + .5 * b["hips"]), f * thick, k * thick) for z, x, y, w, f, k in LEG_ROWS]
    return Table(*rows), Table(*legs)


# --- the character ---

class Detailed(Features, Body):
    upright, stance = True, "person"

    def __init__(self, character, collection):
        self.design = d = character["source"]["design"]
        self.id, self.where, self.manner = character["id"], collection, d["manner"]
        self.random = random.Random(repr(sorted((k, str(v)) for k, v in d.items())))
        self.build, self.wears, self.cover = BODIES[d["body"]], OUTFITS[d["outfit"]], "fur"
        narrow = {"narrow": .80, "slit": .86}.get(d["eyes"], 1)
        # What the drawing of the face and the hair read.
        self.parts = {"jaw": self.build["jaw"], "eyes": self.build["eyes"] * (d["eye_size"] if d["eye_size"] > 1 else .6 + .4 * d["eye_size"]), "opening": narrow * (.86 if d["body"] == "man" else 1), "tilt": .5 if narrow < 1 else 0, "brow": self.build["brow"], "lashes": self.build["lashes"], "hair_length": .8 + .2 * d["length"]}
        self.torso, self.legs = figure(d["body"], d["bulk"])
        self.swings, self.swinging, self.loose, self.skirt, self.pose = [], [], None, None, None
        colours = {name: linear(value) for name, value in d["colours"].items()}
        # A strong style makes all colours louder. Skin has to stay skin, so it starts paler there.
        grey, keep = sum(c * w for c, w in zip(colours["main"], (.21, .72, .07))), max(1, STYLE["colour"]) ** -.8
        colours["main"] = (*(grey + (c - grey) * keep for c in colours["main"][:3]), 1)
        self.colour = {"hair_colour": colours["hair"], "eye_colour": colours["eyes"], "skin_colour": colours["main"], "outfit_colour": colours["outfit"], "piece_colour": colours["accent"], "trouser_colour": colours["trousers"]}
        self.tones = {**colours, "main": colours["hair"], "second": warm(colours["main"], 1, .8, .76), "mark": colours["hair"]}  # ears and tails go with the hair
        rest, parents = self._joints()
        self.head_centre = np.array((0, -.006, CHIN + .5 * TALL))
        self._measures(rest, parents)
        self.frames = {side: self.hand_frame(rest, side) for side in ("left", "right")}
        self.curls = {side: dict(EASE) for side in ("left", "right")}
        armature = self.armature_for({name: rest[name] for name in ("hips", *parents)}, parents)
        super().__init__(armature, {name: name for name in ("hips", *parents)}, rest)
        self.big = self.build["head"] * d["head"]
        self.scale = d["size"] / (BASE + TALL * (self.big - 1))
        armature.scale = (self.scale,) * 3
        self._head()
        self._face()
        self._hair()
        self._body()
        self._hands()
        self._coat()
        self._belt()
        self._boots()
        self._extras()

    def _measures(self, rest, parents):
        """The same words about the head that creatures use, so horns, ears and wings fit."""
        def both(name, parent, at):
            for side, sign in (("left", 1), ("right", -1)):
                rest[side + name], parents[side + name] = tuple(np.multiply(at, (sign, 1, 1))), parent
        centre = self.head_centre
        self.frame = SimpleNamespace(face=dict(w=.082, d=.104, h=.122, long=.02, start=.06, like="human", nose=("none", 0)), skull=centre, look=np.eye(3), joints=rest, both=both, tail=[], span=.92 * self.design["wing_span"],
                                     shoulder=(.050 * self.build["shoulders"], .092 * self.build["front"], 1.235), barrel=None, long=.5, out=lambda q: centre + np.asarray(q, float), into=lambda p: np.asarray(p, float) - centre)
        kind = self.design["ears"]
        if kind != "none":
            at = {"elf": (.88, .16, -.14), "pointed": (.60, .04, .84), "round": (.74, .06, .74), "long": (.40, .06, .92), "floppy": (.88, .02, .52), "horse": (.52, .10, .88), "fin": (.92, .16, -.10), "elephant": (.92, .16, .0)}[kind]
            both("Ear", "head", centre + np.multiply(at, (.082, .104, .122)))

    def _joints(self):
        rest, parents = dict(JOINTS), {"spine": "hips", "chest": "spine", "neck": "chest", "head": "neck"}
        way = ARM_WAY / np.linalg.norm(ARM_WAY)
        for side, sign in (("left", 1), ("right", -1)):
            flip = np.array((sign, 1, 1))
            here = {name: np.array(at) for name, at in SIDE_JOINTS.items()}
            here["UpperArm"][0] *= .35 * self.build["shoulders"] * (.4 + .6 * self.design["bulk"]) + .65 * self.build["shoulders"]
            here["LowerArm"] = here["UpperArm"] + way * UPPER
            here["Hand"] = here["LowerArm"] + way * LOWER + (0, -.010, 0)
            for name, at in here.items():
                rest[side + name] = tuple(at * flip)
            for name, (_, joint, _) in HALVES.items():
                rest[side + name] = rest[side + joint]
                parents[side + name] = HALVES[name][0] if name in ("Shoulder", "Hip") else side + HALVES[name][0]
            wrist, along_hand, thumb_side, palm = self.hand_frame(rest, side)
            for finger, (*spots, _) in FINGERS.items():
                before = f"{side}Hand"
                for link, spot in zip(LINKS, spots):
                    name = side + finger + link
                    rest[name] = tuple(wrist + (along_hand * spot[0] + thumb_side * spot[1] + palm * spot[2]) * HAND)
                    parents[name], before = before, name
            parents |= {f"{side}UpperArm": "chest", f"{side}LowerArm": f"{side}UpperArm", f"{side}Hand": f"{side}LowerArm", f"{side}UpperLeg": "hips",
                        f"{side}LowerLeg": f"{side}UpperLeg", f"{side}Foot": f"{side}LowerLeg", f"{side}Toes": f"{side}Foot"}

        def depth(name):
            return 1 + depth(parents[name]) if name in parents else 0
        return rest, dict(sorted(parents.items(), key=lambda one: depth(one[0])))  # a parent has to be made before its children

    @staticmethod
    def hand_frame(rest, side):
        """The wrist and three directions: along the hand, towards the thumb, and out of the palm."""
        wrist, elbow = np.array(rest[f"{side}Hand"]), np.array(rest[f"{side}LowerArm"])
        ahead = unit(wrist - elbow)
        thumb = np.array((0, -1.0, 0))
        thumb = unit(thumb - ahead * (thumb @ ahead))
        palm = np.cross(ahead, thumb)
        return wrist, ahead, thumb, palm if side == "left" else -palm

    def solve(self, pose, aim=None):
        """A tilted boot stands on its ball or on its heel, so the ankle has to be higher than for a flat one."""
        self.pose = pose
        pose = dict(pose)
        if abs(pose["pitch"]) < 20:
            for foot, toes in (("lf", "lt"), ("rf", "rt")):
                x, y, z = pose[foot]
                pose[foot] = (x, y, max(z, self.tiptoe(pose[toes]) / self.leg))
        return super().solve(pose, aim)

    def tiptoe(self, down):
        """How much higher the ankle is when the foot points down (or up, below 0) by this many degrees."""
        a = math.radians(abs(down))
        _, ankle_y, ankle = self.rest["leftFoot"]
        _, ball_y, ball = self.rest["leftToes"]
        if down < 0:
            return ankle * (math.cos(a) - 1) + .054 * math.sin(a)
        stiff = max(0.0, down - self.TOES)  # the toes bend only so far, then their tips carry the weight
        return (ankle - ball) * math.cos(a) + (ankle_y - ball_y) * math.sin(a) + ball + .085 * math.sin(math.radians(stiff)) - ankle

    TOES, clock = 55, 0.0

    def apply(self):
        """The joints that a pose does not mention: toes, fingers, and helpers that turn half as far and keep the limb full."""
        turns, places, rest = self.turns, self.places, self.rest

        def follow(name, parent, turn, shift=None):
            places[name] = places[parent] + turns[parent] @ (rest[name] - rest[parent])
            turns[name] = turn
            if shift is not None:
                places[name] = places[name] + shift
        for side in ("left", "right"):
            for name, (upper, joint, _) in HALVES.items():
                upper = upper if name in ("Shoulder", "Hip") else side + upper
                a, b = turns[upper], turns[side + joint]
                angle = a.rotation_difference(b).angle
                half = a.slerp(b, .5)
                away = (rest[side + joint] - rest[upper]) if name in ("Elbow", "Knee") else Vector((0, 0, 0))
                push = Vector((0, 0, 0))
                if name == "Knee":
                    push = half @ Vector((0, -1, 0)) * (.020 * math.sin(min(angle, math.pi) / 2) ** 2)
                elif name == "Elbow":
                    push = -((a @ away.normalized() * -1) + (b @ (rest[f"{side}Hand"] - rest[f"{side}LowerArm"]).normalized())) * (.010 * math.sin(min(angle, math.pi) / 2))
                places[side + name] = places[side + joint] + push
                turns[side + name] = half
            toes, foot = f"{side}Toes", f"{side}Foot"
            down = math.degrees(math.asin(max(-1, min(1, -(turns[foot] @ Vector((0, -1, 0))).z))))
            high = places[foot].z - self.rest[foot].z - self.tiptoe(max(0, down))  # above the floor the toes straighten
            follow(toes, foot, turns[foot] @ Quaternion((1, 0, 0), -math.radians(max(0, min(self.TOES, down)) * (1 - .85 * float(step(np.array(high), 0, .16))))))
            _, ahead, thumb, palm = self.frames[side]
            if f"{side}Ear" in rest:
                sway = (1 if side == "left" else -1) * (4 * math.sin(self.clock * 1.7) + 12 * max(0, math.sin(self.clock * 2.3 + len(side)) - .9))
                follow(f"{side}Ear", "head", turns["head"] @ Quaternion((0, 1, 0), math.radians(sway)))
                places[f"{side}Ear"] = places["head"] + turns["head"] @ ((rest[f"{side}Ear"] - rest["head"]) * self.big)
            for finger, bends in self.curls[side].items():
                before = f"{side}Hand"
                for number, (link, bend_now) in enumerate(zip(LINKS, bends)):
                    if finger == "Thumb":
                        spots = FINGERS[finger]
                        way = np.subtract(spots[number + 1], spots[number])
                        way = unit(ahead * way[0] + thumb * way[1] + palm * way[2])
                        axis = np.cross(way, unit(palm * .75 - thumb * .65))
                    else:
                        axis = np.cross(ahead, palm)
                    name = side + finger + link
                    follow(name, before, turns[before] @ Quaternion(Vector(unit(axis)), math.radians(bend_now)))
                    before = name
        super().apply()
        for name in ("head", "leftEar", "rightEar"):
            if name in rest:
                self.armature.pose.bones[name].scale = (self.big,) * 3 if name == "head" else (1, 1, 1)

    def hold(self, face):
        """What the hands do: at ease, a fist in a fight, open, or every finger on its own."""
        fist = 1.0 if face.get("face") in ("fight", "hard_brows_tight_mouth") else 0.0
        fist = max(fist, .85 * face.get("thinking", 0))  # under the chin, not in front of the face
        opened = face.get("open_hand", 0)
        for side in ("left", "right"):
            own = face.get(f"{side}_curl")
            for number, finger in enumerate(FINGERS):
                ease, shut = np.array(EASE[finger], float), np.array(FIST[finger], float)
                if own:  # the director's order is index, middle, ring, little, thumb
                    self.curls[side][finger] = tuple(shut * np.array(own[(number - 1) % 5]))
                else:
                    self.curls[side][finger] = tuple((ease + (shut - ease) * fist) * (1 - opened * .85))

    def show(self, face, t, wind=.35):
        self.hold(face)
        super().show(face, t, wind)
        self._swings_now(t, wind)
        if self.wing_kind != "none":
            self._wings_now(t)

    def head_point(self):
        return self.point("head", (Vector(self.head_centre) - self.rest["head"]) * self.big)

    def dress(self, thing, weights, outline=True, open_edge=False):
        count = len(thing.data.vertices)
        for name, values in weights.items():
            group = thing.vertex_groups.new(name=name)
            steps = np.round(np.broadcast_to(values, count) * 100).astype(int)
            for size in np.unique(steps[steps > 0]):
                group.add(np.flatnonzero(steps == size).tolist(), size / 100, "REPLACE")
        return super().dress(thing, {}, outline, open_edge)

    def restart(self):
        super().restart()
        self.wing_last = None
        for strands in getattr(self, "swings", ()):
            strands.restart()
        for swing in getattr(self, "swinging", ()):
            swing["strands"].restart()

    def put(self, name, points, faces, material, weights, tone, outline=True, open_edge=False, inset=0.0, two_sided=False, **attributes):
        """One part of the character, with an outline in its own dark tone."""
        thing = mesh_object(f"{self.id} {name}", points, faces, material, attributes=attributes, where=self.where)
        if weights is None:
            if outline:
                look.add_outline(thing, open_edge)
                self.outlined.append(thing)
        else:
            self.dress(thing, weights, outline, open_edge)
        if inset:
            # A surface that shades itself gets ragged edges where the light just touches it. A slightly smaller copy, which no camera sees, throws the shadow.
            thing.visible_shadow = False
            caster = bpy.data.objects.new(f"{thing.name} shade", thing.data)
            self.where.objects.link(caster)
            caster.visible_camera = False
            if weights is not None:
                caster.parent = self.armature
                caster.modifiers.new("bones", "ARMATURE").object = self.armature
            smaller = caster.modifiers.new("smaller", "DISPLACE")
            smaller.strength, smaller.mid_level = -inset, 0
            if two_sided:  # only the outer half moves in, or the lining would come out
                thing.vertex_groups.new(name="outside").add(range(len(points) // 2), 1.0, "REPLACE")
                smaller.vertex_group = "outside"
        if outline:
            ink = line(f"{self.id} {name} line", tone)
            for number, one in enumerate(thing.data.materials):
                if one == look.ink():
                    thing.data.materials[number] = ink
        return thing

    # --- head ---

    def _skull(self, rows=84, around=112, grow=0.0):
        """Rings from the chin to the crown, around the middle of each cut. The first point of a ring is straight ahead."""
        t = np.linspace(0, 1, rows)
        z = t * .45 + (.5 - .5 * np.cos(np.pi * t)) * .55
        wide, middle, front, back, flatness = HEAD(z)
        jaw = 1 + (self.parts.get("jaw", 1) - 1) * np.clip(1 - z / .35, 0, 1)
        wide = wide * jaw
        a = np.linspace(0, 2 * np.pi, around, endpoint=False)
        a = a - .22 * np.sin(a)  # more points in front, where the face is
        side, ahead = np.sin(a), -np.cos(a)
        w, m = wide[:, None], middle[:, None]
        depth = np.where(ahead < 0, m - front[:, None], back[:, None] - m)
        power = np.where(ahead < 0, flatness[:, None], 2.0)
        far = ((np.abs(side) / w) ** power + (np.abs(ahead) / depth) ** power) ** (-1 / power)
        x, y = side * far, m + ahead * far
        out, narrow = PROFILE(z)
        ahead_only = np.clip(-ahead, 0, 1) ** .5
        shown = (z >= PROFILE.low) & (z <= PROFILE.high)
        y = y - (out * shown)[:, None] * np.exp(-(x / narrow[:, None]) ** 2) * ahead_only
        points = np.stack([x, y, np.broadcast_to((z * TALL)[:, None], x.shape)], -1).reshape(-1, 3)
        r, i = np.meshgrid(np.arange(rows - 1), np.arange(around), indexing="ij")
        j = (i + 1) % around
        faces = np.stack([r * around + i, r * around + j, (r + 1) * around + j, (r + 1) * around + i], -1).reshape(-1, 4)
        if grow:
            points = points + facing(points, faces) * grow
        return points, faces, (rows, around)

    def _head(self):
        points, faces, (rows, around) = self._skull()
        self.skull = points
        ends = [tuple(reversed(range(around))), tuple(range((rows - 1) * around, rows * around))]
        x, y, z = points.T
        jaw = np.interp(y, (-.080, -.05, -.02, .01, .03), (.006, .014, .024, .040, .070))  # the edge of the jaw, from the side
        # Shade under the jaw, with a clean edge. The rest of the face stays lit.
        under = np.clip(.5 + (z - jaw) * 60, 0, 1)
        blush = np.exp(-((np.abs(x) - .046) / .017) ** 2 - ((z - .272 * TALL) / .0085) ** 2) * (y < -.03) * (.42 if self.design["body"] != "man" else .12)
        tone = self.colour["skin_colour"]
        material = paint(f"{self.id} face", tone, SKIN_SHADE, rim=0, wash=("blush", warm(tone, 1.0, .58, .52)), open_to_light=True)
        place = np.array((0, 0, CHIN))
        head = self.put("head", points + place, [*map(tuple, faces.tolist()), *ends], material, {"head": 1.0}, warm(tone, 1.0, .5, .42), open=under, blush=blush)
        egg = unit((points - (0, 0, .5 * TALL)) * (1, 1, .75))
        head.data.normals_split_custom_set_from_vertices(egg.tolist())
        if self.design["ears"] == "none":
            self._ears(tone)

    def _ears(self, tone):
        centre, h = np.array((.0740, .012, .365 * TALL)), .0240

        def shape(p):
            q = [p[0] - centre[0], p[1] - centre[1], p[2] - centre[2]]
            lean = .30
            y, z = q[1] * math.cos(lean) - q[2] * math.sin(lean), q[1] * math.sin(lean) + q[2] * math.cos(lean)
            x = q[0] - .42 * np.clip(y, -.02, .03)
            wide = .0165 * (1 + .22 * z / h)
            outer = ball((x, y, z), (0, 0, 0), (.0080, .0150, h)) + (np.abs(y) - np.abs(y) * wide / .0165) * .3
            hollow = ball((x, y, z), (.0085, -.0015, .003), (.0048, .0084, .0165))
            return np.maximum(outer, -hollow)

        low, high = centre - (.022, .03, .038), centre + (.024, .034, .038)
        points, faces = skin(shape, low, high, .0022)
        q = points - centre
        hollow = -ball((q[:, 0] - .42 * np.clip(q[:, 1], -.02, .03), q[:, 1] - .3 * q[:, 2], q[:, 2]), (.0085, -.0015, .003), (.0072, .0084, .0166))
        hollow = hollow / .0072
        deep = 1 - np.hypot((q[:, 1] - .3 * q[:, 2] + .0035) / .0042, (q[:, 2] + .0015) / .0095) - (q[:, 0] < 0) * 9
        deep = np.minimum(deep, np.hypot((q[:, 1] - .3 * q[:, 2] + .0065) / .0040, (q[:, 2] - .0005) / .0080) - 1)  # a crescent
        material = paint(f"{self.id} ear", tone, SKIN_SHADE, zones=[("inner", warm(tone, .93, .62, .56), SKIN_SHADE, None), ("inner", warm(tone, .55, .26, .22), SKIN_SHADE, .055), ("deep", warm(tone, .70, .36, .31), SKIN_SHADE, None)], rim=0, open_to_light=True)
        for side, sign in (("left", 1), ("right", -1)):
            flip = faces if sign > 0 else faces[:, ::-1]
            self.put(f"{side} ear", points * (sign, 1, 1) + (0, 0, CHIN), flip, material, {"head": 1.0}, warm(tone, 1, .5, .42), inner=hollow, deep=deep, open=np.full(len(points), .9))

    # --- the drawing on the face ---

    def _face(self):
        faces = self._skull()[1]
        tree = BVHTree.FromPolygons(self.skull.tolist(), faces.tolist())
        self.grid_x, self.grid_z = np.linspace(-.0665, .0665, 71), np.linspace(.004, .80 * TALL, 81)
        hits = np.array([[(tree.ray_cast((x, -1, z), (0, 1, 0))[0] or Vector((0, -.03, 0))).y for z in self.grid_z] for x in self.grid_x])
        self.grid = hits
        eye, tone, hair = self.colour["eye_colour"], self.colour["skin_colour"], self.colour["hair_colour"]
        ink = tuple(h * .10 + i for h, i in zip(hair[:3], (.012, .008, .012))) + (1,)
        soft = warm(tone, *SKIN_SHADE[:3])
        colours = {"shadow": soft, "white": (.93, .95, .98, 1), "white shade": (.52, .50, .64, 1), "rim": tint(eye, .16), "iris": tint(eye, .62), "iris low": eye,
                   "iris pale": tuple(min(1, c * 1.45 + .22) for c in eye[:3]) + (1,), "iris shade": tint(eye, .27), "pupil": tint(eye, .07), "light": (1, 1, 1, 1),
                   "ink": ink, "brow": tuple(h * .55 + .008 for h in hair[:3]) + (1,), "crease": warm(tone, .62, .30, .25), "under": warm(tone, .60, .28, .24),
                   "leaf": warm(tone, 1.0, .62, .54), "mouth": (.27, .030, .036, 1), "tongue": (.72, .20, .19, 1), "lip": warm(tone, .34, .12, .10)}
        self.face_names = list(colours)
        self.shadow_shapes = []
        self.drawing = self.drawn = None
        self.face_materials = [flat(f"{self.id} {name}", colour) for name, colour in colours.items()]

    def _finish_face(self):
        """The hair is known now, so its shadow can be drawn on the forehead too."""
        points, faces, slots, count = [], [], [], 0
        for name, curves, layer in self._draw({"face": "calm", "strength": 1, "mouth": {}, "blink": 0, "look": 0}):
            m = len(curves) // 2
            faces += [(count + i, count + m + i, count + m + i + 1, count + i + 1) for i in range(m - 1)]
            slots += [self.face_names.index(name)] * (m - 1)
            points.append(self._lay(curves, layer))
            count += 2 * m
        self.drawing = mesh_object(f"{self.id} drawing", np.concatenate(points), faces, self.face_materials, smooth=False, where=self.where)
        self.drawing.data.polygons.foreach_set("material_index", slots)
        self.drawing.visible_shadow = False
        self.dress(self.drawing, {"head": 1.0}, outline=False)

    def _lay(self, points, lift):
        x, z = np.clip(points[:, 0], self.grid_x[0], self.grid_x[-1]), np.clip(points[:, 1], self.grid_z[0], self.grid_z[-1])
        fx, fz = (x - self.grid_x[0]) / (self.grid_x[1] - self.grid_x[0]), (z - self.grid_z[0]) / (self.grid_z[1] - self.grid_z[0])
        i, j = np.minimum(fx.astype(int), len(self.grid_x) - 2), np.minimum(fz.astype(int), len(self.grid_z) - 2)
        a, b, g = fx - i, fz - j, self.grid
        y = g[i, j] * (1 - a) * (1 - b) + g[i + 1, j] * a * (1 - b) + g[i, j + 1] * (1 - a) * b + g[i + 1, j + 1] * a * b
        return np.stack([x, y - .0004 - lift * .00022, z + CHIN], 1)

    def _draw(self, want):
        """Every drawn shape as (colour, upper curve then lower curve, layer). The number of points never changes."""
        parts, out = self.parts, []
        calm, goal = np.array(FACES["calm"], float), np.array(FACES[want["face"]], float)
        turn, high, wide, iris_size, corners, size, down, smile = calm + (goal - calm) * (.45 + .55 * want["strength"])
        opened = max(0.0, min(1.12, .25 + .75 * wide) * (1 - want["blink"]))
        scale, middle = EYE_SIZE * parts.get("eyes", 1), EYE_X * parts.get("spacing", 1)
        tall, slant = parts.get("opening", 1), .09 + parts.get("tilt", 0) * .22

        for shape in self.shadow_shapes:
            out.append(("shadow", shape, 0))
        for sign in (1, -1):
            def lids(x):
                top, low = bend(LID, UPPER_LID, x) * tall + slant * x * .5, bend(LID, LOWER_LID, x) * tall + slant * x * .5
                low = low + smile * .55 * (top - low)
                seam = low * .86 + top * .14
                return seam + (top - seam) * opened, seam + (low - seam) * min(1, opened * 1.15)

            def add(name, x, top, low, layer):
                curves = np.concatenate([np.stack([x, top], 1), np.stack([x, low], 1)]) * scale * .001
                out.append((name, np.stack([sign * (middle + curves[:, 0]), EYE_Z + curves[:, 1]], 1), layer))

            def oval(name, cx, cy, a, b, layer, n=23, over=None, below=None, lean=0.0):
                x = cx + a * np.sin(np.linspace(-np.pi / 2, np.pi / 2, n))
                half = b * np.sqrt(np.clip(1 - ((x - cx) / a) ** 2, 0, 1))
                top, low = cy + half + lean * (x - cx), cy - half + lean * (x - cx)
                if below is not None:
                    top = np.minimum(top, below(x))
                if over is not None:
                    low = np.maximum(low, over(x))
                lid, floor = lids(np.clip(x, LID[0], LID[-1]))
                top, low = np.clip(top, floor, lid), np.clip(low, floor, lid)
                add(name, x, np.maximum(top, low), low, layer)

            x = np.concatenate([np.linspace(LID[0], -8, 9)[:-1], np.linspace(-8, 12, 15)[:-1], np.linspace(12, LID[-1], 9)])
            top, low = lids(x)
            add("white", x, top, low, 1)
            shade = 4.4 + .010 * (x - 2) ** 2
            add("white shade", x, top, np.maximum(low, top - np.minimum(shade, 7.5)), 2)
            cx, cy = want["look"] * sign * 4.4, .5 - down * 4
            a, b = IRIS[0] * iris_size, IRIS[1] * iris_size
            oval("rim", cx, cy, a, b, 3, 29)
            oval("iris", cx, cy, a - 1.3, b - 1.4, 4, 29)
            oval("iris low", cx, cy, a - 1.3, b - 1.4, 5, 29, below=lambda q: cy - .8 - .030 * (q - cx) ** 2)
            oval("iris pale", cx, cy, a - 2.2, b - 2.3, 6, 29, below=lambda q: cy - 5.6 - .016 * (q - cx) ** 2)
            oval("pupil", cx, cy + .4, (3.5 if self.design["eyes"] != "slit" else 1.5) * iris_size, (4.9 if self.design["eyes"] != "slit" else 7.4) * iris_size, 7)
            lid = lambda q: lids(np.clip(q, LID[0], LID[-1]))[0]
            oval("iris shade", cx, cy, a - .6, b - .6, 8, 29, over=lambda q: lid(q) - 4.6)
            oval("light", cx - sign * 4.3, cy + 4.6, 2.9, 3.5, 11, 15, lean=.25 * sign)
            oval("light", cx + sign * 4.6, cy - 5.8, 1.5, 1.7, 11, 13)
            oval("light", cx + sign * 1.6, cy - 8.4, .8, .8, 11, 11)
            # Upper lashes: thin at the nose, thick outside, then a point.
            q = np.concatenate([np.linspace(-17.6, 12, 21)[:-1], np.linspace(12, 26, 13)])
            edge = lids(np.clip(q, LID[0], LID[-1]))[0] + np.where(q > 18, (q - 18) * .12, 0) + np.where(q < LID[0], (q - LID[0]) * .8, 0)
            thick = bend((-17.6, -13, -5, 4, 12, 18, 22, 26), (0, 1.5, 2.6, 3.4, 4.5, 4.6, 2.6, 0), q) * (.7 + .3 * min(1, opened + .2)) * (.80 + .20 * parts["lashes"])
            add("ink", q, edge + thick, edge - .35 * np.sign(thick), 12)
            for root, length, lean, base in ((20.0, 6.4, .62, 2.6), (15.4, 5.6, .86, 2.4), (-13.2, 3.0, -.55, 1.5)):
                z = lids(np.array([root]))[0][0] + bend((-17.6, -13, -5, 4, 12, 18, 22, 26), (0, 1.5, 2.6, 3.4, 4.5, 4.6, 2.6, 0), np.array([root]))[0] * .55
                f = np.linspace(0, 1, 6)
                way = np.array((lean, 1.0)) / math.hypot(lean, 1)
                length, base = length * parts["lashes"], base * parts["lashes"]
                spine = np.stack([root + way[0] * length * f + .9 * np.sign(lean) * f ** 2, z + way[1] * length * f * .72], 1)
                half = base * .5 * (1 - f)
                add_x = np.concatenate([spine[:, 0] - half, spine[:, 0] + half]) * scale * .001
                add_z = np.concatenate([spine[:, 1], spine[:, 1]]) * scale * .001
                out.append(("ink", np.stack([sign * (middle + add_x), EYE_Z + add_z], 1), 12))
            q = np.linspace(-8, 20, 17)
            floor = lids(q)[1]
            fine = .42 * np.sin(np.linspace(.25, 1, 17) * np.pi / 2) + .1
            add("under", q, floor + fine * .5, floor - fine, 9)
            for root, length in ((11.5, 2.4), (15, 2.9), (18, 2.6)):
                z = lids(np.array([root]))[1][0]
                f = np.linspace(0, 1, 4)
                half, length = .55 * (1 - f) * parts["lashes"], length * parts["lashes"]
                xs = np.concatenate([root + f * length * .75 - half, root + f * length * .75 + half]) * scale * .001
                zs = np.concatenate([z - f * length, z - f * length]) * scale * .001
                out.append(("ink", np.stack([sign * (middle + xs), EYE_Z + zs], 1), 10))
            q = np.linspace(-13, 17, 19)
            fold = lids(q)[0] + 6.6 - .012 * (q - 2) ** 2 + (1 - opened) * 3
            taper = np.sin(np.linspace(0, np.pi, 19)) * .55
            add("crease", q, fold + taper, fold, 3)
            # Brow: a long soft stroke, thicker at the nose.
            v = np.linspace(0, 1, 19)
            bx = -15.5 + 37 * v
            arch = 24.0 + high * 900 + 5.2 * np.sin(v * np.pi * .78) - 2.2 * v + turn * 6.5 * (v - .45) - 2.2 * max(0, turn) - (1 - opened) * 1.2
            full = (bend((0, .08, .35, .7, 1), (.35, 1.15, 1.3, .9, .05), v)) * parts.get("brow", 1)
            add("brow", bx, arch + full, arch - full, 4)

        # Nose: a small rosy leaf and a short stroke below it.
        f = np.linspace(0, 1, 9)
        nose = .247 * TALL
        body = np.sin(f * np.pi) ** .8
        out.append(("leaf", np.concatenate([np.stack([-.0005 - .0030 * body, nose + .0125 * f + .0005], 1), np.stack([.0010 + .0008 * body - .0012 * f, nose + .0125 * f + .0005], 1)]), 2))
        out.append(("under", np.concatenate([np.stack([-.0018 + .0040 * f, nose - .0006 - .0012 * f], 1), np.stack([-.0018 + .0040 * f, nose - .0006 - .0012 * f - .0007 * body], 1)]), 3))
        # Mouth.
        sounds = {name: want["mouth"].get(name, 0) for name in MOUTHS}
        total = sum(sounds.values())
        if total > .02:
            mw, mh = (sum(MOUTHS[s][i] * v for s, v in sounds.items()) / total for i in (0, 1))
            gap = min(1, total) * mh * size
            mw = .72 + (mw - .72) * min(1, total * 1.5)
        else:
            mw, gap = .72, want.get("gap", 0)
        half, deep, at = .0172 * mw * (.75 + .25 * size), .0205 * gap, .134 * TALL
        u = np.linspace(-1, 1, 21)
        curve = at + .0036 * corners * (u ** 2 - .35) - .0010 * np.cos(u * np.pi) * (1 - min(1, gap * 4))
        upper, lower = curve + deep * .28 * (1 - u ** 4), curve - deep * .85 * np.clip(1 - np.abs(u) ** 2.4, 0, 1)
        mouth = lambda name, k, a, b, layer: out.append((name, np.concatenate([np.stack([u * half * k, a], 1), np.stack([u * half * k, b], 1)]), layer))
        mouth("mouth", 1, upper, lower, 2)
        mouth("tongue", .70, np.maximum(lower, lower + deep * .34 * (1 - u ** 2)), lower + deep * .04, 3)
        mouth("white", .88, upper, np.maximum(upper - min(.0042, deep * .30) * np.clip((mw - .50) * 3, 0, 1), lower), 4)
        fine = .00052 * (.55 + .75 * np.abs(u) ** 1.5) * np.clip((1 - np.abs(u)) * 7, 0, 1)
        mouth("lip", 1.06, upper + fine, upper - fine, 5)
        mouth("lip", 1, lower + fine * .4, lower - fine * (1.0 if gap > .04 else .2), 5)
        v = np.linspace(-1, 1, 9)
        dent = at - .0088 - deep * .85
        out.append(("crease", np.concatenate([np.stack([v * .0042, np.full(9, dent) + .0002], 1), np.stack([v * .0042, dent - .00035 * (1 - v ** 2)], 1)]), 2))
        return out

    # --- hair ---

    def _hair(self):
        hair = self.colour["hair_colour"]
        inner = tint(hair, .62) if self.design["markings"] == "none" else self.colour["piece_colour"]
        shine = tuple(min(1, c * 1.55 + .075) for c in hair[:3]) + (1,)
        self.hair_paint = paint(f"{self.id} hair", hair, HAIR_SHADE, rim=.03, zones=[
            ("inner", inner, HAIR_SHADE, None), ("strand", tint(hair, .42), HAIR_SHADE, None), ("shine", shine, HAIR_SHADE, None)])
        points, faces, _ = self._skull(grow=.009)
        self.shell = BVHTree.FromPolygons(points.tolist(), faces.tolist())
        self.middle = np.array((0, -.002, .60 * TALL))
        style, soft = self.design["hair"], self.design["body"] in ("woman", "girl")
        if style != "bald":
            self._cap()
            kind = "spiky" if style == "spiky" else self.random.choice(FRINGES)
            still, loose = self._fringe(kind, soft and style in ("ponytail", "long", "twin_tails", "bun"))
            if style in ("ponytail", "twin_tails", "bun"):
                ties = {"ponytail": ((180, 30),), "bun": ((180, 38),), "twin_tails": ((124, 26), (-124, 26))}[style]
                self._locks("pulled hair", self._pulled(ties))
                for number, tie in enumerate(ties):
                    loose += self._ponytail(tie, number) if style != "bun" else []
                if style == "bun":
                    self._locks("bun", self._bun(ties[0]))
            else:
                near, far = self._fall({"long": .40 * self.parts["hair_length"], "bob": .085, "short": 0, "spiky": 0}[style])
                loose += far
                if near:
                    self._locks("hair", near)
                if style == "spiky":
                    self._locks("spikes", self._spikes())
            self._locks("fringe", still)
            if self.design["mane"] == "beard":
                self._locks("beard", self._beard())
            if loose:
                self._swinging("loose hair", loose, "head", self.head_solids)
        self._finish_face()

    def shell_path(self, controls, rows=26):
        """A path on the hair's surface through (angle from the front, height angle, millimetres above the surface)."""
        controls = np.asarray(controls, float)
        a, b = np.radians(controls[:, 0]), np.radians(controls[:, 1])
        ways = np.stack([np.sin(a) * np.cos(b), -np.cos(a) * np.cos(b), np.sin(b)], 1)
        far = np.concatenate([[0], np.cumsum(np.arccos(np.clip((ways[1:] * ways[:-1]).sum(1), -1, 1)))])
        at = np.linspace(0, far[-1], rows)
        table = np.stack([np.interp(at, far, row) for row in ways.T], 1)
        for _ in range(3):  # soft corners
            table[1:-1] = (table[:-2] + 2 * table[1:-1] + table[2:]) / 4
        ways, lift = unit(table), bend(far, controls[:, 2], at) * .001
        path = []
        for way, up in zip(ways, lift):
            hit = self.shell.ray_cast(Vector(self.middle), Vector(way))
            path.append(self.middle + way * (hit[3] + up))
        return np.array(path), ways

    def _cap(self):
        """Hair that lies close to the skull, up to the hairline."""
        points, faces, _ = self._skull(grow=.0035)
        x, y, z = points.T
        angle = np.degrees(np.arctan2(np.abs(x), -y))
        inside = z - np.interp(angle, *HAIRLINE) * TALL
        points = points + facing(points, faces) * (.0062 * step(inside, .004, .045))[:, None]
        points, faces = cut(points, faces, inside)
        points, faces, _ = thicken(points, faces, .003)
        self.put("scalp", points + (0, 0, CHIN), faces, self.hair_paint, {"head": 1.0}, self.colour["hair_colour"])

    @staticmethod
    def taper(rows, wide, start=.55, tip=2.6):
        """Widest near the middle, ending in a point."""
        t = np.linspace(0, 1, rows)
        return wide * (start + (1 - start) * np.sin(np.minimum(1, t * 1.7) * np.pi / 2)) * (1 - t ** tip) + .0002

    def _fringe(self, kind, sides):
        """The locks on the forehead and beside the face. Returns those that only turn with the head, and those that hang free."""
        still, loose = [], []
        #        root angle, tip angle, tip height, half width, lift in the middle and at the tip
        locks = [(-38, -62, -38, 12, 9, 6), (34, 60, -37, 15, 9, 6), (-24, -38, -15, 14, 12, 8), (24, 45, -20, 15, 12, 8), (-12, -16, -10, 12, 13, 8), (8, 23, -8, 15, 13, 8), (-1, 1, -7, 12, 13, 8),
                 (-31, -48, -27, 15, 14, 9), (-17, -28, -18, 17, 16, 11), (13, 34, -19, 19, 16, 11), (-4, 10, -18, 18, 18, 12), (-9, -6, -22, 3.6, 19.5, 13), (16, 27, -26, 3.4, 19.5, 13), (30, 53, -32, 3, 14, 11)]
        chance = self.random
        turned = []
        for n, (root, tip, low, wide, middle, end) in enumerate(locks):
            if kind == "swept":  # everything to one side
                tip, low = root + 25 + 5 * (n % 3), low - 5 * (root > 0)
                low = max(low, -8) if abs(tip) < 44 else low  # no lock hangs into an eye
            elif kind == "parted":  # away from the middle
                way = 1 if root >= -1 else -1
                tip, low, root = way * (abs(tip) * .55 + 34), low - 7, root + way * 5
            elif kind == "spiky":
                tip, low, middle, end = tip * 1.15 + chance.uniform(-9, 9), low * .45 + chance.uniform(-6, 5), middle + 5, end + chance.uniform(12, 24)
            turned.append((root, tip, low, wide, middle, end))
        for root, tip, low, wide, middle, end in turned:
            path, out = self.shell_path([(root * .5, 84, 1), (root, 60, middle * .7), (root + (tip - root) * .30, 30, middle), (root + (tip - root) * .75, 4, (middle + end) / 2), (tip, low, end)])
            t = np.linspace(0, 1, len(path))
            half = wide * .001 * np.interp(t, (0, .15, .45, .68, .85, 1), (.35, .62, 1, .97, .62, 0)) + .0002
            still.append((path, half, half * .30 + .0008, out, wide > 5))
        for side in (1, -1) if sides else ():
            for turn, back, long, wide, wave in ((66, 0, .245, 15, 1), (76, .010, .150, 9, -.6), (58, -.004, .120, 3, .8)):
                long *= self.parts.get("hair_length", 1)
                shell, out = self.shell_path([(side * 26, 76, 1), (side * (turn - 18), 48, 6), (side * turn, 14, 6)], 9)
                x, y, z = shell[-1]
                drop = np.array([.16, .34, .55, .78, 1.0])
                x = abs(x) + np.array([.002, .0005, -.006, -.010, -.008]) + wave * .004 * np.sin(drop * 5)
                free = np.stack([side * x, y + np.array([-.002, -.007, -.016, -.022, -.018]) + back * drop, z - (z + long) * drop], 1)
                path = self._through(np.concatenate([shell, free]))
                t = np.linspace(0, 1, len(path))
                half = wide * .001 * np.interp(t, (0, .15, .45, .72, .9, 1), (.35, .65, 1, .92, .5, 0)) + .0002
                away = np.stack([np.full(len(path), side * 1.0), np.full(len(path), -.75), np.linspace(.5, 0, len(path))], 1)
                loose.append({"path": path, "half": half, "thick": half * .30 + .0008, "out": away, "firm": (1, 1, 1, .60, .34, .22, .15, .11), "wide": wide > 5})
        return still, loose

    @staticmethod
    def _through(points, rows=26):
        """Even steps along a smooth curve through the points."""
        points = np.asarray(points, float)
        far = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))])
        return bend(far, points, np.linspace(0, far[-1], rows))

    def _fall(self, long):
        """Hair that falls from the crown over the head: down the back, to the chin, or only to the nape. Two layers, the upper one shorter."""
        near, far = [], []
        for side in (1, -1):
            for layer in (0, 1):
                for n, angle in enumerate(np.linspace(66 + 5 * layer, 176, 10 - layer)):
                    lift, wide = 6 + 6 * layer, .0165 + .001 * layer
                    if long:
                        shell, _ = self.shell_path([(side * angle * .5, 82, 1), (side * angle, 46, lift), (side * angle, 6, lift + 3), (side * angle, -12, lift + 3)], 10)
                        x, y, z = shell[-1]
                        size = long * (1 - .16 * layer) * (1.0 if angle > 95 else .92)
                        drop = np.array([.14, .34, .56, .78, 1.0])
                        curl = -.030 if long < .15 else -.012  # a short cut turns inwards at the ends
                        in_ = unit(np.array((x, y - .01, 0)))
                        free = np.stack([x + in_[0] * (curl * drop ** 2 + .004 * np.sin(drop * 6 + n)), y + in_[1] * curl * drop ** 2 + .010 * np.sin(drop * 4 + n), z - size * drop], 1)
                        path = self._through(np.concatenate([shell, free]))
                        t = np.linspace(0, 1, len(path))
                        half = wide * np.interp(t, (0, .12, .45, .8, .93, 1), (.35, .70, 1, 1.02, .72, .02)) + .0002
                        out = np.tile(unit(np.array((x, y, .01))), (len(path), 1))
                        firm = (1, 1, 1, .58, .34, .22, .15, .11) if long > .15 else (1, 1, 1, .95, .80, .62, .46, .36)
                        far.append({"path": path, "half": half, "thick": half * .30 + .0008, "out": out, "firm": firm, "wide": True, "inner": layer == 0 and n % 4 == 1 and long > .15})
                    else:
                        low = -16 - 14 * step(np.array(angle), 95, 135) + 5 * (n % 2) + 8 * layer
                        path, out = self.shell_path([(side * angle * .5, 82, 1), (side * angle, 46, lift + 1), (side * angle, 10, lift + 3), (side * (angle + 4), float(low), lift + (7 if layer else 1))])
                        t = np.linspace(0, 1, len(path))
                        half = wide * np.interp(t, (0, .12, .45, .75, .92, 1), (.35, .70, 1, .92, .50, 0)) + .0002
                        near.append((path, half, half * .32 + .0008, out, True))
        return near, far

    def _spikes(self):
        """Thick locks that stand off the head in every direction but the face."""
        out, chance = [], self.random
        for height, count, long in ((76, 7, .112), (56, 12, .132), (32, 15, .128), (8, 15, .108), (-12, 11, .082)):
            for k in range(count):
                angle = -180 + 360 * (k + .5 * (height == 50 or height < 0)) / count + chance.uniform(-7, 7)
                if abs(angle) < (30 if height > 40 else 62):
                    continue
                path, ways = self.shell_path([(angle, height + 8, 0), (angle, height, 4)], 3)
                root, way = path[0], ways[0]
                aim = unit(way * .66 + np.array((0, .46, .40 if height > 0 else -.22)) + np.array([chance.uniform(-.2, .2) for _ in range(3)]))
                size = long * chance.uniform(.82, 1.2)
                t = np.linspace(0, 1, 26)[:, None]
                line_ = root + way * size * .42 * (t * (1 - t)) * 2 + aim * size * t + np.array((0, 0, -.16)) * size * t ** 2
                half = size * .185 * np.interp(t[:, 0], (0, .15, 1), (.86, 1, .0)) ** .92 + .0002
                out.append((line_, half, half * .34 + .0006, np.tile(unit(np.cross(aim, np.cross(way, aim)) + way * .2), (26, 1)), True))
        return out

    def _bun(self, tie):
        """Locks wound around a knot."""
        path, ways = self.shell_path([(tie[0], tie[1] + 1, 2), (tie[0], tie[1], 30)], 3)
        axis, centre = ways[-1], path[-1]
        one = unit(np.cross(axis, (1.0, .2, 0)))
        two = np.cross(axis, one)
        out, r = [], .046
        for k in range(10):
            t = np.radians(np.linspace(-84, 86, 26))
            turn = 2 * np.pi * k / 10 + .95 * t
            way = np.outer(np.sin(t), axis) + np.cos(t)[:, None] * (np.cos(turn)[:, None] * one + np.sin(turn)[:, None] * two)
            half = .0185 * np.cos(t) ** .55 + .0012
            out.append((centre + way * r * np.array((1.0, 1.0, .94)), half, half * .34 + .001, way, True))
        return out

    def _beard(self):
        out, chance = [], self.random
        surface = BVHTree.FromPolygons(self.skull.tolist(), self._skull()[1].tolist())
        for high, count, long in ((.024, 13, .058), (.004, 11, .086)):
            for k in np.linspace(-1, 1, count):
                a = math.radians(k * 74)
                way = np.array((math.sin(a), -math.cos(a), 0))
                start = np.array((0, .02, high + .056 * abs(k) ** 1.6))
                hit = surface.ray_cast(Vector(start + way * .3), Vector(-way), .4)
                if hit[0] is None:
                    continue
                root = np.array(hit[0]) - way * .002
                size = long * (1.15 - .62 * abs(k)) * chance.uniform(.9, 1.1)
                t = np.linspace(0, 1, 26)[:, None]
                path = root + way * .013 * np.sin(t * np.pi) + np.array((0, .010, -1.0)) * size * t
                half = .0150 * np.interp(t[:, 0], (0, .3, .7, 1), (.8, 1, .62, .02))
                out.append((path, half, half * .3 + .0008, np.tile(way, (26, 1)), False))
        for side in (1, -1):  # the moustache
            t = np.linspace(0, 1, 26)
            x, z = side * (.002 + .030 * t), .0385 - .016 * t ** 1.8
            y = np.array([(surface.ray_cast((a, -1, b), (0, 1, 0))[0] or Vector((0, -.09, 0))).y for a, b in zip(x, z)])
            half = .0052 * np.interp(t, (0, .3, .7, 1), (.5, 1, .7, .02))
            out.append((np.stack([x, y - .0025, z], 1), half, half * .5 + .0006, np.tile((0, -1.0, 0), (26, 1)), False))
        return out

    def _pulled(self, ties):
        """Hair combed back from the hairline to the tie, or to the tie on its own side."""
        out = []
        starts = [(a, None) for a in (57, 66, 76, 90, 104, 118, 133, 148, 164)]
        for side in (1, -1):
            goal, up = (180, ties[0][1]) if len(ties) == 1 else (abs(ties[0][0]), ties[0][1])
            for number, (angle, high) in enumerate(starts):
                z = np.interp(angle, *HAIRLINE) + .015
                high = math.degrees(math.atan2((z - .60) * TALL, .088))
                end = (goal - (side if goal == 180 else 1) * 4 * (1 - number / 8), up + 9 * (.5 - number / 8))
                middle = (angle + (goal - angle) * .5, high + (up - high) * .45 + 8 * math.sin(math.radians(angle)))
                path, away = self.shell_path([(side * angle, high, 1.5), (side * middle[0], middle[1], 4.5), (side * end[0], end[1], 3)])
                half = np.interp(np.linspace(0, 1, len(path)), (0, .08, .4, 1), (.004, .0095, .0150, .0050))
                out.append((path, half, half * .30 + .001, away, True))
            for angle, high in ((52, 32), (47, 47), (38, 60), (26, 69), (9, 74)):
                path, away = self.shell_path([(side * angle, high, 4), (side * (angle + (goal - angle) * .30), 84 - angle * .32, 7), (side * (goal - 4), up + 24, 3.5), (side * (goal - 1), up + 2, 2)])
                half = np.interp(np.linspace(0, 1, len(path)), (0, .08, .45, 1), (.004, .010, .0165, .0055))
                out.append((path, half, half * .30 + .001, away, True))
        return out

    def _ponytail(self, tie, number=0):
        """A tail of hair that leaves the head at the tie. Two smaller ones hang at the sides."""
        path, _ = self.shell_path([(tie[0], tie[1] + 1, 2), (tie[0], tie[1], 12)], 3)
        base, long = path[-1], self.parts["hair_length"]
        single = tie[0] == 180
        turn = math.radians(tie[0])
        back, beside = np.array((math.sin(turn), -math.cos(turn), 0)), np.array((-math.cos(turn), -math.sin(turn), 0))
        spots = np.array([(-.010, -.004), (.020, .012), (.048, .010), (.070, -.024), (.080, -.085), (.080, -.165), (.070, -.255), (.056, -.345), (.044, -.430)]) * ((1, 1) if single else (.78, .86))
        spine = base + np.outer(spots[:, 0], back) + np.outer(spots[:, 1], (0, 0, 1.0))
        spine[4:] = spine[3] + (spine[4:] - spine[3]) * long
        curve = self._through(spine, 60)
        locks = []
        for n in range(17):
            ring = 0 if n < 7 else 1
            a = (n * 2 * np.pi / 7 + .3) if ring == 0 else ((n - 7) * 2 * np.pi / 10)
            reach = (.80 + .10 * math.sin(n * 2.3)) if ring == 0 else (.90 + .10 * math.sin(n * 1.7 + 1))
            t = np.linspace(0, reach, 26)
            centre = bend(np.linspace(0, 1, 60), curve, t)
            swell = np.interp(t, (0, .06, .20, .45, .75, 1.0), (.005, .008, .025, .031, .021, .004)) * (.55 if ring == 0 else 1.0) * (1 if single else .74)
            twist = a + .5 * np.sin(t * 3 + n)
            sideways, behind = np.cos(twist), np.sin(twist)
            way = unit(np.gradient(centre, axis=0))
            normal = np.outer(way @ back, (0, 0, 1.0)) - np.outer(way[:, 2], back)
            path = centre + beside * 1.25 * (sideways * swell)[:, None] + normal * (behind * swell)[:, None]
            outward = beside * sideways[:, None] + normal * behind[:, None]
            half = np.interp(np.linspace(0, 1, 26), (0, .1, .4, .75, 1), (.005, .011, .0165, .0125, .0004)) * (1 - .12 * ring * (n % 3))
            locks.append({"path": path, "half": half, "thick": half * .32 + .0008, "out": outward, "firm": (1, .97, .70, .30, .16, .10, .07, .05), "wide": True, "inner": n in (1, 3, 5), "tail": True})
        for n, (x, off, reach) in enumerate(((.03, .012, .72), (-.034, .008, .60), (.012, .034, .95))):
            centre = bend(np.linspace(0, 1, 60), curve, np.linspace(.04, reach, 26))
            path = centre + np.outer(x * np.sin(np.linspace(0, 1, 26) * 2.4), beside) + np.outer(off * np.sin(np.linspace(0, 1, 26) * 2.8), back)
            locks.append({"path": path, "half": self.taper(26, .0030, .6), "thick": self.taper(26, .0014, .6), "out": np.tile(beside * x + back * .02, (26, 1)), "firm": (1, .95, .6, .26, .14, .09, .06, .04), "wide": False, "tail": True})
        # The band that holds it.
        axis = unit(spine[1] - spine[0])
        u = beside
        v = np.cross(axis, u)
        a = np.linspace(0, 2 * np.pi, 29)[:-1]
        shapes, faces, count = [], [], 0
        for shift, wide in ((.000, .0140), (.0075, .0145)):
            ring = base + axis * (shift + .001) + np.outer(np.cos(a) * wide * 1.12, u) + np.outer(np.sin(a) * wide, v)
            b = np.linspace(0, 2 * np.pi, 11)[:-1]
            around = unit(ring - base - axis * (shift + .001))
            tube = ring[:, None] + around[:, None] * (np.cos(b)[None, :, None] * .0045) + axis * (np.sin(b)[None, :, None] * .0045)
            r, i = np.meshgrid(np.arange(28), np.arange(10), indexing="ij")
            r2, i2 = (r + 1) % 28, (i + 1) % 10
            faces += (np.stack([r * 10 + i, r * 10 + i2, r2 * 10 + i2, r2 * 10 + i], -1).reshape(-1, 4) + count).tolist()
            shapes.append(tube.reshape(-1, 3))
            count += 280
        piece = self.colour["piece_colour"]
        self.put(f"hair tie {number}", np.concatenate(shapes) + (0, 0, CHIN), faces, paint(f"{self.id} tie", piece), {"head": 1.0}, piece)
        return locks

    ACROSS = 25

    def _marks(self, points, wide, tail, inner):
        """Pale bands with ragged edges and thin dark lines, both painted at fixed places. points: rows x across x 3, in head space."""
        rows, across = points.shape[:2]
        chance, t = self.random, np.linspace(0, 1, rows)
        shine, strand = np.full((rows, across), -1.0), np.full((rows, across), -1.0)
        outer = range(1, across // 2 + 1)
        if wide:
            z = points[:, :, 2]
            for centre, tall in (((.20, .035), (.50, .022)) if tail else ((None, .0125),)):
                shift = chance.uniform(-.004, .004)
                for k in outer:
                    if chance.random() < .10:
                        continue
                    tooth = 1.0 if k % 2 else .45  # long and short in turn, like the tips of a brush
                    up, down = tall * tooth * chance.uniform(.45, 1.0), tall * (1.45 - tooth) * chance.uniform(.55, 1.5)
                    spot = (t - centre - shift * 3) if centre else (z[:, k] - (.775 * TALL + shift)) * -1
                    shine[:, k] = np.maximum(shine[:, k], np.minimum(spot + up, down - spot) / tall)
            for k in chance.sample(list(outer)[1:-1], 2):
                begin, end = chance.uniform(.12, .42), chance.uniform(.78, .97)
                strand[:, k] = np.where((t > begin) & (t < end), .11 * np.sin(np.clip((t - begin) / (end - begin), 0, 1) * np.pi), -1)
        inside = np.full((rows, across), -1.0)
        inside[:, across // 2 + 1:] = 1.0
        if inner:
            inside[:] = 1.0
        return {"shine": shine.ravel(), "strand": strand.ravel(), "inner": inside.ravel()}

    def _locks(self, name, specs):
        """Hair that turns with the head."""
        shapes = [lock(path, half, thick, out, self.ACROSS) for path, half, thick, out, _ in specs]
        marks = [self._marks(shape, spec[4], False, False) for shape, spec in zip(shapes, specs)]
        for one in marks:
            one["inner"][:] = -1
        if name == "fringe":
            self._fringe_shadow(shapes)
        points = np.concatenate([shape.reshape(-1, 3) for shape in shapes]) + (0, 0, CHIN)
        self.put(name, points, lock_faces(len(shapes), shapes[0].shape[0], self.ACROSS), self.hair_paint, {"head": 1.0}, self.colour["hair_colour"],
                 **{key: np.concatenate([one[key] for one in marks]) for key in marks[0]})

    def _fringe_shadow(self, shapes):
        """The fringe leaves its own outline on the forehead, a little lower."""
        for shape in shapes:
            left, right = shape[:, 0], shape[:, self.ACROSS // 2 + (self.ACROSS % 2 == 0)]
            keep = np.linspace(8, len(shape) - 1, 13).astype(int)
            one, two = (np.stack([edge[keep, 0] * .97 + .0025, edge[keep, 2] - .0075], 1) for edge in (left, right))
            top = np.clip(np.concatenate([one, two]), (-.0655, .30 * TALL), (.0655, .795 * TALL))
            self.shadow_shapes.append(top)

    def _swinging(self, name, specs, bone, solids):
        """Hair that hangs from the head and arrives late."""
        shapes = [lock(spec["path"], spec["half"], spec["thick"], spec["out"], self.ACROSS) for spec in specs]
        marks = [self._marks(shape, spec["wide"], spec.get("tail"), spec.get("inner")) for shape, spec in zip(shapes, specs)]
        thing = self.put(name, np.concatenate([shape.reshape(-1, 3) for shape in shapes]) + (0, 0, CHIN), lock_faces(len(specs), 26, self.ACROSS), self.hair_paint, None,
                         self.colour["hair_colour"], **{key: np.concatenate([one[key] for one in marks]) for key in marks[0]})
        origin = np.array(self.rest[bone]) - (0, 0, CHIN)
        paths = np.stack([spec["path"] for spec in specs]) - origin
        few = paths[:, np.linspace(0, 25, 8).round().astype(int)]
        table = between(8, 26)
        strands = Strands(few, np.stack([spec["firm"] for spec in specs]))
        self.swings.append(strands)
        self.loose = dict(thing=thing, strands=strands, bone=bone, solids=solids, table=table, detail=paths - table @ few,
                          half=np.stack([spec["half"] for spec in specs]), thick=np.stack([spec["thick"] for spec in specs]), out=np.stack([unit(spec["out"]) for spec in specs]))

    def _place(self, bone):
        return np.array((self.world.to_quaternion() @ self.turns[bone]).to_matrix()), np.array(self.world @ self.places[bone])

    def head_solids(self):
        """What the hair must not enter: skull, neck, shoulders and trunk."""
        s, at = self.scale, lambda role, offset=(0, 0, 0): np.array(self.point(role, offset))
        g, wide = self.big, self.build["shoulders"]
        yield at("head", (0, -.002 * g, .125 * g)), at("head", (0, -.004 * g, .115 * g)), .076 * s * g, .074 * s * g
        yield at("neck", (0, 0, 0)), at("head", (0, 0, .02)), .050 * s * self.build["neck"], .046 * s * self.build["neck"]
        yield at("chest", (0, 0, 0)), at("chest", (0, .004, .135)), .098 * s, .090 * s
        yield at("chest", (.09 * wide, .006, .130)), at("chest", (-.09 * wide, .006, .130)), .064 * s, .064 * s
        yield at("chest", (.052, -.056 if self.build["bust"] else -.034, .030)), at("chest", (-.052, -.056 if self.build["bust"] else -.034, .030)), .068 * s, .068 * s
        for side in ("left", "right"):
            yield at(f"{side}UpperArm"), at(f"{side}LowerArm"), .058 * s, .054 * s

    def flow(self, t, heading, wind):
        hair, size = self.loose, self.scale * self.big
        if hair:
            turn, place = self._place(hair["bone"])
            chains = hair["strands"].move(turn, place, size, t, wind * 1.6, list(hair["solids"]()))
            path = hair["table"] @ chains + (hair["detail"] * size) @ turn.T
            shape = lock(path, hair["half"] * size, hair["thick"] * size, hair["out"] @ turn.T, self.ACROSS)
            move_points(hair["thing"], shape.reshape(-1, 3))
        skirt = self.skirt
        if not skirt:
            return
        turn, place = self._place("hips")
        chains = skirt["strands"].move(turn, place, self.scale, t, wind, list(self.leg_solids()))
        soft = chains.copy()
        for _ in range(2):  # neighbours share a bump, so no edge folds over
            soft[1:-1, 1:] = (soft[:-2, 1:] + 2 * soft[1:-1, 1:] + soft[2:, 1:]) / 4
        rows = self.spread(skirt["down"], soft, skirt["across"]) + (skirt["detail"] * self.scale) @ turn.T
        move_points(skirt["thing"], rows.reshape(-1, 3))

    @staticmethod
    def spread(down, chains, across):
        """From a few points on a few chains to all points of the cloth: rows x columns x 3."""
        return np.tensordot(across, down @ chains, 1).swapaxes(0, 1)

    # --- body ---

    def limb(self, points):
        """For the arm on the same side: how far along it (0 shoulder, 1 elbow, 2 wrist) and how far from its middle."""
        shoulder, elbow, wrist = (np.array(self.rest[f"left{n}"]) for n in ("UpperArm", "LowerArm", "Hand"))
        q = np.stack([np.abs(points[0]), points[1], points[2]], -1)
        out = []
        for a, b in ((shoulder, elbow), (elbow, wrist)):
            way = b - a
            t = ((q - a) @ way) / (way @ way)
            out.append((t, np.linalg.norm(q - a - np.clip(t, 0, 1)[..., None] * way, axis=-1)))
        (t, near), (u, far) = out
        lower = far < near
        return np.where(lower, 1 + u, np.minimum(t, 1)), np.where(lower, far, near)

    def weights(self, points):
        """How much each bone moves each point. It only depends on the place, so cloth moves like the skin below it."""
        x, y, z = points.T
        shares = {}
        hips, spine, chest, neck, head = np.ones(len(x)), step(z, .965, 1.045), step(z, 1.07, 1.17), step(z, 1.300, 1.345), step(z, 1.385, 1.430)
        trunk = {"hips": hips - spine, "spine": spine - chest, "chest": chest - neck, "neck": neck - head, "head": head}
        along, away = self.limb((x, y, z))
        shoulder = np.array(self.rest["leftUpperArm"])
        reach = (np.abs(x) - shoulder[0]) * .9 - (z - shoulder[2]) * .3
        arm = step(column((x, y, z), self.torso) - (away - .042), -.025, .030) * step(reach, -.045, .050) * (z > .60) * (along > -.6)
        arm = np.where((along > .45) & (away < .10) & (np.abs(x) > .17), 1.0, arm)
        leg = step((.895 - z) + (np.abs(x) - .08) * .45, -.055, .065) * (1 - arm)

        def halved(share, full):
            """The helper bone takes most around the joint, from both sides alike."""
            half = 4 * share * (1 - share) * full
            return share - np.minimum(half / 2, share), half
        left = step(x, -.016, .016)
        for side, here in (("left", left), ("right", 1 - left)):
            mine = arm * (np.sign(x) == (1 if side == "left" else -1))
            upper, joint = halved(mine, HALVES["Shoulder"][2])
            elbow, hand = step(along, 1 - .042 / LOWER, 1 + .042 / LOWER), step(along, 2 - .02 / LOWER, 2 + .02 / LOWER)
            lower, bent = halved(elbow, HALVES["Elbow"][2])
            keep = 1 - lower - bent
            shares |= {f"{side}Shoulder": joint, f"{side}UpperArm": upper * keep, f"{side}Elbow": upper * bent, f"{side}LowerArm": upper * lower * (1 - hand), f"{side}Hand": upper * lower * hand}
            mine = leg * here
            thigh, joint = halved(mine, HALVES["Hip"][2])
            lower, bent = halved(step(.492 - z, -.052, .052), HALVES["Knee"][2])
            foot = step(.088 - z + (-.02 - y) * .35, -.022, .022)
            toes = step(-.078 - y, -.020, .020) * foot
            keep = 1 - lower - bent
            shares |= {f"{side}Hip": joint, f"{side}UpperLeg": thigh * keep, f"{side}Knee": thigh * bent, f"{side}LowerLeg": thigh * lower * (1 - foot), f"{side}Foot": thigh * lower * (foot - toes),
                       f"{side}Toes": thigh * lower * toes}
        used = sum(shares.values())
        for name, share in trunk.items():
            shares[name] = share * np.clip(1 - used, 0, 1)
        total = sum(shares.values())
        return {name: share / total for name, share in shares.items() if share.max() > .004}

    def trunk(self, p, grow=0.0):
        """Trunk and legs. `grow` makes room for cloth."""
        q = (np.abs(p[0]), p[1], p[2])
        shape = column(p, self.torso)
        if self.build["bust"]:
            shape = melt(shape, ball(q, (.049, -.060, 1.170), (.055, .044, .052)), .040)
        legs = column(q, self.legs)
        if self.design["outfit"] in ("kurta", "jacket"):
            _, y, z = q
            top = .96 if not self.wears["skirt"] else .60  # below the hem, or they would come through the skirt
            loose = step(z, .10, .16) * step(top - z, .0, .16)
            fold = .0030 * np.sin(z * 118 + 9 * y / .05) * (np.exp(-((z - .16) / .05) ** 2) + .7 * np.exp(-((z - .48) / .06) ** 2))
            legs = legs - loose * (.0105 + fold)
        shape = melt(shape, legs, .055)
        shape = melt(shape, rod(q, (.026, .022, 1.322), (self.rest["leftUpperArm"].x - .015, .014, 1.292), .024, .032), .045)
        return shape - grow

    def _body(self):
        def solid(p):
            return self.trunk(p)
        low = .285 if self.wears["shoes"] == "high" else .088
        points, faces = skin(solid, (-.26, -.19, low - .015), (.26, .19, 1.455), .0078, even=True)
        points, faces = cut(points, faces, points[:, 2] - low)
        # The coat covers sides and back in every pose, so nothing is left there that could come through it.
        x, y, z = points.T
        chest = np.minimum(.092 - np.abs(x), -.004 - y)
        if not self.wears["opens"]:
            chest = np.minimum(np.minimum(.070 - np.abs(x), -.004 - y), z - 1.15) if self.wears["collar"] == "cross" else np.full(len(x), -1.0)
        hidden = 1.03 if self.wears["opens"] or not self.wears["skirt"] else .84  # under a closed skirt there are only legs
        seen = np.maximum(np.maximum(hidden - z, z - (1.305 if self.wears["collar"] != "none" else 1.275)), chest)
        points, faces = cut(points, faces, seen)
        x, y, z = points.T
        sunk = step(np.abs(x), .058, .085) * step(z, .99, 1.03) * step(1.31 - z, 0, .03)
        points = points - facing(points, faces) * (.005 * sunk)[:, None]
        x, y, z = points.T
        tone, dark = self.colour["skin_colour"], self.colour["trouser_colour"]
        shirt = (.66, .70, .79, 1)  # never near the colour of skin
        neckline = 1.346 + .22 * y if self.wears["collar"] in ("lapel",) else np.full(len(y), 0.0)
        zones = [("shirt", shirt, (.70, .60, .66, 1), None), ("trousers", dark, DARK_SHADE, None), ("seam", tint(dark, .25), DARK_SHADE, .0016), ("dart", tint(shirt, .45), WHITE_SHADE, .0014)]
        side_seam = np.where(np.abs(x) > .083, y - .010 - .004 * np.sin(z * 9), -1)
        attributes = {"shirt": neckline - z, "trousers": .985 - z, "seam": np.where(z < .97, side_seam, -1),
                      "dart": np.where((y < 0) & (z > .99) & (z < 1.13), np.abs(x) - .052 - .16 * (z - 1.04), -1)}
        shade = .5 - .42 * step(z - .30 * y, 1.352, 1.374)
        material = paint(f"{self.id} skin", tone, SKIN_SHADE, zones=zones, rim=.0, open_to_light=True)
        self.put("body", points, faces, material, self.weights(points), dark, inset=.008, open=shade, **attributes)
        if self.wears["collar"] == "lapel":
            self._neckband(shirt)
        if self.wears["sleeve"] < 1.7 or self.wears["wide"] > .02:
            self._arms()

    def _arms(self):
        """Bare arms, for short and for wide sleeves."""
        shoulder, elbow, wrist = (np.array(self.rest[f"left{n}"]) for n in ("UpperArm", "LowerArm", "Hand"))
        size = self.arm_size
        begin = shoulder + (elbow - shoulder) * .30
        points, faces = skin(lambda p: melt(rod(p, begin, elbow, .036 * size, .031 * size), rod(p, elbow, wrist, .031 * size, .0205), .03), np.minimum(begin, wrist) - .06, np.maximum(begin, wrist) + .06, .0072)
        tone = self.colour["skin_colour"]
        material = paint(f"{self.id} arms", tone, SKIN_SHADE, rim=0)
        for side, sign in (("left", 1), ("right", -1)):
            here = points * (sign, 1, 1)
            self.put(f"{side} arm", here, faces if sign > 0 else faces[:, ::-1], material, self.weights(here), warm(tone, 1.0, .5, .42))

    def ring(self, heights, angles, grow):
        """Points around the trunk. heights and grow: one number for each angle, or one for all."""
        heights, grow = np.broadcast_to(heights, angles.shape), np.broadcast_to(grow, angles.shape)
        cx, cy, wide, front, back = self.torso(heights)
        side, ahead = np.sin(angles), -np.cos(angles)
        depth = np.where(ahead < 0, front, back)
        return np.stack([cx + side * (wide + grow), cy + ahead * (depth + grow), heights], -1)

    def sheet(self, name, rows, thick, material, tone, weights=None, closed=False, **marks):
        """A strip of cloth or leather from rows of points, with a real thickness. rows: r x n x 3, outside up."""
        r, n = rows.shape[:2]
        i, j = np.meshgrid(np.arange(r - 1), np.arange(n if closed else n - 1), indexing="ij")
        k = (j + 1) % n
        faces = np.stack([i * n + j, i * n + k, (i + 1) * n + k, (i + 1) * n + j], -1).reshape(-1, 4)
        points, faces, _ = thicken(rows.reshape(-1, 3), faces, thick)
        marks = {key: np.tile(np.asarray(value, float).reshape(-1), 2) for key, value in marks.items()}
        marks.setdefault("inside", np.concatenate([np.full(r * n, -1.0), np.full(r * n, 1.0)]))
        return self.put(name, points, faces, material, weights if weights is not None else self.weights(points), tone, **marks)

    def _neckband(self, shirt):
        """The high collar of the shirt."""
        a = np.linspace(0, 2 * np.pi, 49)[:-1]
        rows = np.stack([self.ring(low + .22 * (-np.cos(a) * .040 + .018), a, grow) for low, grow in ((1.318, .0035), (1.330, .0050), (1.346, .0046), (1.352, .0036), (1.3535, .0016))][::-1])
        tone = tint(shirt, .86)
        edge = np.broadcast_to(np.array([.5, .5, .5, -.5, -.5])[:, None], rows.shape[:2])
        self.sheet("neckband", rows, .003, paint(f"{self.id} neckband", tone, (.70, .60, .66, 1), zones=[("trim", self.colour["piece_colour"], WHITE_SHADE, None)]), tone, closed=True, trim=-np.abs(edge))

    # --- hands ---

    def _hands(self):
        tone = self.colour["skin_colour"]
        glove_tone = (.075, .040, .030, 1)
        cell = 2.3
        chains = {name: (np.array(spots, float), radii) for name, (*spots, radii) in FINGERS.items()}

        def solid(p):
            u, v, w = p
            wrist = rod((u, v, w * 1.30), (-75, 0, 0), (12, 0, 0), 19.5, 21)
            palm = melt(wrist, ball(p, (46, 0, 0), (50, 35, 13.5)), 16)
            for knuckle, root, thick in (((80, 23, 0), (18, 9, 0), 10), ((84, 7, -1), (18, 3, 0), 10.5), ((80, -10, -1), (18, -4, 0), 10), ((72, -24, 0), (18, -10, 0), 9)):
                palm = melt(palm, rod(p, root, knuckle, thick, thick * .92), 7)
            palm = melt(palm, ball(p, (33, 23, 8), (25, 15, 12)), 12)
            fingers = None
            for spots, radii in chains.values():
                one = np.minimum.reduce([rod(p, spots[i], spots[i + 1], radii[i], radii[i + 1]) for i in range(3)])
                one = np.minimum(one, ball(p, spots[1], (radii[1] * 1.10,) * 3))
                fingers = one if fingers is None else melt(fingers, one, 2.0)
            return melt(palm, fingers, 9)
        points, faces = skin(solid, (-62, -52, -28), (182, 80, 34), cell)
        way = unit(slope(solid, points, .05))
        u, v, w = points.T
        reach, near, digit = np.full(len(u), -99.0), np.full(len(u), 1e9), np.zeros(len(u), int)
        nail = np.full(len(u), -1.0)
        for number, (name, (spots, radii)) in enumerate(chains.items()):
            lengths = np.linalg.norm(np.diff(spots, axis=0), axis=1)
            best, spot = np.full(len(u), 1e9), np.zeros(len(u))
            for i in range(3):
                line_way = (spots[i + 1] - spots[i]) / lengths[i]
                t = (points - spots[i]) @ line_way
                t = np.clip(t, -25 if i == 0 else 0, lengths[i] + (12 if i == 2 else 0))
                far = np.linalg.norm(points - spots[i] - t[:, None] * line_way, axis=1) - radii[i]
                spot, best = np.where(far < best, lengths[:i].sum() + t, spot), np.minimum(best, far)
            mine = best < near
            reach, near, digit = np.where(mine, spot, reach), np.minimum(near, best), np.where(mine, number, digit)
            tip, last = spots[3], (spots[3] - spots[2]) / lengths[2]
            flat_way = np.array((0, 0, 1.0)) if name != "Thumb" else unit(np.array((.15, -.55, .80)))
            across = np.cross(last, flat_way)
            q = points - (tip - last * lengths[2] * .28)
            nail = np.maximum(nail, np.where((way @ flat_way) < -.35, 1 - np.hypot(q @ last / 7.2, q @ across / (radii[3] * .78)), -1))
        shares = {"Hand": np.ones(len(u))}
        for number, (name, (spots, radii)) in enumerate(chains.items()):
            lengths = np.linalg.norm(np.diff(spots, axis=0), axis=1)
            on = (digit == number)
            first = step(reach, -9, 8) if name != "Thumb" else step(reach, -8, 16)
            second, third = step(reach, lengths[0] - 6, lengths[0] + 6), step(reach, lengths[:2].sum() - 5, lengths[:2].sum() + 5)
            for link, share in zip(LINKS, (first - second, second - third, third)):
                shares[name + link] = np.clip(share, 0, 1) * on
            shares["Hand"] = shares["Hand"] - first * on
        # A glove without finger tips.
        edge = np.array([FINGERS[name][1][0] - FINGERS[name][0][0] for name in chains]) * (1.05, .55, .55, .55, .55)
        glove = np.where(reach > 0, edge[digit] - reach, 6)
        glove = np.where(digit == 0, np.maximum(glove, (near - 1.2) * 4), glove)  # the palm beside the thumb stays covered
        if not self.wears["gloves"]:
            glove = np.full(len(u), -1.0)
        points = points + way * (step(glove, 0, 2.5) * 1.3)[:, None]
        knuckles = np.max([1 - np.hypot(u - k[0], (v - k[1]) * 1.05) / 6.2 for k in ((81, 23), (85, 7), (81, -10), (73, -24))], axis=0) * (w < 0) if self.wears["gloves"] else np.full(len(u), -1.0)
        zones = [("nail", warm(tone, 1.0, .80, .78), SKIN_SHADE, None), ("glove", glove_tone, DARK_SHADE, None), ("glove", tint(glove_tone, .35), DARK_SHADE, .9), ("knuckle", self.colour["piece_colour"], DARK_SHADE, None)]
        material = paint(f"{self.id} hands", tone, SKIN_SHADE, zones=zones, rim=0)
        for side, sign in (("left", 1), ("right", -1)):
            wrist, ahead, thumb, palm = self.frames[side]
            world = wrist + (points @ np.stack([ahead, thumb, palm])) * HAND
            self.put(f"{side} hand", world, faces if sign > 0 else faces[:, ::-1], material, {side + name: share for name, share in shares.items()}, glove_tone if self.wears["gloves"] else warm(tone, 1.0, .5, .42), nail=nail, glove=glove, knuckle=np.minimum(knuckles, .5))

    # --- coat ---

    def coat_solid(self, p):
        x, y, z = p
        q = (np.abs(x), y, z)
        shape = column(p, self.torso) - .0105 - .005 * step(1.12 - z, 0, .10)
        if self.build["bust"]:
            shape = melt(shape, ball(q, (.049, -.060, 1.170), (.055, .044, .052)) - .010, .05)
        shape = melt(shape, rod(q, (.026, .022, 1.322), (self.rest["leftUpperArm"].x - .013, .014, 1.290), .033, .040), .045)
        along, away = self.limb(p)
        thick = bend((0, .5, 1, 1.5, 2.1), (.049, .046, .044, .046, .052), along) * self.arm_size + self.wears["wide"] * step(along, .5, 1.9)
        angle = np.arctan2(y - .012, np.abs(x) - (self.rest["leftUpperArm"].x + .5 * UPPER * along))
        fold = .0036 * np.exp(-((along - 1.02) / .17) ** 2) + .0026 * np.exp(-((along - 1.66) / .13) ** 2) + .0010 * np.exp(-((along - .42) / .16) ** 2)
        ripple = (np.sin(along * 33 + 2.2 * np.sin(angle + along * 2.1)) + .4 * np.sin(along * 19 - 1.7 * np.sin(angle * 2 + 1))) * fold
        sleeve = np.where(np.abs(x) > .10, away - thick - ripple, away - thick)
        return melt(shape, sleeve, .040)

    WAIST = .985

    @property
    def arm_size(self):
        return (.5 + .5 * self.design["bulk"]) * (1.12 if self.design["body"] == "man" else .9 if self.design["body"] in ("girl", "boy") else 1)

    @staticmethod
    def opening(z):
        """How far from the middle the coat's front edge is."""
        return np.interp(z, (.95, 1.02, 1.10, 1.20, 1.27, 1.32), (.060, .052, .047, .046, .050, .058))

    def _coat(self):
        cloth, lining = self.colour["outfit_colour"], self.colour["piece_colour"]
        points, faces = skin(self.coat_solid, (-.47, -.17, .73), (.47, .17, 1.37), .0080, even=True)
        x, y, z = points.T
        along, away = self.limb((x, y, z))
        on_arm = (along > .30) & (away < .075 + self.wears["wide"]) & (np.abs(x) > .165)
        wears = self.wears
        v = np.interp(z, (1.16, 1.32), (0, .056)) if wears["collar"] == "cross" else np.zeros(len(z))
        front = np.where(y < .0, np.abs(x) - self.opening(z), 1) if wears["opens"] else np.where((y < 0) & (z > 1.16), np.abs(x) - v, 1) if wears["collar"] == "cross" else np.ones(len(z))
        neck = np.where(z > 1.27, np.hypot(x * .95, y - .017) - (.057 if wears["collar"] != "none" else .078) * (.5 + .5 * self.build["neck"]), 1)
        edge = np.where(on_arm, (wears["sleeve"] - along) * LOWER, np.minimum(np.minimum(front, neck), z - self.WAIST))
        points, faces, along, on_arm, edge, front = cut(points, faces, edge, along, on_arm.astype(float), edge, np.minimum(front, neck))
        outside = len(points)
        x, y, z = points.T
        seam_back = np.where((y > .02) & (on_arm < .5), x, -1)
        yoke = np.where((on_arm < .5) & (y > -.02), z - 1.225 - .10 * np.abs(x), -1)
        points, faces, _ = thicken(points, faces, .0035)
        inside = np.concatenate([np.full(outside, -1.0), .055 - edge])  # deeper inside nobody looks, and an armpit folds the cloth
        double = lambda one: np.tile(one, 2)
        self.coat_zones = [("inside", lining, HAIR_SHADE, None)]
        line_tone = tint(cloth, .30)
        middle = np.where((y < -.02) & (on_arm < .5) & (z > (1.02 if wears["collar"] == "stand" else 9)), x + .001, -1)  # a row of buttons follows this line
        band = np.full(len(x), -1.0) if wears["opens"] else .013 - front if wears["collar"] == "cross" else .009 - front
        material = paint(f"{self.id} coat", cloth, DARK_SHADE, zones=[("seam", line_tone, DARK_SHADE, .0016), ("yoke", line_tone, DARK_SHADE, .0016), ("middle", line_tone, DARK_SHADE, .0016), ("band", lining, HAIR_SHADE, None), *self.coat_zones], rim=.10)
        self.coat_paint = material
        self.put("coat", points, faces, material, self.weights(points), cloth, inset=.009, two_sided=True, inside=inside, seam=double(seam_back), yoke=double(yoke), middle=double(middle), band=double(band))
        self.metal_paint = paint(f"{self.id} metal", (.62, .52, .30, 1), (.55, .48, .50, 1), shine=1, rim=.2)
        if wears["cuffs"] == "turned":
            self._cuffs(cloth, lining)
        elif wears["cuffs"] == "band":
            self._bands(lining)
        if wears["collar"] == "lapel":
            self._collar(cloth, lining)
        elif wears["collar"] == "stand":
            self._stand_collar(cloth, lining)
        if wears["skirt"]:
            self._skirt(cloth, lining)
        else:
            self._hem_band(cloth)
        if self.design["outfit"] == "armour":
            self._plates(lining)

    def _band(self, name, levels, material, tone, closed=True, start=0.0):
        """A strip around the trunk. levels: (height, how far off the skin)."""
        a = np.linspace(start, 2 * np.pi - start, 98)[:-1] if closed else np.linspace(start, 2 * np.pi - start, 80)
        rows = np.stack([self.ring(z, a, g) for z, g in levels])
        rows = rows if self._faces_out(rows if closed else rows[:, 38:], np.array((0, .004, levels[0][0]))) else rows[:, ::-1]
        self.sheet(name, rows, .003, material, tone, closed=closed)

    def _hem_band(self, cloth):
        tone = tint(cloth, .66)
        self._band("hem band", ((1.040, .0125), (1.039, .0190), (1.015, .0205), (.984, .0190), (.982, .0110)), paint(f"{self.id} hem band", tone, DARK_SHADE, rim=.1), tone, closed=False, start=.44)

    def _bands(self, lining):
        """A narrow hem at the end of each sleeve."""
        a, along = np.linspace(0, 2 * np.pi, 41)[:-1], self.wears["sleeve"]
        size = float(bend((0, .5, 1, 1.5, 2.1), (.049, .046, .044, .046, .052), np.array([along]))[0]) * self.arm_size + self.wears["wide"] * float(step(np.array(along), .5, 1.9)) + .0015
        material = paint(f"{self.id} cuff", lining, HAIR_SHADE, rim=.1)
        for side in ("left", "right"):
            shoulder, elbow, wrist = (np.array(self.rest[f"{side}{n}"]) for n in ("UpperArm", "LowerArm", "Hand"))
            place = lambda t: shoulder + (elbow - shoulder) * t if t < 1 else elbow + (wrist - elbow) * (t - 1)
            way = unit(place(along) - place(along - .1))
            u = unit(np.cross((0, 1.0, 0), way))
            v = np.cross(way, u)
            rows = np.stack([place(along + t) + (np.cos(a)[:, None] * u + np.sin(a)[:, None] * v) * (size + g) for t, g in ((-.10, 0), (-.098, .003), (.0, .0036), (.004, .0))])
            bone = f"{side}LowerArm" if along > 1 else f"{side}UpperArm"
            self.sheet(f"{side} cuff", rows if self._faces_out(rows, place(along)) else rows[:, ::-1], .003, material, lining, {bone: 1.0}, closed=True)

    def _stand_collar(self, cloth, lining):
        """A low collar that stands around the neck, with a row of buttons below it."""
        a = np.linspace(.10, 2 * np.pi - .10, 60)
        tilt = lambda z: z + .16 * (-np.cos(a) * .040 + .018)
        rows = np.stack([self.ring(tilt(z), a, g) for z, g in ((1.322, .0230), (1.336, .0195), (1.354, .0165), (1.368, .0155), (1.369, .0125))][::-1])
        tone = tint(cloth, .80)
        rows = rows if self._faces_out(rows[:, 28:], np.array((0, .015, 1.33))) else rows[:, ::-1]
        edge = np.broadcast_to(np.array([1.0, 1.0, -1, -1, -1])[:, None], rows.shape[:2])
        self.sheet("stand collar", rows, .003, paint(f"{self.id} stand collar", tone, DARK_SHADE, zones=[("trim", lining, HAIR_SHADE, None)], rim=.1), tone, trim=edge)
        buttons = []
        for z in (1.275, 1.225, 1.175, 1.125, 1.075):
            at = self._out_to_cloth(np.array((0, -.02, z)), np.array((0, -1.0, 0)))
            buttons.append(self.disc(at, (0, -1.0, .1), .0062, .0030))
        points, faces = self.gather(buttons)
        self.put("buttons", points, faces, self.metal_paint, self.weights(points), (.3, .24, .12, 1))

    def _out_to_cloth(self, at, way):
        """The point where a ray leaves the coat."""
        for _ in range(60):
            at = at - way * np.clip(float(self.coat_solid(split(at[None]))[0]), -.02, .02)
        return at

    def _plates(self, trim):
        """Breastplate and pauldrons over the coat."""
        steel = tint(self.colour["outfit_colour"], 1.0)
        plate = tuple(min(1, .34 + .50 * c) for c in steel[:3]) + (1,)
        material = paint(f"{self.id} plate", plate, (.46, .48, .62, 1), zones=[("rim", trim, HAIR_SHADE, None)], shine=1, rim=.4)
        def solid(p):
            shape = column(p, self.torso) - .021 - .007 * np.exp(-((p[2] - 1.18) / .06) ** 2) * (p[1] < 0)
            return melt(shape, ball((np.abs(p[0]), p[1], p[2]), (.040, -.058, 1.172), (.062, .046, .056)) - .021, .08) if self.build["bust"] else shape
        points, faces = skin(solid, (-.28, -.22, 1.02), (.28, .22, 1.30), .0085, even=True)
        x, y, z = points.T
        arm = np.hypot(np.abs(x) - self.rest["leftUpperArm"].x - .004, z - 1.262) - .066
        edge = np.minimum(np.minimum(z - 1.055 - .05 * np.abs(x), 1.292 - z), np.minimum(arm, np.hypot(x, z - 1.335) - .070))
        points, faces, edge = cut(points, faces, edge, edge)
        points, faces, _ = thicken(points, faces, .005)
        self.put("breastplate", points, faces, material, {"chest": .9, "spine": .1}, plate, rim=np.tile(.0075 - edge, 2))
        for side, sign in (("left", 1), ("right", -1)):
            shoulder = np.array(self.rest[f"{side}UpperArm"])
            for n, (size, shift, drop) in enumerate(((.074, .010, .024), (.066, .030, -.018), (.058, .048, -.052))):
                centre = shoulder + np.array((sign * shift, 0, drop))
                solid = lambda p, c=centre, r=size: np.maximum(ball(p, c, (r, r * 1.04, r * .92)), -(p[2] - c[2] + r * .12))
                shape = skin(solid, centre - size * 1.2, centre + size * 1.2, size / 11)
                self.put(f"{side} pauldron {n}", shape[0], shape[1], material, {f"{side}UpperArm": .45 + .2 * n, "chest": .55 - .2 * n}, plate, rim=.006 - (shape[0][:, 2] - centre[2] + size * .12))

    def tube_frame(self, side):
        """Along the lower arm: a point on its middle and two directions across it."""
        elbow, wrist = np.array(self.rest[f"{side}LowerArm"]), np.array(self.rest[f"{side}Hand"])
        way = unit(wrist - elbow)
        u = unit(np.cross((0, 1.0, 0), way))
        return elbow, wrist, way, u, np.cross(way, u)

    def _cuffs(self, cloth, lining):
        a = np.linspace(0, 2 * np.pi, 41)[:-1]
        tone = tint(cloth, .72)
        material = paint(f"{self.id} cuff", tone, DARK_SHADE, zones=[("trim", lining, HAIR_SHADE, None), ("inside", lining, HAIR_SHADE, None)], rim=.1)
        metal = self.metal_paint
        for side, sign in (("left", 1), ("right", -1)):
            elbow, wrist, _, u, v = self.tube_frame(side)
            rows, trim = [], []
            for t, size, mark in ((1.62, .0520, -1), (1.622, .0570, -.2), (1.66, .0590, -1), (1.80, .0615, -1), (1.862, .0625, -.001), (1.876, .0618, .4), (1.878, .0560, -1)):
                rows.append(elbow + (wrist - elbow) * (t - 1) + (np.cos(a)[:, None] * u + np.sin(a)[:, None] * v) * size)
                trim.append(np.full(40, mark))
            rows = np.stack(rows)
            self.sheet(f"{side} cuff", rows if self._faces_out(rows, elbow + (wrist - elbow) * .75) else rows[:, ::-1], .0035, material, cloth, {f"{side}LowerArm": 1.0}, closed=True, trim=np.stack(trim))
            buttons = []
            for t in (1.70, 1.79):
                out = u if u[0] * sign > 0 else -u
                buttons.append(self.disc(elbow + (wrist - elbow) * (t - 1) + out * .0612, out, .0058, .0028))
            self.put(f"{side} buttons", *self.gather(buttons), metal, {f"{side}LowerArm": 1.0}, (.3, .24, .12, 1))

    @staticmethod
    def _faces_out(rows, middle):
        a, b, c = rows[0, 0], rows[0, 1], rows[2, 0]
        return np.cross(b - a, c - a) @ (a - middle) > 0

    @staticmethod
    def gather(shapes):
        points, faces, count = [], [], 0
        for p, f in shapes:
            points.append(p)
            faces += [tuple(int(i) + count for i in face) for face in f]
            count += len(p)
        return np.concatenate(points), faces

    @staticmethod
    def disc(centre, out, wide, tall, n=18):
        """A round button with a soft edge."""
        out = unit(np.asarray(out, float))
        u = unit(np.cross(out, (0, 0, 1.0) if abs(out[2]) < .9 else (1.0, 0, 0)))
        v = np.cross(out, u)
        a = np.linspace(0, 2 * np.pi, n, endpoint=False)
        around = np.cos(a)[:, None] * u + np.sin(a)[:, None] * v
        rows = [centre + around * wide * size + out * tall * up for size, up in ((1, -.6), (1, .5), (.86, 1), (.62, 1), (.55, .72))]
        faces = [(r * n + i, r * n + (i + 1) % n, (r + 1) * n + (i + 1) % n, (r + 1) * n + i) for r in range(4) for i in range(n)]
        faces += [tuple(range(4 * n, 5 * n)), tuple(reversed(range(n)))]
        points = np.concatenate(rows)
        a0, b0, c0 = points[faces[0][0]], points[faces[0][1]], points[faces[0][2]]
        if np.cross(b0 - a0, c0 - a0) @ (a0 - centre) < 0:
            faces = [tuple(reversed(f)) for f in faces]
        return points, faces

    def _collar(self, cloth, lining):
        """Collar and lapels as one folded band: from the middle of the back, over the shoulder, down to the chest."""
        keys = (0, .16, .32, .46, .60, .70, .84, 1)
        base = [(0, .078, 1.318), (.046, .064, 1.318), (.063, .024, 1.314), (.060, -.018, 1.300), (.053, -.052, 1.268), (.050, -.070, 1.230), (.048, -.088, 1.160), (.049, -.084, 1.070)]
        roll = [(0, .070, 1.366), (.044, .056, 1.365), (.060, .020, 1.358), (.057, -.024, 1.336), (.051, -.064, 1.288), (.047, -.086, 1.240), (.044, -.108, 1.165), (.046, -.100, 1.066)]
        outer = [(0, .118, 1.298), (.072, .100, 1.300), (.118, .036, 1.318), (.122, -.030, 1.296), (.128, -.060, 1.250), (.112, -.082, 1.188), (.082, -.104, 1.130), (.050, -.100, 1.062)]
        at = np.linspace(0, 1, 34)
        low, top, far = (bend(keys, rows, at) for rows in (base, roll, outer))
        rows, trim = [], []
        for t in (0, .5, .9, 1.0, 1.08, 1.3, 1.6, 1.9, 1.97, 2.0):
            if t <= 1:
                rows.append(low + (top - low) * t)
            else:
                f = t - 1
                arch = np.sin(f * np.pi) * .010
                rows.append(top + (far - top) * f + np.array((0, 0, 1.0)) * arch)
            trim.append(np.full(34, -1.0 if t < 1.9 else (t - 1.93) * 10))
        rows = np.stack(rows)
        # It lies on the coat and never goes into it.
        flat_rows = rows[3:].reshape(-1, 3)
        for _ in range(3):
            deep = .0075 - self.coat_solid(split(flat_rows))
            way = unit(slope(self.coat_solid, flat_rows, .001))
            flat_rows = flat_rows + way * np.clip(deep, 0, .03)[:, None]
        rows[3:] = flat_rows.reshape(rows[3:].shape)
        whole = np.concatenate([rows[:, :0:-1] * (-1, 1, 1), rows], 1)
        trim = np.stack(trim)
        trim = np.concatenate([trim[:, :0:-1], trim], 1)
        tone = tint(cloth, .72)
        material = paint(f"{self.id} collar", tone, DARK_SHADE, zones=[("trim", lining, HAIR_SHADE, None)], rim=.1)
        middle = whole.shape[1] // 2
        a, b, c = whole[6, middle], whole[6, middle + 1], whole[7, middle]
        if np.cross(b - a, c - a)[1] < 0:
            whole, trim = whole[:, ::-1], trim[:, ::-1]
        self.sheet("collar", whole, .004, material, cloth, trim=trim)

    CHAINS, STEPS, COLUMNS, ROWS = 28, 9, 109, 30

    def _skirt(self, cloth, lining):
        """The lower part of the coat hangs free and swings."""
        wears = self.wears
        long, flare = wears["skirt"], wears["flare"]
        start = .46 if wears["opens"] else -.13
        a = np.linspace(start, 2 * np.pi - start, self.COLUMNS)
        rows = []
        for f in np.linspace(0, 1, self.ROWS):
            over = 0 if wears["opens"] else .010 * step(a, 2 * np.pi - .5, 2 * np.pi) - .004 * step(-a, -.4, .1)
            grow = .0165 + over + .016 * f + .046 * flare * f ** 1.1 * (1 + .35 * np.abs(np.sin(a)))
            wave = .021 * f ** 1.1 * np.sin(a * 8 + .9 + .5 * np.sin(a * 2)) + .007 * f * np.sin(a * 15 + 1)
            ring = self.ring(1.000, a, .0165)
            hip = self.ring(max(.885, 1.0 - long * f), a, 0)
            ring = np.where(np.arange(3) == 2, 1.0 - long * f + .012 * f * np.cos(a)[:, None], np.maximum(np.abs(ring), np.abs(hip)) * np.sign(ring))
            ring[:, :2] += np.stack([np.sin(a), -np.cos(a)], 1) * (grow - .0165 + wave + .012 * step(np.array(f), .05, .4))[:, None]
            rows.append(ring)
        rows = np.stack(rows)
        columns = np.linspace(0, self.COLUMNS - 1, self.CHAINS).round().astype(int)
        few = rows[np.linspace(0, self.ROWS - 1, self.STEPS).round().astype(int)][:, columns].transpose(1, 0, 2) - np.array(self.rest["hips"])
        firm = np.tile((1, .95, .55, .34, .24, .18, .14, .11, .09), (self.CHAINS, 1))
        firm[[0, 1, -2, -1]] *= .8
        firm[:, 0] = 1
        strands = Strands(few, firm, heavy=.5, beside=[(n, n + gap) for gap in (1, 2, 4) for n in range(self.CHAINS - gap)], slow=.12)
        self.swings.append(strands)
        down, across = between(self.STEPS, self.ROWS), between(self.CHAINS, self.COLUMNS)
        smooth = self.spread(down, few, across)
        n, r = self.COLUMNS, self.ROWS
        i, j = np.meshgrid(np.arange(r - 1), np.arange(n - 1), indexing="ij")
        self.skirt_faces = np.stack([i * n + j, i * n + j + 1, (i + 1) * n + j + 1, (i + 1) * n + j], -1).reshape(-1, 4)
        a0, b0, c0 = rows[2, n // 2], rows[2, n // 2 + 1], rows[3, n // 2]
        if np.cross(b0 - a0, c0 - a0)[1] < 0:
            self.skirt_faces = self.skirt_faces[:, ::-1]
        f = np.repeat(np.linspace(0, 1, r), n)
        beside = np.tile(np.minimum(np.arange(n), np.arange(n)[::-1]), r) * .011
        hem = np.minimum((1 - f) * long, beside)
        seam = np.tile((np.arange(n) - n // 2) * .011, r)
        material = paint(f"{self.id} skirt", cloth, DARK_SHADE, zones=[("seam", tint(cloth, .30), DARK_SHADE, .0016), ("hem", tint(cloth, .72), DARK_SHADE, None), ("edge", lining, HAIR_SHADE, None)], rim=.08, lining=lining)
        thing = self.put("skirt", rows.reshape(-1, 3), self.skirt_faces, material, None, cloth, open_edge=True, inset=.009, hem=.034 - hem, edge=.0045 - hem, seam=seam)
        self.skirt = dict(thing=thing, strands=strands, down=down, across=across, detail=rows - np.array(self.rest["hips"]) - smooth)
        if wears["belt"] == "coat":
            self._coat_belt(cloth)
        elif wears["belt"] == "sash":
            tone = lining
            self._band("sash", ((1.046, .0135), (1.044, .0225), (1.010, .0250), (.976, .0235), (.973, .0150)), paint(f"{self.id} sash", tone, HAIR_SHADE, rim=.1), tone)
        else:
            tone = tint(cloth, .62) if wears["belt"] is None else (.115, .058, .036, 1)
            self._band("waistband", ((1.0130, .0170), (1.0125, .0225), (.995, .0240), (.977, .0225), (.976, .0160)), paint(f"{self.id} waistband", tone, DARK_SHADE, shine=.3 if wears["belt"] else 0, rim=.1), tone)

    def _coat_belt(self, cloth):
        a = np.linspace(.47, 2 * np.pi - .47, 80)
        rows = np.stack([self.ring(z, a, g) for z, g in ((1.0130, .0205), (1.0135, .0240), (1.000, .0250), (.986, .0255), (.9730, .0255), (.9725, .0215))])
        rows = rows if self._faces_out(rows[:, 38:], np.array((0, 0, .99))) else rows[:, ::-1]
        tone = tint(cloth, .55)
        self.sheet("coat belt", rows, .003, paint(f"{self.id} coat belt", tone, DARK_SHADE, rim=.1), tone)
        buttons = [self.disc(self.ring(np.array([.993]), np.array([angle]), .0262)[0], (math.sin(angle), -math.cos(angle), 0), .0085, .0035) for angle in (.62, 2 * math.pi - .62, math.pi - .38, math.pi + .38)]
        points, faces = self.gather(buttons)
        self.put("belt buttons", points, faces, self.metal_paint, self.weights(points), (.3, .24, .12, 1))

    # --- belt, bag and boots ---

    def _belt(self):
        if not self.wears["opens"]:
            return
        leather = (.115, .058, .036, 1)
        a = np.linspace(0, 2 * np.pi, 97)[:-1]
        rows = np.stack([self.ring(z, a, g) for z, g in ((.9890, .0030), (.9895, .0062), (.975, .0070), (.958, .0072), (.9545, .0062), (.9540, .0030))])
        rows = rows if self._faces_out(rows, np.array((0, 0, .97))) else rows[:, ::-1]
        material = paint(f"{self.id} leather", leather, DARK_SHADE, zones=[("stitch", tint(leather, 2.6), DARK_SHADE, None)], shine=.35, rim=.15)
        self.leather = material
        self.sheet("belt", rows, .003, material, leather, closed=True)
        middle = self.ring(np.array([.9715]), np.array([0.0]), .0095)[0]

        def frame(p):
            x, y, z = p[0] - middle[0], p[1] - middle[1], p[2] - middle[2]
            box = lambda a, b: np.maximum(np.maximum(np.abs(x) - a, np.abs(z) - b), np.abs(y) - .0045)
            hole = np.maximum(np.maximum(np.abs(x) - .0165, np.abs(z) - .0120), np.abs(y) - .02)
            pin = np.maximum(np.maximum(np.abs(x - .004) - .015, np.abs(z) - .0022), np.abs(y + .002) - .004)
            return np.minimum(np.maximum(box(.0235, .0190), -hole), pin)
        points, faces = skin(frame, middle - (.028, .010, .024), middle + (.028, .010, .024), .0016, settle=1)
        self.put("buckle", points, faces, self.metal_paint, self.weights(points), (.3, .24, .12, 1))
        if self.wears["belt"] == "coat":
            self._bag(leather)

    def _bag(self, leather):
        """A courier's pouch that hangs on the belt of the coat."""
        turn = 1.32
        out = np.array((math.sin(turn), -math.cos(turn), 0))
        side = np.array((math.cos(turn), math.sin(turn), 0))
        middle = self.ring(np.array([.955]), np.array([turn]), .046)[0]

        def local(p):
            q = [p[i] - middle[i] for i in range(3)]
            return q[0] * side[0] + q[1] * side[1], q[0] * out[0] + q[1] * out[1], q[2]

        def rounded(a, b, c, wide, deep, tall, soft):
            x, y, z = np.abs(a) - wide + soft, np.abs(b) - deep + soft, np.abs(c) - tall + soft
            return np.sqrt(np.maximum(x, 0) ** 2 + np.maximum(y, 0) ** 2 + np.maximum(z, 0) ** 2) + np.minimum(np.maximum(np.maximum(x, y), z), 0) - soft

        def solid(p):
            a, b, c = local(p)
            body = rounded(a, b, c, .038, .0165, .046, .010)
            flap = rounded(a, b - .002, c - .022, .0410, .0185, .028, .010)
            tip = rounded(a, b - .0095, c + .004, .015, .0115, .022, .008)
            return np.minimum(np.minimum(body, flap), tip)
        reach = np.array((.065, .065, .058))
        points, faces = skin(solid, middle - reach, middle + reach, .0030)
        a, b, c = local(split(points))
        cloth = tint(self.colour["piece_colour"], .80)
        material = paint(f"{self.id} bag", tint(leather, 1.35), DARK_SHADE, zones=[("strap", cloth, HAIR_SHADE, None)], shine=.3, rim=.15)
        self.put("bag", points, faces, material, {"hips": .5, "spine": .5}, leather, strap=np.where(b > .005, .0060 - np.abs(a), -1))
        clasp = [self.disc(middle + out * .0222 + np.array((0, 0, -.012)), out, .0068, .0034)]
        self.put("clasp", *self.gather(clasp), self.metal_paint, {"hips": .5, "spine": .5}, (.3, .24, .12, 1))

    def _boots(self):
        leather, sole_tone = (.125, .062, .040, 1), (.36, .27, .20, 1)
        high = self.wears["shoes"] == "high"
        top = .330 if high else .118
        if not high:
            leather = tint(self.colour["trouser_colour"], .8) if self.design["outfit"] in ("jacket", "kurta") else (.16, .10, .07, 1)

        def shaft(p):
            _, y, z = p
            fold = .0026 * np.exp(-((z - .135) / .035) ** 2) * np.sin(z * 260 + 7 * y / .04) + .0016 * np.exp(-((z - .215) / .03) ** 2) * np.sin(z * 210 + 2)
            leg = column(p, LEG) - .0062 - .003 * step(z, .20, .33) - fold
            foot = melt(ball(p, (.086, .030, .056), (.0335, .040, .048)), rod(p, (.086, .014, .108), (.090, -.062, .050), .036, .031), .03)
            foot = melt(foot, ball(p, (.0922, -.098, .038), (.0405, .068, .031)), .035)
            whole = melt(leg, foot, .04)
            return np.maximum(whole, .016 - z)

        def sole(p):
            x, y, z = p
            middle = np.interp(y, (-.17, -.09, 0, .08), (.0915, .0935, .0880, .0860))
            wide = np.interp(y, (-.172, -.160, -.130, -.090, -.040, .000, .040, .062, .074), (.004, .022, .0365, .0425, .0360, .0325, .0350, .0290, .004))
            edge = np.maximum(np.abs(x - middle) - wide, np.maximum(-.172 - y, y - .074)) * .8
            slab = np.maximum(edge, np.maximum(z - .021 - .011 * step(y, -.02, .03), -z))
            arch = np.maximum(np.maximum(-.040 - y, y - .006), z - .014)
            tread = np.maximum(np.abs(((y + .2) % .021) - .0105) - .0028, z - .0045)
            return np.maximum(np.maximum(slab, -arch), -tread)
        points, faces = skin(shaft, (.030, -.185, .015), (.155, .095, top + .02), .0058)
        points, faces = cut(points, faces, top + (.012 if high else -.020) * np.cos((points[:, 1] + .01) * 30) - points[:, 2])
        x, y, z = points.T
        toe = -.112 - y + .4 * (z - .04)
        heel = y - .034 - .2 * (z - .05)
        back = np.where(y > .02, x - .086, -1)
        points, faces, _ = thicken(points, faces, .003)
        twice = lambda one: np.tile(one, 2)
        inside = np.repeat((-1.0, 1.0), len(x))
        zones = [("toe", tint(leather, .62), DARK_SHADE, None), ("toe", tint(leather, .25), DARK_SHADE, .0015), ("heel", tint(leather, .62), DARK_SHADE, None), ("heel", tint(leather, .25), DARK_SHADE, .0015),
                 ("back", tint(leather, .25), DARK_SHADE, .0015), ("inside", tint(leather, .35), DARK_SHADE, None)]
        material = paint(f"{self.id} boots", leather, DARK_SHADE, zones=zones, shine=.5, rim=.18)
        base, base_faces = skin(sole, (.035, -.178, -.004), (.146, .080, .045), .0030, settle=1)
        rubber = paint(f"{self.id} sole", sole_tone, DARK_SHADE, rim=.1)
        band = self._boot_bands(shaft, leather) if high else []
        for side, sign in (("left", 1), ("right", -1)):
            turn = (lambda f: f) if sign > 0 else (lambda f: [tuple(reversed(one)) for one in np.asarray(f, object).tolist()] if not isinstance(f, np.ndarray) else f[:, ::-1])
            flip = np.array((sign, 1, 1))
            here = points * flip
            self.put(f"{side} boot", here, turn(faces), material, self.weights(here), leather, inset=.006, two_sided=True, inside=inside, toe=twice(np.where(z < .10, toe, -1)), heel=twice(np.where(z < .115, heel, -1)), back=twice(np.where(z > .10, back, -1)))
            here = base * flip
            toes = step(-.078 - here[:, 1], -.020, .020)
            self.put(f"{side} sole", here, turn(base_faces), rubber, {f"{side}Foot": 1 - toes, f"{side}Toes": toes}, (.10, .07, .05, 1))
            for name, (p, f), paint_it, tone in band:
                here = p * flip
                self.put(f"{side} {name}", here, turn(f), paint_it, self.weights(here), tone)

    def _boot_bands(self, shaft, leather):
        """The folded top, two straps with buckles, and laces, all laid on the boot itself."""
        def around(z, lift, n=48, slope=0.0):
            a = np.linspace(0, 2 * np.pi, n, endpoint=False)
            way = np.stack([np.sin(a), -np.cos(a), np.zeros(n)], 1)
            cx, cy = (float(np.asarray(one)) for one in LEG(z)[:2])
            low, high = np.zeros(n), np.full(n, .12)
            middle = np.array((cx, cy, z)) + np.array((0, 0, 1.0)) * (slope * np.cos(a))[:, None]
            for _ in range(24):
                half = (low + high) / 2
                deep = shaft(split(middle + way * half[:, None])) < 0
                low, high = np.where(deep, half, low), np.where(deep, high, half)
            return middle + way * (low + lift)[:, None]

        def ring(levels):
            rows = np.stack([around(*level) for level in levels])
            r, n = rows.shape[:2]
            i, j = np.meshgrid(np.arange(r - 1), np.arange(n), indexing="ij")
            k = (j + 1) % n
            faces = np.stack([i * n + j, i * n + k, (i + 1) * n + k, (i + 1) * n + j], -1).reshape(-1, 4)
            if not self._faces_out(rows, np.array((*(float(np.asarray(one)) for one in LEG(levels[0][0])[:2]), levels[0][0]))):
                faces = faces[:, ::-1]
            points, faces, _ = thicken(rows.reshape(-1, 3), faces, .003)
            return points, faces
        piece = self.colour["piece_colour"]
        cuff = ring([(.336, .001), (.338, .005), (.332, .0075), (.308, .0088), (.299, .0086), (.2975, .005)])
        straps = [ring([(z + .0095, .001, 48, .010), (z + .0090, .0045, 48, .010), (z - .0090, .0048, 48, .010), (z - .0095, .001, 48, .010)]) for z in (.232, .118)]
        bits = []
        for z in (.232, .118):
            spot = around(z, .0062, 48, .010)[9]
            middle = np.array([float(np.asarray(LEG(z)[0])), float(np.asarray(LEG(z)[1])), spot[2]])
            bits.append(self.disc(spot, spot - middle, .0095, .0035, 14))
        laces = []
        heights = np.linspace(.148, .272, 6)
        for low, high in zip(heights[:-1], heights[1:]):
            for flip in (1, -1):
                path = []
                for f in np.linspace(0, 1, 7):
                    z, side = low + (high - low) * f, (f * 2 - 1) * flip * .30
                    line_points = around(z, .0030, 96)
                    a = np.linspace(0, 2 * np.pi, 96, endpoint=False)
                    path.append([np.interp(side % (2 * np.pi), np.append(a, 2 * np.pi), np.append(line_points[:, k], line_points[0, k])) for k in range(3)])
                path = np.array(path)
                out = unit(path - np.array([[float(np.asarray(LEG(z)[0])), float(np.asarray(LEG(z)[1])), z] for z in path[:, 2]]))
                shape = lock(path, np.full(7, .0026), np.full(7, .0020), out, 8)
                laces.append((shape.reshape(-1, 3), lock_faces(1, 7, 8)))
        dark = tint(leather, .45)
        return [("boot top", cuff, paint(f"{self.id} boot top", tint(leather, 1.7), DARK_SHADE, shine=.2, rim=.15), leather),
                ("straps", self.gather(straps), paint(f"{self.id} straps", dark, DARK_SHADE, shine=.4, rim=.15), dark),
                ("boot buckles", self.gather(bits), self.metal_paint, (.3, .24, .12, 1)), ("laces", self.gather(laces), paint(f"{self.id} laces", piece, HAIR_SHADE), tint(piece, .4))]

    # --- elves, demons, angels ---

    def _extras(self):
        """Animal ears, horns, wings and a tail, for people who are not quite human."""
        d, own = self.design, dict(self.tones)
        if d["ears"] == "elf":
            self.tones = {**own, "main": self.colour["skin_colour"]}
        self._animal_ears()
        self.tones = own
        self._horns()
        if d["wings"] != "none":
            colours = {name: linear(value) for name, value in d["colours"].items()}
            self.tones = {**own, "main": colours["second"], "second": colours["second"], "mark": colours["mark"]}
            self._wing_parts()
            self.tones = own
        if d["tail"] != "none":
            self._person_tail()

    def _person_tail(self):
        """One long lock that hangs from the hips and swings."""
        kind, long = self.design["tail"], .72 * self.design["tail_length"]
        thick = {"bushy": .078, "thick": .050, "horse": .050, "short": .034, "feathers": .055}.get(kind, .017)
        long *= .22 if kind == "short" else 1
        t = np.linspace(0, 1, 16)
        root = np.array((0, .060, .965))
        path = bend((0, .25, .6, 1), np.array([root, root + (0, .17, -.10), root + (0, .33, -.36), root + (0, .50, -.40)]) if kind != "short" else np.array([root, root + (0, .05, .0), root + (0, .10, .03), root + (0, .14, .08)]), t)
        path = root + (path - root) * (long / .72 if kind != "short" else 1)
        shape = {"bushy": (.35, .8, 1.0, .75, .02), "horse": (.5, 1, .9, .6, .02), "thick": (1, .8, .55, .3, .04), "tufted": (.8, .7, .6, 1.9, .05), "stinger": (.9, .8, .6, 1.8, .03)}.get(kind, (1, .9, .8, .7, .25))
        half = thick * bend((0, .25, .55, .85, 1), shape, t)
        tone = self.tones["main"]
        self._swing("tail", [path], half[None], half[None], np.tile((1.0, 0, 0), (1, 16, 1)), "hips", self.matt("tail", tone, HAIR_SHADE, rim=.1), tone, firm=(1, .98, .86, .70, .56, .44, .36, .30), solids=lambda: (), across=18, sharp=1.0)

    def leg_solids(self):
        """What the coat must not enter: hips, thighs and shins."""
        s = self.scale
        at = lambda role, offset=(0, 0, 0): np.array(self.point(role, offset))
        yield at("hips", (.055, 0, -.045)), at("hips", (-.055, 0, -.045)), .108 * s, .108 * s
        for side in ("left", "right"):
            yield at(f"{side}UpperLeg"), at(f"{side}LowerLeg"), .102 * s, .074 * s
            yield at(f"{side}LowerLeg"), at(f"{side}Foot"), .068 * s, .058 * s

    # --- every new pose ---

    def express(self, face):
        want = (face["face"], face["strength"], dict(face["mouth"]), face["blink"], face["look"], face.get("gap", 0))
        if want != self.drawn:  # most frames only repeat the face
            move_points(self.drawing, np.concatenate([self._lay(points, layer) for _, points, layer in self._draw(face)]))
            self.drawn = want
