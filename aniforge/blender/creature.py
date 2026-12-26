"""Builds any creature from a design: one smooth skin around its skeleton, drawn eyes, horns, manes, wings, claws.

anatomy.py says where the joints are. beasts.py and moves.py say how it moves. Machines are built in machine.py instead of a skin.
A design is plain data, checked by aniforge/shared/design.py. Nothing in it is ever run.
"""

import math
import random

import bpy
import numpy as np
from mathutils import Quaternion, Vector
from mathutils.bvhtree import BVHTree

import beasts
import look
from anatomy import Frame, unit
from features import HORN_SHADE, SHADES, Features
from machine import Plates
from paint import DARK_SHADE, HAIR_SHADE, _paint, warm
from look import flat, glow, linear, mesh_object, move_points, tint
from people import FACES, FORWARD, LEFT, UP, Body, framed, reach, toward, turned
from sculpt import Strands, Table, ball, bend, column, cut, facing, lock, lock_faces, melt, oval, rod, skin, split, step, thicken

def barrel(p, rows, soft=.03):
    """A solid along a line of round cuts. rows: (middle, half width, half height). The line stays in the middle plane."""
    x, y, z = p
    out = None
    for (a, wa, ha), (b, wb, hb) in zip(rows, rows[1:]):
        way = np.asarray(b, float) - a
        t = np.clip(((y - a[1]) * way[1] + (z - a[2]) * way[2]) / (way @ way), 0, 1)
        wide, tall = wa + (wb - wa) * t, ha + (hb - ha) * t
        off = np.hypot(y - a[1] - t * way[1], z - a[2] - t * way[2])  # a ball at every joint, so bends stay round
        one = oval(x - a[0], off, wide, tall)
        out = one if out is None else melt(out, one, soft)
    return out


def texture(nodes, kind, vector, feature=None, output=0, **values):
    """A pattern in space."""
    node = nodes.add(kind)
    if feature:
        node.feature = feature
    nodes.set(node.inputs["Vector"], vector)
    for name, value in values.items():
        node.inputs[name].default_value = value
    return node.outputs[output]


class Creature(Features, Plates, Body):
    CELL = .0118

    def __init__(self, character, collection):
        self.design = d = character["source"]["design"]
        self.id, self.where = character["id"], collection
        self.stance, self.manner, self.cover = d["stance"], d["manner"], d["covering"]
        self.random = random.Random(repr(sorted((k, str(v)) for k, v in d.items())))
        self.frame = f = Frame(d)
        self.upright = self.stance == "upright"
        self.metal = self.cover in ("metal", "stone")  # built from separate pieces
        self.large = f.thick * 8 if self.stance == "serpent" else f.long  # the measure for spikes, fins and manes
        if not self.upright:
            self.moves = beasts.REPERTOIRES[self.stance]
        self.swinging, self.pose, self.drawn = [], None, None
        self.tones = {name: tuple(.012 + .988 * c for c in linear(value)[:3]) + (1,) for name, value in d["colours"].items()}  # never quite black, or shade and lines would vanish
        self._ear_joints()
        self.rest = {name: Vector(at) for name, at in f.joints.items()}
        names = sorted(self.rest, key=self._depth)
        armature = self.armature_for({name: self.rest[name] for name in names}, dict(f.parents))
        if self.upright:
            super().__init__(armature, {name: name for name in names}, f.joints)
        else:
            self.leg = f.leg
            self.bind(armature, {name: name for name in names})
        tall = max(float(f.skull[2] + f.face["h"] * 1.2), f.size)
        self.scale = d["size"] / (f.size if self.stance == "four_legs" else f.long if self.stance in ("serpent", "swimmer") else tall)
        armature.scale = (self.scale,) * 3
        self.outlined = []
        self._build()
        self._measure(tall)

    def _depth(self, name):
        parents = self.frame.parents
        return 1 + self._depth(parents[name]) if name in parents else 0

    def _build(self):
        self._skins()
        self._eyes()
        self._mouth()
        self._animal_ears()
        self._horns()
        self._feet()
        self._back()
        self._mane()
        self._tail_end()
        self._wing_parts()
        self._wear()

    def _measure(self, tall):
        """What cameras and fights need to know about the size of this body."""
        f = self.frame
        points = np.array(list(f.joints.values()))
        low, high = points.min(0), points.max(0)
        self.height = float(max(tall, high[2] + .05)) * self.scale
        tail = float(high[1]) if self.stance != "serpent" else float(high[1]) * .6
        self.span = float(max(tail - low[1] + f.face["d"] + f.face["long"], .6)) * self.scale
        self.front = float(-(f.skull[1] - f.face["d"] - f.face["long"]) - .12) * self.scale  # how far the face is ahead of its own place
        self.room = max(0.0, self.height / 1.75 - 1) * .8 + max(0.0, (self.span - 1.4) * .22)
        self.face_size = max(.55, float(f.face["h"] + .6 * f.face["d"] + .5 * f.face["long"]) / .155 * self.scale)

    # --- the solid ---

    def _solids(self):
        """Every part of the body as a function of place. They are melted together, and each knows its bones."""
        f, d = self.frame, self.design
        parts = []
        if f.trunk:
            rows = [(y, 0, z, w, down, up) for y, z, w, up, down in f.trunk]
            table = Table(*rows)
            parts.append(("trunk", lambda p: column((p[0], p[2], p[1]), table), .05))
        elif hasattr(f, "barrel"):
            parts.append(("trunk", lambda p: barrel(p, f.barrel), .05))
        for chain in f.chains:
            if chain.name.startswith("right"):
                continue
            rods = list(zip(chain.spots, chain.spots[1:], chain.thick, chain.thick[1:]))
            if chain.part == "neck":
                thin = {"horse": .66, "deer": .72, "dragon": .84}.get(f.face["like"], .94) if self.stance == "four_legs" else 1
                rows = [(spot, thick * thin, thick) for spot, thick in zip(chain.spots, chain.thick)]
                if self.stance == "four_legs":
                    rows = [(np.asarray(rows[0][0]) + (0, .10, -.05), rows[0][1] * 1.05, rows[0][2] * 1.08), *rows]
                parts.append(("neck", lambda p, rows=rows: barrel(p, rows), .07 if f.stance != "serpent" else .03))
            else:
                soft = {"arm": .055, "leg": .065, "tail": .05, "body": .03}[chain.part]
                if self.upright:
                    soft *= .7

                def solid(p, rods=rods):
                    out = None
                    for a, b, r, s in rods:
                        one = rod(p, a, b, r, s)
                        out = one if out is None else melt(out, one, .02)
                    return out
                parts.append((chain.part, solid, soft))
        if self.stance in ("four_legs", "bird") and d["feet"] != "hooves":
            parts.append(("feet", self._paw_solid, .02))
        if self.upright:
            parts.append(("hands", self._hand_solid, .022))
            if d["feet"] != "hooves":
                parts.append(("feet", self._sole_solid, .03))
        parts.append(("head", self._head_solid, .045 if not self.upright else .03))
        return parts

    def _paw_solid(self, p):
        f = self.frame
        out = None
        spots = [("leftPaw", 1.0), ("leftToes", .92)] if self.stance == "four_legs" else [("leftFoot", .5)]
        for name, size in spots:
            x, y, _ = f.joints[name]
            r = f.foot * size
            if self.stance == "bird":
                y0, one = y, None
                for turn in (-34, 0, 34, 180):  # three toes ahead, one behind
                    a = math.radians(turn)
                    far = r * (3.0 if turn != 180 else 2.0)
                    toe = rod(p, (x, y0, r * .55), (x + math.sin(a) * far, y0 - math.cos(a) * far, r * .38), r * .50, r * .34)
                    one = toe if one is None else melt(one, toe, .008)
            elif self.design["like"] == "elephant":
                one = np.maximum(rod(p, (x, y, r * 1.3), (x, y - .1 * r, r * .30), r * .94, r * 1.08), .004 - p[2])
            else:
                y = y + (.25 * r if name == "leftToes" else 0)
                one = ball(p, (x, y, r * .60), (r * .98, r * 1.22, r * .64))
                for side in (-.62, -.21, .21, .62):
                    one = melt(one, ball(p, (x + side * r, y - r * (1.12 - .35 * abs(side)), r * .40), (r * .33, r * .42, r * .42)), r * .16)
            out = one if out is None else np.minimum(out, one)
        return out

    def _sole_solid(self, p):
        f = self.frame
        x, y, _ = f.joints["leftFoot"]
        r = f.foot
        one = melt(ball(p, (x, y + .012, r * .8), (r * .72, r * 1.0, r * .85)), rod(p, (x, y - .01, r * .9), (x * 1.03, y - r * 1.9, r * .55), r * .72, r * .62), .03)
        if self.design["feet"] == "claws":
            for side in (-.60, 0, .60):
                one = melt(one, ball(p, (x * 1.03 + side * r, y - r * 2.45, r * .40), (r * .34, r * .62, r * .38)), r * .2)
        else:
            one = melt(one, ball(p, (x * 1.03, y - r * 2.1, r * .50), (r * .82, r * .95, r * .50)), .02)
        return one

    def _fingers(self):
        """Three fingers and a thumb, half closed. (root, middle, tip) of each on the left hand."""
        f = self.frame
        wrist, elbow = f.joints["leftHand"], f.joints["leftLowerArm"]
        way = unit(wrist - elbow)
        thumb = unit(np.array((0, -1.0, 0)) - way * -way[1])
        palm = np.cross(way, thumb)
        r = .036 * f.limb ** .8
        out = []
        for side, long in ((-.85, .86), (0, 1.0), (.85, .92)):
            root = wrist + way * r * 2.3 + thumb * side * r * .95
            knee = root + way * r * 1.35 * long + palm * r * .42
            out.append((root, knee, knee + way * r * .75 * long + palm * r * .95))
        root = wrist + way * r * .8 + thumb * r * 1.0
        out.append((root, root + way * r * 1.0 + thumb * r * .85 + palm * r * .3, root + way * r * 1.9 + thumb * r * .85 + palm * r * .8))
        return wrist, way, thumb, palm, r, out

    def _hand_solid(self, p):
        wrist, way, thumb, _, r, fingers = self._fingers()
        out = rod(p, wrist, wrist + way * r * 1.9, r * .95, r * 1.08)
        out = melt(out, rod(p, wrist + way * r * 1.7 - thumb * r * .7, wrist + way * r * 1.7 + thumb * r * .7, r * .62), r * .5)
        for a, b, c in fingers:
            one = melt(rod(p, a, b, r * .47, r * .42), rod(p, b, c, r * .42, r * .33), r * .1)
            out = melt(out, one, r * .28)
        return out

    def _head_solid(self, p):
        """Skull, muzzle, cheeks, brows and a bulge for each eye, in the head's own space."""
        f, m = self.frame, self.frame.face
        q = [sum((p[k] - f.skull[k]) * f.look[k, axis] for k in range(3)) for axis in range(3)]
        q[0] = np.abs(q[0])
        w, d, h = m["w"], m["d"], m["h"]
        like = m["like"]
        if self.metal:
            turn, _, size, _ = m["eye"]
            return melt(self._machine_head(q), ball(q, self._eye_spot() - np.array((math.sin(turn), -math.cos(turn), 0)) * size * .5, (size * .95,) * 3), .006)
        out = ball(q, (0, 0, 0), (w, d, h))
        if like == "human":
            out = melt(out, ball(q, (0, -.22 * d, -.52 * h), (w * .74, d * .70, h * .62)), .04)
        if m["nose"][0] != "beak":
            long, (bw, bh), (tw, th) = m["long"], m["base"], m["tip"]
            start, low = m["start"], -.26 * h
            at = np.array([start - .5 * d, start, start + long * .45, start + long * .85, start + long])
            wide = np.array([bw * 1.25, bw, bw * .52 + tw * .48, tw * 1.05, tw * .72])
            tall = np.array([bh * 1.2, bh, bh * .5 + th * .5, th * 1.04, th * .70])
            drop = low - m["drop"] * np.array([0, .05, .4, .85, 1])
            snout = Table(*zip(at, np.zeros(5), drop, wide, tall, tall))
            out = melt(out, column((q[0], q[2], -q[1]), snout), .040 * min(1.4, h / .09))
            if like in ("lizard", "dragon", "snake", "bull", "horse") and m["nose"][0] == "nostrils":
                out = melt(out, ball(q, (tw * .52, -(start + long * .90), low - m["drop"] * .8 + th * .62), (tw * .42, tw * .55, th * .40)), .014)
        out = melt(out, ball(q, (w * .60, -d * .42, -h * .36), (m["cheek"],) * 3), .03)
        turn, _, size, _ = m["eye"]
        at = self._eye_spot()
        if like in ("dragon", "lizard", "eagle", "snake", "shark"):  # a hard brow
            side = np.array((math.cos(turn), math.sin(turn), 0))
            out = melt(out, rod(q, at + side * size * -1.0 + (0, 0, size * .95), at + side * size * 1.25 + (0, 0, size * 1.30), min(size * .34, .010), min(size * .22, .007)), .014)
        out = melt(out, ball(q, at - np.array((math.sin(turn), -math.cos(turn), 0)) * size * .42, (size * 1.02,) * 3), .016)
        return out

    def _eye_spot(self):
        """Where the left eye sits, in the head's own space: on the skull, in the direction of its angle."""
        m = self.frame.face
        turn, up, _, _ = m["eye"]
        k = math.sqrt(max(.05, 1 - (up / m["h"]) ** 2))
        far = 1 / math.sqrt((math.sin(turn) / m["w"]) ** 2 + (math.cos(turn) / m["d"]) ** 2) * k
        return np.array((math.sin(turn) * far, -math.cos(turn) * far, up))

    def solid(self, p, parts=None):
        q = (np.abs(p[0]), p[1], p[2])
        out = None
        for _, part, soft in parts or self.parts:
            one = part(q)
            out = one if out is None else melt(out, one, soft)
        return out

    def _lift(self, points):
        """The height of the middle line of the trunk above or below each point, and the depth there."""
        f = self.frame
        if f.trunk:
            rows = np.array(sorted(f.trunk))
            return tuple(np.interp(points[:, 1], rows[:, 0], rows[:, n]) for n in (1, 4, 3))
        rows = f.barrel if hasattr(f, "barrel") else [(spot, w, w) for spot, w in zip(f.spots, f.width)]
        at = np.array([r[0] for r in rows])
        order = np.argsort(at[:, 1])
        mid = np.interp(points[:, 1], at[order, 1], at[order, 2])
        deep = np.interp(points[:, 1], at[order, 1], np.array([r[2] for r in rows])[order])
        return mid, deep, deep

    # --- skins ---

    def _skins(self):
        """The body and the finer head are cut from the same solid, so nobody sees where one ends. The lower jaw is a part of its own."""
        f, m = self.frame, self.frame.face
        self.parts = self._solids()
        self.flesh = list(self.parts)
        if self.metal:
            self.parts = [one for one in self.parts if one[0] in ("head",)]
        points = np.concatenate([chain.spots for chain in f.chains] + ([np.array([(0, r[0], r[1]) for r in f.trunk])] if f.trunk else [np.array([r[0] for r in f.barrel])] if hasattr(f, "barrel") else []))
        thick = max(max(chain.thick.max() for chain in f.chains), max((max(r[2:]) for r in f.trunk), default=0) if f.trunk else 0, max((max(r[1:]) for r in f.barrel), default=0) if hasattr(f, "barrel") else 0)
        low, high = points.min(0) - thick - .05, points.max(0) + thick + .05
        low[2] = max(low[2], -.02)
        cell = self.CELL * max(.72, min(1.5, (np.prod(np.maximum(high - low, .4)) / 1.6) ** (1 / 3)))
        fine = max(.0042, min(cell * .62, m["h"] * .062))
        self.fine = fine
        out = -f.look[:, 1]  # where the face looks
        nape = np.asarray(f.joints["head"], float)
        back = float((nape - f.skull) @ out)
        edge = back + .02 * (1 if m["nose"][0] == "beak" else 1)

        reach_out = max(m["w"], m["d"] + m["long"], m["h"]) + .06

        def ahead(points):
            """Above 0 in the head: before the nape, and not farther away than the nose."""
            if self.metal:  # a helmet is closed at the back
                return np.full(len(points), 1.0)
            before = (points - f.skull) @ out - edge
            if self.upright or self.stance == "floating":  # the head sits on top, so it also begins above the neck
                chin = f.skull[2] - m["h"] * 1.05 - m["drop"] - .02
                before = np.maximum(np.minimum(before - f.nape[1] * .9, points[:, 2] - chin), points[:, 2] - nape[2] - .012)
            return np.minimum(before, reach_out * 1.02 - np.linalg.norm(points - f.skull, axis=1))
        if self.metal:
            self._machine()
        else:
            points, faces = skin(self.solid, low, high, cell, even=True)
            points, faces = cut(points, faces, .012 - ahead(points))
            self._put_skin("body", points, faces, ahead)
        low, high = f.skull - reach_out, f.skull + reach_out
        low[0], high[0] = -m["w"] - .05, m["w"] + .05
        mouth, corner = m["mouth"][0], m["corner"]
        has_mouth = m["nose"][0] != "beak"

        def below(q):
            """Above 0 in the lower jaw. The line of the mouth rises a little towards its corner."""
            line_ = mouth - m["drop"] * np.clip((-q[1] - m["start"]) / max(m["long"], .01), 0, 1) * .8 + .010 * np.clip((q[1] + m["start"]) / .05, 0, 1)
            return line_ - q[2]

        def local(p):
            return [sum((p[k] - f.skull[k]) * f.look[k, axis] for k in range(3)) for axis in range(3)]

        def upper(p):
            q = local(p)
            return np.maximum(self.solid(p), np.minimum(below(q), corner - q[1])) if has_mouth else self.solid(p)

        def lower(p):
            q = local(p)
            return np.maximum(np.maximum(self.solid(p), -below(q)), q[1] - corner - .012)
        points, faces = skin(upper, low, high, fine, even=True)
        points, faces = cut(points, faces, ahead(points))
        self._put_skin("face", points, faces, ahead, below)
        self.surface = BVHTree.FromPolygons(points.tolist(), np.asarray(faces).tolist())
        if has_mouth:
            points, faces = skin(lower, low, high, fine, even=True)
            if len(points):
                self._put_skin("jaw", points, faces, ahead, below, jaw=True)
        else:
            self._beak()

    def _put_skin(self, name, points, faces, ahead, below=None, jaw=False):
        f, m, d = self.frame, self.frame.face, self.design
        solid_way = unit(self._slope(points))
        q = f.into(points)
        marks = self._marks(points, solid_way, q)
        if below is not None:
            # Inside the mouth: flat surfaces that look at each other.
            flat_ = np.abs(below(q.T)) < self.fine * .8
            level = (np.abs(facing(points, faces) @ f.look[:, 2]) > .75) & (q[:, 1] < m["corner"] + .004)
            inside = flat_ & level & (np.asarray(self.solid(split(points))) < -self.fine * 1.6)
            marks["gum"] = np.where(inside, 1.0, -1.0)
            # Behind the corner of the mouth jaw and cheek are one skin, so there is no line.
            fade = step(m["corner"] - .004 - q[:, 1], -.010, .030) if jaw else np.ones(len(points))
            line_on = np.minimum(step(ahead(points), .002, .03), fade)
        else:
            line_on = 1 - step(ahead(points), -.03, -.002)
        weights = {"jaw": 1.0} if jaw else self.weights(points, faces)
        if jaw:
            back = step(q[:, 1] - m["corner"], -.03, .012)
            weights = {"jaw": 1 - back, "head": back}
        thing = mesh_object(f"{self.id} {name}", points, faces, self._hide(), attributes=marks, where=self.where)
        rest = thing.data.attributes.new("rest", "FLOAT_VECTOR", "POINT")
        rest.data.foreach_set("vector", np.asarray(points, np.float32).ravel())
        self.tie(thing, weights)
        if not self.metal:
            thing.data.normals_split_custom_set_from_vertices(np.where(marks.get("gum", np.full(len(points), -1.0))[:, None] > 0, facing(points, faces), solid_way).tolist())
        shell = thing.modifiers["outline"]
        group = thing.vertex_groups.new(name="line")
        steps = np.round(line_on * 20).astype(int)
        for size in np.unique(steps[steps > 0]):
            group.add(np.flatnonzero(steps == size).tolist(), size / 20, "REPLACE")
        shell.vertex_group = "line"
        return thing

    def _slope(self, points):
        h, out = 8e-4, np.empty_like(points)
        for axis in range(3):
            shift = np.zeros(3)
            shift[axis] = h
            out[:, axis] = self.solid(split(points + shift)) - self.solid(split(points - shift))
        return out

    def weights(self, points, faces=None):
        """Each point belongs to the parts whose surface it lies on. Then the shares flow into each other over the skin, so joints stay full."""
        f, n = self.frame, len(points)
        q = split(np.abs(points) * (1, 0, 0) + points * (0, 1, 1))
        far = {name: np.maximum(part(q), 0) for name, part, _ in self.parts}
        near = {}
        soft = .020
        for name, value in far.items():
            key = {"feet": "leg", "hands": "arm"}.get(name, name)
            if name == "feet" and self.stance == "four_legs":
                continue
            near[key] = np.minimum(near.get(key, 9), value)
        if "feet" in far and self.stance == "four_legs":
            fore = np.abs(points[:, 1] - f.joints["leftPaw"][1]) < np.abs(points[:, 1] - f.joints["leftToes"][1])
            near["arm"] = np.where(fore, np.minimum(near["arm"], far["feet"]), near["arm"])
            near["leg"] = np.where(~fore, np.minimum(near["leg"], far["feet"]), near["leg"])
        closest = np.min(np.stack(list(near.values())), axis=0)
        pull = {name: np.exp(-(value - closest) / soft) for name, value in near.items()}
        shares = {}

        def add(bone, value):
            shares[bone] = shares.get(bone, 0) + value

        def along(chain, share, wide=.16):
            place, _ = chain.nearest(points)
            for i, bone in enumerate(chain.bones):
                low = step(place, i - wide, i + wide) if i else 1.0
                high = step(place, i + 1 - wide, i + 1 + wide) if i < len(chain.bones) - 1 else 0.0
                add(bone, share * (low - high))
            return place
        chains = {chain.name: chain for chain in f.chains}
        left = step(points[:, 0], -.012, .012)
        trunk = pull.get("trunk", np.zeros(n))
        for part in ("arm", "leg"):
            if part not in pull:
                continue
            for side, here in (("left", left), ("right", 1 - left)):
                chain = chains[f"{side} {part}"]
                place, _ = chain.nearest(points)
                # High on the limb the trunk decides.
                hold = step(place, .02, .42)
                share = pull[part] * here
                trunk = trunk + share * (1 - hold) * .8
                along(chain, share * (.2 + .8 * hold))
        if "neck" in pull:
            along(chains["neck"], pull["neck"] * .999, .3)
        if "tail" in pull and f.tail:
            along(chains["tail"], pull["tail"], .4)
        if "body" in pull:
            along(chains["body"], pull["body"], .5)
        add("head", pull["head"])
        if "trunk" in pull:
            spots = [np.asarray(f.joints[b], float) for b in ("hips", "spine", "chest")]
            way = [unit(b - a) for a, b in zip(spots, spots[1:])]
            one, two = (step((points - s) @ w, -.06, .06) for s, w in zip(spots[1:], way))
            add("hips", trunk * (1 - one))
            add("spine", trunk * (one - np.minimum(one, two)))
            add("chest", trunk * np.minimum(one, two))
        names = list(shares)
        table = np.stack([np.broadcast_to(shares[name], n) for name in names], 1).astype(float)
        table /= np.maximum(table.sum(1, keepdims=True), 1e-9)
        if faces is not None:
            faces = np.asarray(faces)
            a = np.concatenate([faces[:, i] for i in range(faces.shape[1])])
            b = np.concatenate([faces[:, (i + 1) % faces.shape[1]] for i in range(faces.shape[1])])
            a, b = np.concatenate([a, b]), np.concatenate([b, a])
            count = np.maximum(np.bincount(a, minlength=n), 1)
            for _ in range(7):
                table = .4 * table + .6 * np.stack([np.bincount(a, table[b, k], n) / count for k in range(table.shape[1])], 1)
        table[table < .02] = 0
        table /= np.maximum(table.sum(1, keepdims=True), 1e-9)
        return {name: table[:, k] for k, name in enumerate(names) if table[:, k].max() > .02}

    # --- colour ---

    def _marks(self, points, way, q):
        """Numbers for the painter: where the belly is, where a pattern may show, and which way it runs."""
        f, m, d = self.frame, self.frame.face, self.design
        x, y, z = points.T
        middle, down, _ = self._lift(points)
        under = np.clip((middle - z) / np.maximum(down, .01), -1.5, 1.5)
        p = split(np.abs(points) * (1, 0, 0) + points * (0, 1, 1))
        dist = {name: np.asarray(part(p)) for name, part, _ in self.parts}
        if self.metal:
            blank_ = np.full(len(x), -1.0)
            edge = np.minimum(np.abs(np.abs(q[:, 0]) - m["w"] * .56), np.abs(q[:, 1] - m["d"] * .30))
            return {"belly": np.where(q[:, 2] < m["mouth"][0] * 1.0, .5, -.5) if d["belly"] != "same" else blank_, "run": y, "show": blank_ + 1, "sock": blank_, "tip": blank_, "lid": blank_, "ridge": .0035 * m["h"] / .1 - edge, "tunic": blank_, "trousers": blank_}
        body = dist.get("trunk", dist.get("body"))
        limb = np.minimum(np.minimum(dist.get("arm", 9), dist.get("leg", 9)), np.minimum(dist.get("feet", 9), dist.get("hands", 9)))
        on_limb = step(body - limb, -.020, .030) if self.stance != "serpent" else np.zeros(len(x))
        on_head = step(np.minimum(body, dist["neck"]) - dist["head"], -.004, .02)
        on_neck = step(np.minimum(body, dist["head"]) - dist["neck"], -.004, .02)
        on_tail = step(np.minimum(body, limb) - dist["tail"], -.004, .01) if "tail" in dist else np.zeros(len(x))
        inward = np.clip(-way[:, 0] * np.sign(x), 0, 1)
        if self.upright or self.stance == "floating":
            belly = step(-way[:, 1], .35, .65) * (1 - on_limb) - .42 - 2.2 * np.maximum(np.abs(x) / f.barrel[3][1] - .60, 0)
        elif self.stance == "serpent":
            raised = step(z, f.thick * .9, f.thick * 2.0)
            belly = np.maximum(-way[:, 2], raised * (-way[:, 1] * .80 - way[:, 2] * .60)) - .50
        elif self.stance == "bird":
            belly = np.where(way[:, 1] * .6 + way[:, 2] < -.05, .4, -.4) + .3 * under
        else:
            belly = (under - .42) * 1.0 + .10 * (-way[:, 2])
        belly = np.where(on_limb > .5, inward * 1.5 - .95 if self.stance == "four_legs" else -1.0, belly)
        throat = np.maximum(-way[:, 2] * .9 - way[:, 1] * .55 - .52, -way[:, 1] * .95 - .56)
        belly = belly * (1 - on_neck) + throat * on_neck if self.stance == "four_legs" else belly
        # The lower half of the face, the muzzle and the cheeks.
        low = -(q[:, 2] - m["mouth"][0] * .1) / m["h"]
        snout = np.clip((-q[:, 1] - m["start"] * .92) / max(m["long"], .03), 0, 1)
        face = low * 1.1 - .24 + .62 * snout * (np.abs(q[:, 0]) < m["base"][0] * 1.6) - .55 * np.clip(q[:, 1] / m["d"] + .1, 0, 1)
        belly = belly * (1 - on_head) + face * on_head
        if self.stance == "serpent":
            belly = np.where(on_head > .5, low - .30, belly)
        if d["belly"] == "same":
            belly = np.full(len(x), -1.0)
        tail_way = np.zeros(len(x))
        if f.tail:
            chain = next(c for c in f.chains if c.part == "tail")
            place, _ = chain.nearest(points)
            tail_way = place / (len(chain.bones) - 1) * f.tail_length
            belly = np.where(on_tail > .5, -way[:, 2] - .55, belly)
        run = y * (1 - on_limb) + (z * 1.15 + .35) * on_limb
        run = np.where(on_tail > .5, tail_way + f.ride[1], run)
        if self.upright or self.stance == "floating":
            run = np.where(on_tail > .5, tail_way, z)
        run = np.where(on_head > .5, q[:, 1] * .9 + np.abs(q[:, 0]) * .5 + 7, run)
        ground = f.joints.get("leftHock", f.joints.get("leftLowerLeg", (0, 0, 0)))[2] * (1.0 if self.stance == "four_legs" else .5)
        sock = np.where(on_limb > .5, ground * .80 - z, -1.0)
        if self.upright and "leftLowerArm" in f.joints:
            wrist = f.joints["leftHand"]
            sock = np.where((dist["arm"] < dist["leg"]) & (on_limb > .5), .02 - (z - wrist[2]), sock)
        show = (1 - step(belly, -.16, .02)) * (1 - 3.6 * on_limb * (1 - on_limb))
        tunic, trousers = np.full(len(x), -1.0), np.full(len(x), -1.0)
        if self.upright and self.cover != "stone":
            hip = f.joints["leftUpperLeg"][2]
            on_arm = (dist["arm"] < np.minimum(dist["leg"], body)) | (dist["hands"] < np.minimum(dist["leg"], body))
            shin = f.joints["leftLowerLeg"][2] * (.46 if d["feet"] != "boots" else -1)
            trousers = np.where(on_arm | (on_tail > .3), -1.0, np.minimum(hip + .055 * f.long / .5 - z, z - shin))
            if self.cover == "skin":  # bare skin wears a shirt
                tunic = np.minimum(np.minimum(z - hip, f.joints["neck"][2] - .012 + .10 * y - z), (np.minimum(dist["arm"], dist["hands"]) - body + .022) * .8)
        return {"tunic": tunic, "trousers": trousers, "belly": belly, "run": run, "show": show * (1 - .8 * on_head * step(snout, .2, .6)), "sock": sock, "tip": np.where(on_tail > .5, tail_way - f.tail_length * (.74 if d["tail"] != "bushy" else .70) if f.tail else -1.0, -1.0), "lid": np.full(len(x), -1.0), "ridge": way[:, 2] - .80 - .4 * on_limb - on_head}

    def _hide(self):
        """The painted skin: base and belly colour, a pattern, and the grain of fur, feathers or scales. Drawn from the place at rest, so it never swims."""
        name = f"{self.id} hide"
        if name in bpy.data.materials:
            return bpy.data.materials[name]
        d, tones = self.design, self.tones
        material, nodes, end = look._material(name)
        read = lambda label: nodes.add("Attribute", attribute_name=label).outputs["Fac"]
        rest = nodes.add("Attribute", attribute_name="rest").outputs["Vector"]
        above = lambda value, edge=0.0: nodes.math("GREATER_THAN", value, edge)
        ragged = {"fur": .16, "feathers": .10}.get(self.cover, 0)
        size = max(.35, min(1.6, self.large))
        belly = read("belly")
        if ragged:
            noise = texture(nodes, "TexNoise", rest, Scale=40 / size, Detail=0.0)
            belly = nodes.math("ADD", belly, nodes.math("MULTIPLY", nodes.math("SUBTRACT", noise, .5), ragged * 3))
        colour = tones["main"]
        shades = SHADES[self.cover]
        pattern = d["markings"]
        mark = tones["mark"]
        show = read("show")
        if pattern in ("stripes", "bands"):
            bend_ = texture(nodes, "TexNoise", rest, Scale=5.0 / size, Detail=1.0)
            wide = (.105 if pattern == "stripes" else .19) * size
            turn = nodes.math("ADD", nodes.math("MULTIPLY", read("run"), 2 * math.pi / wide), nodes.math("MULTIPLY", bend_, 9.0 if pattern == "stripes" else 2.5))
            wave = nodes.math("SINE", turn)
            on = above(nodes.math("SUBTRACT", nodes.math("ADD", wave, nodes.math("MULTIPLY", show, 1.0)), 1.55 if pattern == "stripes" else 1.2))
            colour = nodes.mix(on, colour, mark)
        elif pattern in ("spots", "rosettes"):
            far = texture(nodes, "TexVoronoi", rest, output="Distance", Scale=(9.5 if pattern == "spots" else 7.5) / size, Randomness=.72)
            wide = nodes.math("MULTIPLY", show, .30 if pattern == "spots" else .40)
            on = nodes.math("LESS_THAN", far, wide)
            if pattern == "rosettes":
                colour = nodes.mix(nodes.math("LESS_THAN", far, nodes.math("MULTIPLY", show, .24)), nodes.mix(on, colour, mark), nodes.mix(.55, colour, mark))
            else:
                colour = nodes.mix(on, colour, mark)
        elif pattern == "patches":
            noise = texture(nodes, "TexNoise", rest, Scale=2.9 / size, Detail=.6)
            colour = nodes.mix(above(noise, .53), colour, mark)
        elif pattern in ("socks", "points"):
            colour = nodes.mix(above(read("sock")), colour, mark)
            colour = nodes.mix(above(read("tip")), colour, mark)
        elif pattern == "ridge":
            colour = nodes.mix(above(read("ridge")), colour, mark)
        colour = nodes.mix(above(belly), colour, tones["second"])
        if d["tail"] == "bushy" and d["belly"] != "same":
            colour = nodes.mix(above(read("tip")), colour, tones["second"])
        # Grain: a few drawn ticks and arcs, darker by one tone. Never everywhere.
        if self.cover in ("scales", "stone"):
            cells = texture(nodes, "TexVoronoi", rest, "DISTANCE_TO_EDGE", "Distance", Scale={"scales": 30, "feathers": 20, "stone": 7}[self.cover] / size, Randomness={"scales": .35, "feathers": .5, "stone": 1}[self.cover])
            edge = nodes.math("LESS_THAN", cells, {"scales": .050, "feathers": .045, "stone": .022}[self.cover])
            where = texture(nodes, "TexNoise", rest, Scale=4.2 / size, Detail=.5)
            some = above(where, {"scales": .50, "feathers": .52, "stone": .40}[self.cover])
            colour = nodes.mix(nodes.math("MULTIPLY", nodes.math("MULTIPLY", edge, some), .55), colour, nodes.mix(1.0, colour, (.42, .40, .50, 1), "MULTIPLY"))
        elif self.cover in ("fur", "feathers"):
            grain = texture(nodes, "TexNoise", texture(nodes, "Mapping", rest, Scale=(60 / size, 9 / size, 34 / size)), Scale=1.0, Detail=.5)
            colour = nodes.mix(nodes.math("MULTIPLY", above(grain, .70), .24), colour, nodes.mix(1.0, colour, (.55, .50, .58, 1), "MULTIPLY"))
        if self.stance == "serpent" or (self.cover == "scales" and d["belly"] == "plates"):
            plates = above(nodes.math("SINE", nodes.math("MULTIPLY", read("run"), 2 * math.pi / (.045 * size))), .90)
            colour = nodes.mix(nodes.math("MULTIPLY", nodes.math("MULTIPLY", plates, above(belly)), .7), colour, nodes.mix(1.0, colour, (.55, .48, .50, 1), "MULTIPLY"))
        if self.metal:
            colour = nodes.mix(above(read("ridge")), colour, nodes.mix(1.0, colour, (.30, .32, .42, 1), "MULTIPLY"))
        if self.upright:
            for name_, tone in (("tunic", tones["outfit"]), ("trousers", tones["trousers"])):
                colour = nodes.mix(above(read(name_)), colour, tone)
                colour = nodes.mix(nodes.math("MULTIPLY", above(read(name_)), nodes.math("LESS_THAN", read(name_), .010)), colour, nodes.mix(1.0, tone, (.35, .35, .42, 1), "MULTIPLY"))
        colour = nodes.mix(above(read("gum")), colour, (.20, .020, .028, 1))
        look._use(nodes, _paint(), end, Colour=colour, Shade=shades, Open=.5, Rim=.14 if self.cover != "scales" else .30, Shine=0)
        return material

    # --- eyes ---

    def _eyes(self):
        """Large drawn eyes laid onto the head: white, iris, pupil, lights, lashes and a brow."""
        d, f, m = self.design, self.frame, self.frame.face
        eye = self.tones["eyes"]
        turn, up, size, _ = m["eye"]
        kind = d["eyes"]
        dark = tuple(c * .10 + .012 for c in self.tones["main"][:3]) + (1,)
        colours = {"white": (.94, .95, .97, 1), "white shade": (.55, .55, .68, 1), "rim": tint(eye, .14), "iris": tint(eye, .66), "iris low": eye, "iris pale": tuple(min(1, c * 1.4 + .20) for c in eye[:3]) + (1,), "pupil": (.012, .010, .016, 1),
                   "light": (1, 1, 1, 1), "ink": dark, "brow": tuple(c * .42 for c in self.tones["main"][:3]) + (1,)}
        self.eye_names = list(colours)
        paints = [glow(f"{self.id} eye {n}", c, 1.6) if kind == "glowing" and n.startswith("iris") else flat(f"{self.id} eye {n}", c) for n, c in colours.items()]
        spot = self._eye_spot()
        self.eye_kind, self.eye_scale = kind, size / 14
        spots = [(spot, turn, 1), (spot * (-1, 1, 1), -turn, -1)]
        if kind == "single":
            k = math.sqrt(max(.05, 1 - (up / m["h"]) ** 2))
            spots, self.eye_scale = [(np.array((0, -m["d"] * k, up + size * .2)), 0.0, 1)], size / 14 * 1.7
        elif kind == "many":
            for shift, lift_ in ((.62, .85), (-.9, 1.05)):
                for one, a, sign in list(spots[:2]):
                    spots.append((one + np.array((sign * size * shift * 1.6 * math.cos(turn), 0, size * lift_ * 1.7)), a, sign * 1.0001))
        self.eye_frames = []
        for at, a, sign in spots:
            n = np.array((math.sin(a), -math.cos(a), .10))
            n = unit(n)
            u = unit(np.array((math.cos(a), math.sin(a), 0)))  # to the creature's left
            v = np.cross(n, u) * -1
            v = v if v[2] > 0 else -v
            small = .52 if kind == "many" and abs(sign) > 1 else 1.0
            self.eye_frames.append((at, n, u * np.sign(sign), v, small))
        self.eye_grids = [self._eye_grid(*frame) for frame in self.eye_frames]
        points, faces, slots, count = [], [], [], 0
        for name, sheet in self._look({"face": "calm", "strength": 1, "blink": 0, "look": 0}):
            half = len(sheet) // self.EYE_ROWS
            faces += [(count + r * half + i, count + (r + 1) * half + i, count + (r + 1) * half + i + 1, count + r * half + i + 1) for r in range(self.EYE_ROWS - 1) for i in range(half - 1)]
            slots += [self.eye_names.index(name)] * (half - 1) * (self.EYE_ROWS - 1)
            points.append(sheet)
            count += len(sheet)
        self.eye_drawing = mesh_object(f"{self.id} eyes", np.concatenate(points), faces, paints, smooth=False, where=self.where)
        self.eye_drawing.data.polygons.foreach_set("material_index", slots)
        self.eye_drawing.visible_shadow = False
        Body.dress(self, self.eye_drawing, {"head": 1.0}, outline=False)

    EYE_ROWS = 6

    def _eye_grid(self, at, n, u, v, small):
        """How far the head's surface is behind a flat sheet in front of the eye."""
        f, wide = self.frame, 30 * self.eye_scale * small
        side = np.linspace(-wide, wide, 25)
        out = np.zeros((25, 25))
        way = Vector(f.look @ -n)
        for i, a in enumerate(side):
            for j, b in enumerate(side):
                start = f.out(at + u * a + v * b + n * .12)
                hit = self.surface.ray_cast(Vector(start), way, .3)
                out[i, j] = .12 - hit[3] if hit[0] is not None else np.nan
        a, b = np.meshgrid(side, side, indexing="ij")
        near = np.isfinite(out) & (np.hypot(a, b) < wide * .62)
        table = lambda a, b: np.stack([np.ones_like(a), a, b, a * a, a * b, b * b], -1)
        fit = np.linalg.lstsq(table(a[near], b[near]), out[near], rcond=None)[0]
        bow = table(a, b) @ fit
        inner = near & (np.hypot(a, b) < wide * .5)
        return side, bow + max(0, (out - bow)[inner].max()) * .8

    def _look(self, want):
        """All shapes of all eyes as points in space. Always the same number, so only the points move."""
        calm, goal = np.array(FACES["calm"], float), np.array(FACES[want["face"]], float)
        turn, high, wide, iris_size, _, _, down, smile = calm + (goal - calm) * (.45 + .55 * want["strength"])
        kind, like = self.eye_kind, self.frame.face["like"]
        opened = max(0.0, min(1.12, .25 + .75 * wide) * (1 - want["blink"]))
        out = []
        tall = {"narrow": .60, "slit": .74, "round": 1.0, "glowing": .62, "single": 1.0, "many": .9}[kind]
        slant = {"narrow": .30, "slit": .28, "round": .06, "glowing": .24, "single": 0, "many": .1}[kind]
        if kind == "round" and like in ("cat", "dog", "fox", "bear", "eagle", "bull"):  # hunters
            tall, slant = .80, .20
        if like in ("rabbit", "deer", "horse", "elephant", "songbird", "whale", "hen"):  # the hunted look gentle
            slant = -.12
        if like in ("fish", "shark", "owl", "heron"):
            slant *= .3
        for (at, n, u, v, small), (side, grid) in zip(self.eye_frames, self.eye_grids):
            scale = self.eye_scale * small

            def lay(x, z, layer):
                a, b = np.asarray(x) * scale, np.asarray(z) * scale
                i, j = np.clip((a - side[0]) / (side[1] - side[0]), 0, 23.999), np.clip((b - side[0]) / (side[1] - side[0]), 0, 23.999)
                k, l = i.astype(int), j.astype(int)
                s, t = i - k, j - l
                deep = grid[k, l] * (1 - s) * (1 - t) + grid[k + 1, l] * s * (1 - t) + grid[k, l + 1] * (1 - s) * t + grid[k + 1, l + 1] * s * t
                return self.frame.out(at + a[:, None] * u + b[:, None] * v + (deep + .0008 + layer * .0006 * max(.6, scale * 480))[:, None] * n)

            def lids(x):
                k = np.clip(1 - (x / 15.5) ** 2, 0, 1)
                top, low = 12.6 * tall * k ** .62 + slant * x, -10.6 * tall * k ** .70 + slant * x
                low = low + smile * .5 * (top - low)
                seam = low * .82 + top * .18
                # The inner end sinks when it is angry.
                top = top + np.minimum(0, -abs(turn) * 1.6 * np.clip((-x + 4) / 18, 0, 1)) if turn > 0 else top
                return seam + (top - seam) * opened, seam + (low - seam) * min(1, opened * 1.15)

            def add(name, x, top, low, layer):
                out.append((name, np.concatenate([lay(x, top + (low - top) * g, layer) for g in np.linspace(0, 1, self.EYE_ROWS)])))

            def disc(name, cx, cy, a, b, layer, count=21, low_only=None):
                x = cx + a * np.sin(np.linspace(-np.pi / 2, np.pi / 2, count))
                half = b * np.sqrt(np.clip(1 - ((x - cx) / a) ** 2, 0, 1))
                top, bottom = cy + half, cy - half
                if low_only is not None:
                    top = np.minimum(top, low_only)
                lid, floor = lids(np.clip(x, -15.5, 15.5))
                top, bottom = np.clip(top, floor, lid), np.clip(bottom, floor, lid)
                add(name, x, np.maximum(top, bottom), bottom, layer)
            x = np.linspace(-15.5, 15.5, 27)
            top, low = lids(x)
            add("white" if kind != "glowing" else "iris low", x, top, low, 0)
            add("white shade" if kind != "glowing" else "iris", x, top, np.maximum(low, top - 4.2), 1)
            cx, cy = np.clip(want["look"], -1, 1) * 4.0 * np.sign(u[0] if abs(u[0]) > .01 else 1), .6 - down * 3.6 + slant * 0
            big = 10.8 if like == "human" or kind in ("single", "many") else 16.5  # animals show no white
            a, b = big * iris_size * (.94 if kind != "narrow" else .86), big * iris_size * 1.08 * (1 if tall > .7 else .82)
            if kind != "glowing":
                disc("rim", cx, cy, a, b, 2)
                disc("iris", cx, cy, a - 1.3, b - 1.3, 3)
                disc("iris low", cx, cy, a - 1.3, b - 1.3, 4, low_only=cy - .4)
                disc("iris pale", cx, cy, a - 2.3, b - 2.3, 5, low_only=cy - 5.0)
                slit = kind == "slit" or like in ("snake", "lizard", "dragon")
                disc("pupil", cx, cy + .4, (1.9 if slit else 4.6) * iris_size, (8.2 if slit else 5.4) * iris_size, 6)
                disc("light", cx - 3.6 * np.sign(u[0] if abs(u[0]) > .01 else 1), cy + 4.6, 2.7, 3.2, 8, 13)
                disc("light", cx + 3.8 * np.sign(u[0] if abs(u[0]) > .01 else 1), cy - 5.2, 1.3, 1.5, 8, 9)
            # Upper lid: a thick drawn line that ends in a point outside.
            q = np.linspace(-17.5, 21.5, 29)
            edge = lids(np.clip(q, -15.5, 15.5))[0] + np.where(q > 15.5, (q - 15.5) * (.45 if slant > 0 else .1), 0) + np.where(q < -15.5, (q + 15.5) * -.1, 0)
            thick = bend((-17.5, -12, -2, 8, 15, 21.5), (0, 1.0, 2.0, 3.2, 3.0, 0), q)
            if self.metal or like in ("fish", "shark", "whale"):
                thick = thick * .45
            add("ink", q, edge + thick, edge - .3, 9)
            q = np.linspace(-14, 16, 21)
            floor = lids(np.clip(q, -15.5, 15.5))[1]
            fine = .95 * np.sin(np.linspace(.35, np.pi, 21))
            add("ink", q, floor + .2, floor - fine, 7)
            if like not in ("fish", "whale", "snake", "shark") and kind not in ("single", "glowing") and not self.metal:
                w = np.linspace(0, 1, 13)
                bx = -13 + 26 * w
                arch = 21.5 * (.62 + .38 * tall) + high * 700 + 2.4 * np.sin(w * np.pi * .9) + turn * 7.0 * (w - .45) - (1 - opened) * 1.5 + slant * bx * .8
                full = bend((0, .15, .5, 1), (.5, 1.9, 1.7, .05), w) * (1 if like in ("human", "cat", "dog", "fox", "bear", "dragon", "lizard") else .55)
                add("brow", bx, arch + full, arch - full, 3)
        return out

    def express(self, face):
        want = (face["face"], face["strength"], face["blink"], face["look"])
        if want != self.drawn:
            move_points(self.eye_drawing, np.concatenate([points for _, points in self._look(face)]))
            self.drawn = want

    # --- mouth, nose, whiskers ---

    def _surface(self, q, way):
        """The first point of the head seen from outside, for a place and a direction in the head's own space."""
        f = self.frame
        start = f.out(np.asarray(q, float) + np.asarray(way, float) * .25)
        hit = self.surface.ray_cast(Vector(start), Vector(f.look @ -np.asarray(way, float)), .5)
        return np.array(hit[0]) if hit[0] is not None else f.out(q)

    def _mouth(self):
        f, m, d = self.frame, self.frame.face, self.design
        nose, size = m["nose"]
        end = -(m["start"] + m["long"])
        low = -.26 * m["h"] - m["drop"]
        head = {"head": 1.0}
        if nose in ("small", "wide") and self.cover != "metal":
            at = self._surface((0, end, low + m["tip"][1] * .45), (0, -1, 0))
            shape = (size * (1.0 if nose == "small" else 1.25), size * .62, size * .66)
            points, faces = skin(lambda p: melt(ball(p, (0, 0, 0), shape), ball(p, (0, -.1 * size, -.5 * size), (shape[0] * .45, shape[1] * .8, shape[2] * .7)), size * .4), np.multiply(shape, -1.5), np.multiply(shape, 1.5), size / 5)
            tone = (.045, .032, .038, 1) if d["like"] not in ("rabbit", "human") else warm(self.tones["second"], .85, .45, .45)
            if d["like"] == "human":
                return
            self._part("nose", points @ f.look.T + at + f.look @ np.array((0, size * .20, 0)), faces, self.matt("nose", tone, shine=1), head, tone)
        elif nose == "nostrils":
            holes = []
            for sign in (1, -1):
                at = self._surface((sign * m["tip"][0] * .50, end * .97, low + m["tip"][1] * .62), unit((sign * .35, -.72, .58)))
                holes.append(self._disc(at, f.look @ unit((sign * .35, -.72, .58)), size * .62, size * .95))
            self._part("nostrils", *self.join(holes), flat(f"{self.id} nostril", tuple(c * .10 for c in self.tones["main"][:3]) + (1,)), head, None, outline=False)
        if m["like"] == "elephant":
            self._trunk()
        if nose == "beak" or m["like"] in ("horse", "deer", "bull", "elephant", "rabbit", "fish", "whale", "human"):
            return
        # Fangs and teeth. They stand in the mouth and show when it opens.
        if d["teeth"] == "none":
            return
        rows = {"fangs": ((.90, 1.0),), "sharp": ((.93, .55), (.84, 1.0), (.70, .55), (.56, .60), (.42, .50), (.28, .42)), "tusks": ((.88, 1.0),)}[d["teeth"]]
        tone = (.92, .89, .80, 1)
        for up in (True, False):
            shapes = []
            for place, long in rows:
                if not up:
                    place, long = place - .055, long * .80
                y = -(m["start"] + m["long"] * place)
                if y > m["corner"] - .02:
                    continue
                t = np.clip(place, 0, 1)
                wide = (m["base"][0] + (m["tip"][0] - m["base"][0]) * t) * .76
                height = m["mouth"][0] - m["drop"] * t * .8
                tall = m["tip"][1] * (.62 if d["teeth"] == "sharp" else .95) * long
                root = np.array((wide, y, height + (.004 if up else -.004)))
                tip = root + np.array((0, .15 * tall, -tall if up else tall))
                if d["teeth"] == "tusks" and not up:
                    root = np.array((wide * 1.12, y, height - .006))
                    tip = root + np.array((wide * .35, -tall * .5, tall * 2.6))
                one = self._spike(f.out(root), f.out(tip), tall * .26, n=7, rows=5)
                shapes += [one, self.mirror(one)]
            if shapes and not (d["teeth"] == "tusks" and up):
                self._part("teeth up" if up else "teeth low", *self.join(shapes), self.matt("teeth", tone, HORN_SHADE), {"head" if up else "jaw": 1.0}, tone, outline=False)
        if m["like"] in ("dragon", "lizard", "snake", "dog", "fox", "cat", "bear"):
            long = m["long"] + .4 * m["d"]
            path = np.array([f.out((0, -m["start"] * .4 - long * t * .86, m["mouth"][0] - m["drop"] * t * .8 - .008 - .004 * math.sin(t * 3))) for t in np.linspace(0, 1, 12)])
            half = m["tip"][0] * .52 * np.interp(np.linspace(0, 1, 12), (0, .7, .9, 1), (1, .95, .7, .05))
            tongue = lock(path, half, half * .28 + .001, np.tile(f.look[:, 2], (12, 1)), 11)
            self._part("tongue", tongue.reshape(-1, 3), lock_faces(1, 12, 11), self.matt("tongue", (.62, .13, .15, 1)), {"jaw": 1.0}, (.62, .13, .15, 1), outline=False)
        if d["like"] in ("cat", "rabbit", "fox") or d["whiskers"]:
            hairs = []
            for sign in (1, -1):
                for k, lift_ in enumerate((.35, .05, -.25)):
                    root = self._surface((sign * m["tip"][0] * .8, end * (.80 + .04 * k), low + m["tip"][1] * lift_), (sign, 0, 0))
                    long = (.13 if not d["whiskers"] else .36) * self.frame.face["h"] / .1
                    tip = root + f.look @ (np.array((sign * .86, -.10 if d["whiskers"] else .25, .16 * lift_ * 2)) * long)
                    hairs.append(self._spike(root, tip, .0011 if not d["whiskers"] else .0060, bow=f.look @ np.array((0, 0, -.12 * long if not d["whiskers"] else .2 * long)), n=5, rows=16))
                    if d["whiskers"]:
                        break
            tone = (.90, .88, .86, 1) if not d["whiskers"] else self.tones["accent"]
            self._part("whiskers", *self.join(hairs), flat(f"{self.id} whisker", tone), head, tone, outline=bool(d["whiskers"]))

    def _trunk(self):
        """An elephant's nose hangs like hair, only thicker, and its tusks curve forwards."""
        f, m = self.frame, self.frame.face
        w, h = m["tip"]
        root = np.array((0, -(m["start"] + m["long"] * .55), -.26 * m["h"] - m["drop"] * .5))
        long = f.skull[2] - f.foot * .7 if self.stance == "four_legs" else m["h"] * 3.0
        path = bend((0, .18, .55, .82, 1), np.array([f.out(root + (0, .06, .03)), f.out(root) + (0, -.55 * w, -.10 * long), f.out(root) + (0, -.75 * w, -.45 * long), f.out(root) + (0, -.9 * w, -.72 * long), f.out(root) + (0, -2.2 * w, -.80 * long)]), np.linspace(0, 1, 16))
        half = np.interp(np.linspace(0, 1, 16), (0, .2, 1), (1.02, .86, .34)) * w
        half = half * (1 + .03 * np.cos(np.arange(16) * np.pi))
        material = self.matt("trunk", self.tones["main"], SHADES[self.cover], rim=.14)
        self._swing("trunk", [path], half[None], half[None], np.tile((0, -1.0, 0), (1, 16, 1)), "head", material, self.tones["main"], firm=(1, .98, .80, .58, .44, .36, .32, .30), across=20, solids=lambda: (), sharp=1.0)
        if self.design["teeth"] == "tusks":
            tone = (.93, .90, .80, 1)
            base = np.array((w * .92, -(m["start"] + m["long"] * .35), -.26 * m["h"] - m["drop"] * .9))
            t = np.linspace(0, 1, 16)
            spine = bend((0, .5, 1), np.array([f.out(base), f.out(base + (w * .30, -.13, -.11)), f.out(base + (w * .22, -.30, -.06))]), t)
            size = np.interp(t, (0, 1), (1, .12)) * w * .24
            shape = lock(spine, size, size, np.tile((1.0, 0, 0), (16, 1)), 10, 1.0)
            one = shape.reshape(-1, 3), lock_faces(1, 16, 10)
            self._part("tusks", *self.join([one, self.mirror(one)]), self.matt("tusk", tone, HORN_SHADE, shine=.5), {"head": 1.0}, tone)

    def _beak(self):
        """Two curved shells: the upper one with a hook, the lower one on the jaw."""
        f, m = self.frame, self.frame.face
        long, (bw, bh), start = m["long"], m["base"], m["start"]
        tone = self.tones["accent"]
        hook = {"eagle": 1.0, "owl": .9}.get(m["like"], .15)
        low = (-.10 if m["like"] != "owl" else .10) * m["h"]
        for name, up in (("beak", True), ("beak low", False)):
            t = np.linspace(0, 1, 15)
            y = -(start * .72 + (long + start * .28) * t * (1 if up else .84))
            taper = np.clip(1 - t, 0, 1) ** (.62 if up else .8)
            wide, tall = bw * 1.15 * taper + .0008, (bh * 1.05 if up else bh * .55) * taper + .0008
            drop = low - m["drop"] * t - (hook * bh * .95 * step(t, .50, 1.0) if up else 0) + (0 if up else -.004)
            a = np.linspace(0, np.pi, 11)
            rows = []
            for i in range(15):
                arc = np.stack([np.cos(a) * wide[i], np.full(11, y[i]), drop[i] + (np.sin(a) * tall[i] if up else -np.sin(a) * tall[i])], 1)
                rows.append(arc)
            rows = np.stack(rows)
            n = 11
            r, i = np.meshgrid(np.arange(14), np.arange(n), indexing="ij")
            j = (i + 1) % n
            faces = np.stack([r * n + i, r * n + j, (r + 1) * n + j, (r + 1) * n + i], -1).reshape(-1, 4)
            if not up:
                faces = faces[:, ::-1]
            faces = [tuple(x) for x in faces.tolist()] + [tuple(range((14) * n, 15 * n)) if up else tuple(reversed(range(14 * n, 15 * n)))]
            self._part(name, f.out(rows.reshape(-1, 3)), faces, self.matt("beak", tone, HORN_SHADE, shine=.5), {"head" if up else "jaw": 1.0}, tone)

    # --- ears and horns ---

    def _ear_joints(self):
        f, m, kind = self.frame, self.frame.face, self.design["ears"]
        if kind == "none":
            return
        w, d, h = m["w"], m["d"], m["h"]
        at = {"pointed": (.56, .10, .78), "round": (.72, .16, .74), "long": (.34, .16, .90), "floppy": (.84, .06, .52), "horse": (.44, .30, .88), "fin": (.92, .22, .20), "elephant": (.88, .30, .30), "elf": (.92, .10, -.02)}[kind]
        f.both("Ear", "head", f.out(np.multiply(at, (w, d, h))))

    # --- feet ---

    def _feet(self):
        d, f = self.design, self.frame
        kind = d["feet"]
        if self.stance in ("serpent", "swimmer", "floating"):
            return
        if kind == "hooves":
            tone = tint(self.tones["accent"], .45) if self.stance == "four_legs" else (.06, .045, .045, 1)
            for name in (("Paw", "Foot") if self.stance == "four_legs" else ("Foot",)):
                x, y, z = f.joints[f"left{name}"]
                r = f.foot * .86
                t, a = np.linspace(0, 1, 5), np.linspace(0, 2 * np.pi, 20, endpoint=False)
                rows = [np.stack([x + np.cos(a) * r * (.74 + .30 * k), y + r * .45 - r * (.10 + .34 * k) + np.sin(a) * r * (.80 + .34 * k), np.full(20, r * 1.62 * (1 - k))], 1) for k in t]
                points = np.concatenate(rows)
                i, j = np.meshgrid(np.arange(4), np.arange(20), indexing="ij")
                k = (j + 1) % 20
                faces = np.stack([i * 20 + j, (i + 1) * 20 + j, (i + 1) * 20 + k, i * 20 + k], -1).reshape(-1, 4).tolist()
                shape = points, [tuple(q) for q in faces] + [tuple(range(20)), tuple(reversed(range(80, 100)))]
                for side, one in (("left", shape), ("right", self.mirror(shape))):
                    self._part(f"{side} hoof {name}", *one, self.matt("hoof", tone, shine=.6), {f"{side}{name}": 1.0}, tone)
            return
        if kind not in ("claws", "talons", "paws") or d["like"] == "elephant" and self.stance == "four_legs":
            return
        tone = self.tones["accent"] if kind != "paws" else (.10, .085, .09, 1)
        long = {"claws": 1.0, "talons": 1.25, "paws": .55}[kind]
        places = []
        r = f.foot
        if self.stance == "four_legs":
            for name, size in (("Paw", 1.0), ("Toes", .92)):
                x, y, z = f.joints[f"left{name}"]
                y += .25 * r * size if name == "Toes" else 0
                places += [(name, np.array((x + side * r * size, y - r * size * (1.42 - .35 * abs(side)), r * size * .44)), np.array((0, -1.0, -.42)), r * .50 * long) for side in (-.62, -.21, .21, .62)]
        elif self.stance == "bird":
            x, y, z = f.joints["leftFoot"]
            for turn in (-34, 0, 34, 180):
                a = math.radians(turn)
                far = r * .5 * (3.2 if turn != 180 else 2.1)
                places.append(("Foot", np.array((x + math.sin(a) * far, y - math.cos(a) * far, r * .22)), np.array((math.sin(a), -math.cos(a), -.35)), r * .62 * long))
        else:
            x, y, z = f.joints["leftFoot"]
            if kind != "paws":
                places += [("Toes", np.array((x * 1.03 + side * r, y - r * 2.95, r * .42)), np.array((0, -1.0, -.35)), r * .62) for side in (-.60, 0, .60)]
                *_, h, fingers = self._fingers()
                places += [("Hand", c, unit(c - b), h * .85) for _, b, c in fingers]
        for side in ("left", "right"):
            for bone in sorted({p[0] for p in places}):
                shapes = []
                for name, root, way, size in places:
                    if name == bone:
                        way = unit(way)
                        one = self._spike(root - way * size * .3, root + way * size, size * .27, bow=np.array((0, 0, .16 * size)), n=8, rows=6)
                        shapes.append(one if side == "left" else self.mirror(one))
                self._part(f"{side} claws {bone}", *self.join(shapes), self.matt("claw", tone, HORN_SHADE, shine=.6), {f"{side}{bone}": 1.0}, tone)

    # --- back, mane, tail ---

    def _spine_line(self, count, start=.0, end=1.0):
        """Points along the top of the creature from the head to the end of the tail, with the direction out of the skin and the bone."""
        f = self.frame
        rows = [np.asarray(spot) for spot in next(c for c in f.chains if c.part == "neck").spots[::-1]]
        if f.trunk:
            rows += [np.array((0, r[0], r[1])) for r in f.trunk[2:-1]]
        elif self.stance == "serpent":
            rows += [np.asarray(s) for s in f.spots[1:]]
        elif hasattr(f, "barrel"):
            order = f.barrel if self.stance == "swimmer" else f.barrel[::-1]
            rows += [np.asarray(r[0]) for r in order[1:-1]]
        tail = next((c for c in f.chains if c.part == "tail"), None)
        if tail is not None:
            rows += [np.asarray(s) for s in tail.spots[1:]]
        rows = np.array(rows)
        far = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(rows, axis=0), axis=1))])
        at = np.linspace(start, end, count) * far[-1]
        path = np.stack([np.interp(at, far, rows[:, k]) for k in range(3)], 1)
        way = unit(np.gradient(path, axis=0))
        out = np.stack([np.zeros(count), way[:, 2], -way[:, 1]], 1)
        out[out @ np.array((0, .6, .8) if not (self.upright or self.stance == "floating") else (0, 1.0, .2)) < 0] *= -1
        # Onto the skin.
        for _ in range(60):
            deep = self.solid(split(path), self.flesh) - (.006 if self.metal else 0)
            path = path + out * np.where(deep < -.0005, np.minimum(-deep, .02), 0)[:, None]
        return path, out, way

    def _back(self):
        d, f, kind = self.design, self.frame, self.design["back"]
        if kind == "none":
            return
        tone = self.tones["accent"]
        size = self.large * .085 if not self.upright else .055
        if kind == "shell":
            return self._shell()
        count = {"spikes": 26, "plates": 17, "fin": 60}[kind]
        begin, end = (.10, .93) if kind != "fin" else (.22, .72) if self.stance != "serpent" else (.44, .95)
        path, out, way = self._spine_line(count, begin, end)
        t = np.linspace(0, 1, count)
        swell = np.sin(np.pi * np.clip(t * .92 + .06, 0, 1)) ** .7
        shapes = []
        if kind == "spikes":
            for i in range(count):
                tall = size * (1.25 * swell[i] + .25)
                shapes.append(self._spike(path[i] - out[i] * tall * .25, path[i] + out[i] * tall * .92 + way[i] * tall * .62, tall * .30, bow=out[i] * tall * .10, n=8, rows=6, flat_=.72))
            points, faces = self.join(shapes)
        elif kind == "plates":
            for i in range(count):
                tall, sign = size * (2.6 * swell[i] + .4), 1 if i % 2 else -1
                leaf = np.array([(-.42, 0), (-.55, .30), (-.30, .72), (.06, 1.0), (.40, .62), (.50, .25), (.40, 0)])
                side = np.array((sign * .012 * self.large, 0, 0))
                spots = path[i] + side + np.outer(leaf[:, 0] * tall, way[i]) + np.outer(leaf[:, 1] * tall - tall * .12, out[i] + np.array((sign * .16, 0, 0)))
                thick = np.array((.010 * self.large, 0, 0))
                n = len(leaf)
                shapes.append((np.concatenate([spots + thick, spots - thick]), [tuple(range(n)), tuple(reversed(range(n, 2 * n))), *[(k, k + n, (k + 1) % n + n, (k + 1) % n) for k in range(n)]]))
            points, faces = self.join(shapes)
        else:
            tall = size * (3.0 if self.stance != "swimmer" else 2.3) * swell * (.86 + .14 * np.cos(t * np.pi * 14))
            tip = path + out * tall[:, None] + way * (tall * .35)[:, None]
            points = np.concatenate([path - out * .01, tip])
            faces = [(i, i + 1, count + i + 1, count + i) for i in range(count - 1)]
            ribs = np.tile(np.abs(np.cos(t * np.pi * 14)) - .93, 2)
            thing = self._part("fin", points, faces, self.matt("fin", self.tones["second"], SHADES["scales"], zones=[("rib", tone, HORN_SHADE, None)], lining=self.tones["second"]), self.weights(points), tone, open_edge=True, rib=ribs)
            return thing
        self._part(kind, points, faces, self.matt("spine", tone, HORN_SHADE, shine=.4), self.weights(points), tone, smooth=kind == "spikes")

    def _shell(self):
        """A domed shell with plates, like a turtle's."""
        f = self.frame
        mid, long = np.array((0, .0, f.middle)), f.long
        wide = f.trunk[3][2] * 1.62 if f.trunk else .26
        size = np.array((wide, long * .64, wide * 1.12))
        centre = mid + (0, .02, -.02) if not self.upright else np.array((0, .10, f.middle + .02))
        if self.upright:
            size = np.array((.24, .17, .34)) * (.4 + .6 * self.design["bulk"])
        way = np.array((0, 0, 1.0)) if not self.upright else np.array((0, 1.0, 0))

        def solid(p):
            dome = ball(p, centre, size)
            cut_ = -(sum((c - m) * w for c, m, w in zip(p, centre, way)) + .10 * size[2 if not self.upright else 1])
            return np.maximum(dome, cut_)
        points, faces = skin(solid, centre - size * 1.1, centre + size * 1.1, .013, even=True)
        q = (points - centre) / size
        plane = q[:, :2] if not self.upright else q[:, [0, 2]]
        a, r = np.arctan2(plane[:, 1], plane[:, 0]), np.linalg.norm(plane, axis=1)
        line_ = np.minimum(np.abs(r - .52), np.where(r > .52, np.abs(((a / (2 * np.pi) * 8) % 1) - .5) * r * .8, 9))
        rim = np.where(r > .90, 1.0, -1.0)
        tone = self.tones["accent"]
        self._part("shell", points, faces, self.matt("shell", tone, SHADES["scales"], zones=[("groove", tint(tone, .34), DARK_SHADE, None), ("rim", tint(tone, .62), DARK_SHADE, None)], rim=.3), {"spine": .5, "chest": .5}, tone, groove=.022 - line_, rim=rim)

    def _solid_rods(self):
        """What hair must not enter, as rods in the world."""
        f, s = self.frame, self.scale
        at = lambda name: np.array(self.point(name))
        for name, after in zip([*f.necks], [*f.necks[1:], "head"]):
            yield at(name), at(after), f.nape[0] * s * .92, f.nape[1] * s * .95
        if f.trunk:
            size = f.trunk[2][2] * s
            yield at("chest"), at("spine"), size, size * .9
        elif hasattr(f, "barrel"):
            size = max(r[1] for r in f.barrel) * s
            yield at("chest"), at("hips"), size * .95, size * .9
        m = f.face
        yield np.array(self.point("head", self._head_middle)), np.array(self.point("head", self._head_middle + Vector((0, .001, 0)))), min(m["w"], m["h"]) * s, min(m["w"], m["h"]) * s

    @property
    def _head_middle(self):
        return Vector(self.frame.skull) - self.rest["head"]

    def _mane(self):
        d, f, m, kind = self.design, self.frame, self.frame.face, self.design["mane"]
        if kind == "none":
            if self.cover == "fur" and self.stance == "four_legs" and d["like"] in ("dog", "fox", "cat", "bear"):
                self._ruff(d["like"])
            return
        tone, chance = self.tones["hair"], self.random
        material = self.matt("mane", tone, HAIR_SHADE, rim=.06)
        h = m["h"]
        t = np.linspace(0, 1, 16)
        if kind == "lion":  # three rings of locks around the face and down the neck and chest
            self._mane_body(material, tone)
            groups = {"head": [], "neck": []}
            for ring, (back, size, long, count) in enumerate(((-.30, 1.00, .62, 25), (.12, 1.20, .95, 25), (.72, 1.36, 1.20, 21))):
                for k in range(count):
                    a = 2 * np.pi * (k + .5 * (ring % 2)) / count + chance.uniform(-.06, .06)
                    ring_way = np.array((math.sin(a), 0, math.cos(a)))
                    if ring == 0 and ring_way[2] < -.55:
                        continue
                    root = np.array((math.sin(a) * m["w"] * size, m["d"] * back, math.cos(a) * h * size - .10 * h))
                    long_ = h * long * chance.uniform(.82, 1.18) * (1.0 + .35 * max(0, -ring_way[2]))
                    tip = root + np.array((ring_way[0] * long_ * .52, long_ * (.62 + .16 * ring), ring_way[2] * long_ * .34 - long_ * .34))
                    knee = root + np.array((ring_way[0] * long_ * .36, long_ * .16, ring_way[2] * long_ * .36))
                    path = bend((0, .45, 1), np.array([f.out(root * .86), f.out(knee), f.out(tip)]), t)
                    groups["head" if ring < 2 else "neck"].append((path, h * (.13, .17, .21)[ring] * chance.uniform(.8, 1.2), f.look @ unit(ring_way + (0, -.6, 0))))
            for bone, specs in groups.items():
                if specs:
                    half = np.stack([wide * bend((0, .3, .65, 1), (.20, 1, .75, .02), t) for _, wide, _ in specs])
                    self._swing(f"mane {bone}", [s[0] for s in specs], half, half * .36 + .001, np.stack([np.tile(s[2], (16, 1)) for s in specs]), bone, material, tone, firm=(1, .97, .86, .70, .54, .42, .34, .28))
        elif kind in ("horse", "crest"):
            count = 26
            end = .36 if self.stance == "four_legs" else .34
            path, out, way = self._spine_line(count, .0, end)
            forelock = f.out((0, -.30 * m["d"], .96 * h))
            groups = {}
            bones = [*f.necks]
            for i in range(count):
                bone = "head" if i < 4 else bones[int(np.argmin([np.linalg.norm(path[i] - f.joints[b]) for b in bones]))]
                long = self.large * (.30 if kind == "horse" else .15) * (1.0 - .35 * abs(i / count - .45)) * chance.uniform(.85, 1.15)
                side = 1 if kind == "horse" else 0
                root = path[i] - out[i] * .012 if i else forelock
                first = root + out[i] * long * (.18 if kind == "horse" else .72) + np.array((side * long * .16, 0, 0)) + way[i] * long * (.05 if kind == "horse" else .35)
                last = root + (np.array((side * long * .34, chance.uniform(-.05, .12) * long, -long * .92)) if kind == "horse" else out[i] * long * .85 + way[i] * long * .95)
                if i < 3 and kind == "horse":
                    last = root + f.look @ np.array((chance.uniform(-.2, .3) * long, -.34 * long, -.62 * long))
                groups.setdefault(bone, []).append((bend((0, .3, 1), np.array([root, first, last]), t), self.large * .030 * chance.uniform(.85, 1.2) * (1 if kind == "horse" else .9), np.array((1.0, 0, .3)) if kind == "horse" else np.array((1.0, 0, 0))))
            for bone, specs in groups.items():
                half = np.stack([wide * bend((0, .3, .7, 1), (.7, 1, .72, .02), t) for _, wide, _ in specs])
                self._swing(f"mane {bone}", [s[0] for s in specs], half, half * .34 + .001, np.stack([np.tile(s[2], (16, 1)) for s in specs]), bone, material, tone,
                            firm=(1, .90, .62, .42, .30, .22, .17, .13) if kind == "horse" else (1, .98, .92, .84, .74, .64, .55, .48))
        elif kind == "beard":
            specs = []
            for k in np.linspace(-1, 1, 7):
                root = self._surface((k * m["base"][0] * .8, -m["start"] - .35 * m["long"], m["mouth"][0] - .4 * h), (0, 0, -1))
                long = h * (1.5 - .5 * abs(k)) * chance.uniform(.9, 1.1)
                specs.append((bend((0, .4, 1), np.array([root + (0, 0, .01), root + (k * .02, -.012, -long * .45), root + (k * .005, .02, -long)]), t), h * .17, np.array((0, -1.0, 0))))
            half = np.stack([wide * bend((0, .3, .7, 1), (.6, 1, .7, .02), t) for _, wide, _ in specs])
            self._swing("beard", [s[0] for s in specs], half, half * .4 + .001, np.stack([np.tile(s[2], (16, 1)) for s in specs]), "jaw" if m["nose"][0] != "beak" else "head", material, tone)
        elif kind == "hair":
            self._scalp_hair(tone, material)

    def _mane_body(self, material, tone):
        """The mass of a lion's mane, open at the face. The locks lie on it."""
        f, m = self.frame, self.frame.face
        neck = next(c for c in f.chains if c.part == "neck")
        size = np.array((m["w"] * 1.24, m["d"] * 1.0, m["h"] * 1.26))
        centre = f.out((0, m["d"] * .42, -.06 * m["h"]))
        rows = [(spot, thick * 1.30, thick * 1.34) for spot, thick in zip(neck.spots, neck.thick)]
        low, high = neck.spots.min(0) - neck.thick.max() * 1.6, centre + size.max() * 1.3
        low[0], high[0] = -size[0] * 1.5, size[0] * 1.5
        low, high = np.minimum(low, centre - size.max() * 1.3), np.maximum(high, neck.spots.max(0) + neck.thick.max() * 1.6)
        points, faces = skin(lambda p: melt(ball(p, centre, size), barrel(p, rows), .08), low, high, self.CELL * 1.1, even=True)
        points, faces = cut(points, faces, f.into(points)[:, 1] + .34 * m["d"])
        self._part("mane body", points, faces, material, self.weights(points), tone, open_edge=True)

    def _scalp_hair(self, tone, material):
        """A head of hair for upright creatures: locks from the crown, longer at the back."""
        f, m, chance = self.frame, self.frame.face, self.random
        w, d, h = m["w"], m["d"], m["h"]
        t = np.linspace(0, 1, 16)
        specs = []
        for ring, (lift_, long, count) in enumerate(((.95, 1.1, 9), (.62, 1.5, 15), (.30, 1.7, 13))):
            for k in range(count):
                a = 2 * np.pi * (k + .5 * (ring % 2)) / count + chance.uniform(-.08, .08)
                ahead = -math.cos(a)
                if ring == 2 and ahead < -.35:
                    continue
                c = math.sqrt(max(0, 1 - lift_ ** 2))
                root = np.array((math.sin(a) * c * w, -math.cos(a) * c * d, lift_ * h)) * 1.0
                out = unit(np.array((math.sin(a), -math.cos(a), .5)))
                far = h * long * (1.0 if ahead > -.2 else .50) * chance.uniform(.85, 1.15)
                tip = root + np.array((math.sin(a) * .42, -math.cos(a) * .30 + .12, -.86)) * far
                knee = root + out * far * .26 + np.array((0, 0, -.18 * far))
                specs.append((bend((0, .4, 1), np.array([f.out(root), f.out(knee), f.out(tip)]), t), h * .24 * chance.uniform(.85, 1.15), f.look @ out))
        half = np.stack([wide * bend((0, .3, .7, 1), (.8, 1, .72, .02), t) for _, wide, _ in specs])
        self._swing("hair", [s[0] for s in specs], half, half * .36 + .001, np.stack([np.tile(s[2], (16, 1)) for s in specs]), "head", material, tone, firm=(1, .98, .85, .62, .42, .30, .22, .16))

    def _ruff(self, like):
        """Cheek and chest fur, so a furry outline is never perfectly smooth."""
        f, m, chance = self.frame, self.frame.face, self.random
        h, w, d = m["h"], m["w"], m["d"]
        tone, light = self.tones["main"], self.tones["second"]
        specs = []
        for k in range(6):
            lift_ = .16 - .20 * k
            way = unit(np.array((.95, -.10, 0)))
            root = f.into(self._surface((0, -d * (.02 + .05 * k), lift_ * h), way)[None])[0]
            specs.append((f.out(root * (.97, 1, 1)), f.look @ unit(np.array((.34, .86, -.30 - .10 * k))), h * (.52 if like != "bear" else .34) * chance.uniform(.85, 1.15), h * .15, f.look @ unit(np.array((1.0, -.2, .1)))))
        self._tufts("cheek fur", specs, "head", tone if self.design["belly"] == "same" else light, mirror="head", droop=.1)
        chain = next(c for c in f.chains if c.part == "neck")
        if self.stance != "four_legs":
            return
        base, thick = np.asarray(chain.spots[0]), chain.thick[0]
        specs = []
        for drop, long, count in ((-.10, .70, 5), (.38, .78, 6), (.84, .78, 6), (1.26, .62, 4)):
            for k in np.linspace(-1, 1, count):
                a = k * .80
                spot = base + np.array((math.sin(a) * thick, -math.cos(a) * thick * 1.3, -drop * thick))
                out = unit(np.array((math.sin(a), -math.cos(a), 0)))
                for _ in range(40):  # onto the skin
                    spot = spot - out * np.clip(float(self.solid(split(spot[None]))[0]) + .004, -.02, .02)
                specs.append((spot, unit(out * .30 + (0, -.05, -1.0)), thick * long * chance.uniform(.85, 1.2), thick * .29 * chance.uniform(.85, 1.15), out))
        self._tufts("chest fur", specs, {"chest": .7, "neck": .3}, light if self.design["belly"] != "same" else tone, droop=-.05)

    def _tail_end(self):
        d, f, kind = self.design, self.frame, self.design["tail"]
        if not f.tail or kind in ("none", "short", "thin", "thick"):
            if f.tail and kind == "thick" and d["back"] != "none" and f.face["like"] == "dragon":
                self._blade()
            return
        chance = self.random
        t = np.linspace(0, 1, 16)
        chain = next(c for c in f.chains if c.part == "tail")
        spots, long = chain.spots, f.tail_length
        end, way = spots[-1], unit(spots[-1] - spots[-2])
        hair = {"bushy": self.tones["main"], "tufted": self.tones["hair"], "horse": self.tones["hair"], "feathers": self.tones["mark"], "fish": self.tones["second"], "stinger": self.tones["accent"]}[kind]
        if kind == "bushy":  # the skin itself is full there. Locks only break the outline and make the point
            tip = self.tones["second"] if d["belly"] != "same" else self.tones["mark"] if d["markings"] in ("points", "socks") else hair
            for row, place in enumerate((.30, .48, .64, .80, .97)):
                at_, i = place * (len(spots) - 1), min(int(place * (len(spots) - 1)), len(spots) - 2)
                spot, along = spots[i] + (spots[i + 1] - spots[i]) * (at_ - i), unit(spots[i + 1] - spots[i])
                fat = chain.thick[i] + (chain.thick[i + 1] - chain.thick[i]) * (at_ - i)
                other, specs = np.cross(along, (1.0, 0, 0)), []
                count = 7 if row < 4 else 6
                for k in range(count):
                    a = 2 * np.pi * (k + .5 * (row % 2)) / count + chance.uniform(-.1, .1)
                    out = np.array((math.cos(a), 0, 0)) + other * math.sin(a)
                    specs.append((spot + out * fat * (.86 if row < 4 else .45), unit(along + out * (.16 if row < 4 else -.04)), long * (.20 if row < 4 else .24) * chance.uniform(.8, 1.2), long * (.050 if row < 4 else .060), out))
                self._tufts(f"brush {row}", specs, {chain.bones[i]: 1 - (at_ - i), chain.bones[i + 1]: at_ - i}, tip if row >= 3 else hair, droop=.02)
        elif kind == "tufted":
            specs = [(end - way * .06, unit(way + np.array((math.cos(a), 0, math.sin(a))) * .34), long * .20 * chance.uniform(.8, 1.2), long * .035, np.array((math.cos(a), 0, math.sin(a)))) for a in np.linspace(0, 2 * np.pi, 8)[:-1]]
            self._tufts("tuft", specs, chain.bones[-1], hair)
        elif kind == "horse":
            specs = []
            for k in range(17):
                a = 2 * np.pi * k / 17
                out = np.array((math.cos(a), .5 * abs(math.sin(a)) + .3, .3 * math.sin(a)))
                fall = f.leg * chance.uniform(.72, .95)
                root = spots[1] + out * f.tail_thick * .5
                specs.append((bend((0, .25, .6, 1), np.array([root, root + (out[0] * .05, .10, -.10 * fall), root + (out[0] * .075, .15, -.55 * fall), root + (out[0] * .03, .11, -fall)]), t), .030 * f.long, unit(out)))
            half = np.stack([wide * bend((0, .3, .7, 1), (.6, 1, .8, .02), t) for _, wide, _ in specs])
            self._swing("tail hair", [s[0] for s in specs], half, half * .36 + .001, np.stack([np.tile(s[2], (16, 1)) for s in specs]), f.tail[1], self.matt("mane", hair, HAIR_SHADE, rim=.06), hair, solids=lambda: ())
        elif kind == "feathers":
            count, shapes = 9, []
            for k in np.linspace(-1, 1, count):
                a = k * math.radians(30)
                along = unit(way + np.array((math.tan(a), 0, 0)))
                wide, size = long * .095, long * (1.05 - .22 * abs(k))
                shapes.append(self._feather(end - way * long * .55, along, np.array((0, 0, 1.0)) - along * along[2], size, wide, lift_=.004 * (1 - abs(k)) * 3))
            points, faces = self.join(shapes)
            self._part("tail feathers", points, faces, self.matt("quill", hair, SHADES["feathers"], zones=[("vane", tint(hair, .55), SHADES["feathers"], None)], lining=self.tones["second"]), {chain.bones[-1]: 1.0}, hair, open_edge=True, vane=np.tile(self._vane(), count))
        elif kind == "fish":
            tall = f.long * (.30 if f.face["like"] != "whale" else .26)
            leaf = np.array([(0, .05), (.35, .32), (.80, .86), (1.0, 1.0), (.82, .62), (.62, .20), (.58, 0), (.62, -.20), (.82, -.62), (1.0, -1.0), (.80, -.86), (.35, -.32), (0, -.05)])
            up = np.array((0, 0, 1.0)) if f.face["like"] != "whale" else np.array((1.0, 0, 0))
            points = end - way * tall * .35 + np.outer(leaf[:, 0] * tall, way) + np.outer(leaf[:, 1] * tall, up)
            middle = len(points)
            points = np.concatenate([points, [end + way * tall * .15]])
            faces = [(i, (i + 1) % middle, middle) for i in range(middle)]
            self._part("tail fin", points, faces, self.matt("fin", hair, SHADES["scales"], lining=hair), {chain.bones[-1]: 1.0}, hair, open_edge=True, smooth=False)
        elif kind == "stinger":
            one = self._spike(end - way * .03, end + way * long * .16 + (0, 0, long * .05), f.tail_thick * 1.1, bow=np.array((0, 0, long * .05)), n=10, rows=9)
            bulb = skin(lambda p: ball(p, end, (f.tail_thick * 1.6,) * 3), end - f.tail_thick * 2, end + f.tail_thick * 2, f.tail_thick / 4)
            self._part("sting", *self.join([one, (bulb[0], bulb[1].tolist())]), self.matt("spine", hair, HORN_SHADE, shine=.4), {chain.bones[-1]: 1.0}, hair)
        if f.stance == "swimmer":
            self._fins()

    def _blade(self):
        """The flat point at the end of a dragon's tail."""
        f = self.frame
        chain = next(c for c in f.chains if c.part == "tail")
        end, way, size = chain.spots[-1], unit(chain.spots[-1] - chain.spots[-2]), f.tail_length * .10
        leaf = np.array([(-.3, .10), (.10, .62), (.30, .70), (.75, .34), (1.5, 0), (.75, -.34), (.30, -.70), (.10, -.62), (-.3, -.10)])
        up = unit(np.cross(way, (1.0, 0, 0)))
        flat_ = end + np.outer(leaf[:, 0] * size, way) + np.outer(leaf[:, 1] * size, (1.0, 0, 0))
        n = len(leaf)
        points = np.concatenate([flat_, [end + way * size * .4 + up * size * .16], [end + way * size * .4 - up * size * .16]])
        faces = [(i, (i + 1) % n, n) for i in range(n)] + [((i + 1) % n, i, n + 1) for i in range(n)]
        self._part("tail blade", points, faces, self.matt("spine", self.tones["accent"], HORN_SHADE, shine=.4), {chain.bones[-1]: 1.0}, self.tones["accent"], smooth=False)

    def _fins(self):
        """Fins at the sides and on the back of a swimmer."""
        f = self.frame
        tone = self.tones["second"]
        x, y, z = f.shoulder
        long = f.long * .24
        leaf = np.array([(0, 0), (.35, -.10), (.85, .30), (1.0, .62), (.72, .66), (.35, .52), (0, .34)])
        points = np.array([(x + a * long * .80, y + b * long, z - a * long * .42) for a, b in leaf])
        faces = [tuple(range(len(leaf)))]
        for sign, name in ((1, "left"), (-1, "right")):
            shape = (points, faces) if sign > 0 else self.mirror((points, faces))
            self._part(f"{name} fin", *shape, self.matt("fin", tone, SHADES["scales"], lining=tone), {"chest": 1.0}, tone, open_edge=True, smooth=False)
        if self.design["back"] == "none":
            path, out, way = self._spine_line(9, .38, .55)
            tall = f.long * .12 * np.sin(np.linspace(.15, 1, 9) * np.pi) ** .8
            tip = path + out * tall[:, None] + way * (tall * .8)[:, None]
            points = np.concatenate([path - out * .01, tip])
            self._part("back fin", points, [(i, i + 1, 9 + i + 1, 9 + i) for i in range(8)], self.matt("fin", tone, SHADES["scales"], lining=tone), {"spine": .5, "chest": .5}, tone, open_edge=True, smooth=False)

    # --- feathers and wings ---

    # --- things it wears ---

    def _wear(self):
        d, f = self.design, self.frame
        neck = next(c for c in f.chains if c.part == "neck")
        tone = self.tones["outfit"]
        metal = (.60, .50, .28, 1)
        at, way = np.asarray(neck.spots[0]) * .45 + np.asarray(neck.spots[min(1, len(neck.spots) - 1)]) * .55, unit(neck.spots[1] - neck.spots[0])
        thick = float(np.interp(.5, (0, 1), neck.thick[:2]))
        if "collar" in d["wear"] or "scarf" in d["wear"]:
            scarf = "scarf" in d["wear"]
            rows = []
            side = np.array((1.0, 0, 0))
            other = np.cross(way, side)
            a = np.linspace(0, 2 * np.pi, 33)[:-1]
            ring = at + np.outer(np.cos(a), side) * thick + np.outer(np.sin(a), other) * thick
            # Push the ring onto the skin.
            for _ in range(40):
                deep = self.solid(split(ring))
                out = unit(ring - at - np.outer((ring - at) @ way, way))
                ring = ring + out * np.clip(-deep + .004, -.02, .02)[:, None]
            out = unit(ring - at)
            tall, fat = (.030, .010) if not scarf else (.052, .030)
            tall, fat = tall * thick / .10, fat * thick / .10
            for b in np.linspace(0, 2 * np.pi, 9)[:-1]:
                wobble = 1 + (.18 * np.sin(a * 5 + b) if scarf else 0)
                rows.append(ring + way * (math.cos(b) * tall) + out * ((math.sin(b) * fat + fat * .6) * wobble)[:, None] if scarf else ring + way * (math.cos(b) * tall) + out * (math.sin(b) * fat + fat * .5))
            points = np.stack(rows, 1).reshape(-1, 3)
            i, j = np.meshgrid(np.arange(32), np.arange(8), indexing="ij")
            faces = np.stack([i * 8 + j, ((i + 1) % 32) * 8 + j, ((i + 1) % 32) * 8 + (j + 1) % 8, i * 8 + (j + 1) % 8], -1).reshape(-1, 4)
            if (facing(points, faces) * (points - np.repeat(ring, 8, 0))).sum(1).mean() < 0:
                faces = faces[:, ::-1]
            bones = {"neck": .5, "chest": .5} if self.stance != "serpent" else {"neck": 1.0}
            self._part("scarf" if scarf else "collar", points, faces, self.matt("wear", tone, DARK_SHADE, rim=.12), bones, tone)
            if scarf:
                t = np.linspace(0, 1, 16)
                back = ring[int(np.argmax(ring[:, 1] + .3 * ring[:, 0]))]
                paths = [bend((0, .3, 1), np.array([back, back + (s * .03, .10, .01), back + (s * .06, .34 * f.long / .8, -.16)]), t) for s in (.4, 1.4)]
                half = np.stack([np.interp(t, (0, .2, 1), (.6, 1, 1.25)) * .036 * thick / .10] * 2)
                self._swing("scarf ends", paths, half, half * .10 + .001, np.tile((0, 0, 1.0), (2, 16, 1)), "neck", self.matt("wear", tone, DARK_SHADE, rim=.12), tone, firm=(1, .72, .40, .24, .16, .11, .08, .06))
            else:
                tag = ring[int(np.argmin(ring[:, 2] + ring[:, 1] * .6))]
                points, faces = skin(lambda p: ball(p, tag + (0, -.006, -.026 * thick / .1), (.015 * thick / .1, .005, .018 * thick / .1)), tag - .05, tag + .05, .004)
                self._part("tag", points, faces, self.matt("metal", metal, (.55, .48, .50, 1), shine=1), bones, metal)
        if "armour" in d["wear"]:
            self._armour(tone, metal)

    def _armour(self, tone, metal):
        """Plates that sit on the skin: chest or back, and shoulders."""
        f = self.frame
        if self.upright:
            chest = f.middle + f.long * .18
            zones = [("breast", (0, 0, chest), lambda p: np.minimum(np.minimum(p[:, 2] - (chest - .13), chest + .16 - p[:, 2]), .30 - np.abs(p[:, 0])), {"chest": .85, "spine": .15})]
        else:
            y0 = f.trunk[2][0] if f.trunk else -.2
            zones = [("back plate", None, lambda p: np.minimum(np.minimum(p[:, 1] - (y0 - .02), y0 + .62 * f.long - p[:, 1]), p[:, 2] - f.middle - .01), None)]
        for name, _, inside, weights in zones:
            grow = .014
            low = np.array((-.5, -f.long, 0)) if not self.upright else np.array((-.4, -.3, f.middle - .3))
            high = -low * (1, 1, 0) + (0, 0, f.middle + .5)
            body = [part for key, part, _ in self.parts if key in ("trunk",)]
            points, faces = skin(lambda p: body[0]((np.abs(p[0]), p[1], p[2])) - grow, low, high, self.CELL * 1.2, even=True)
            value = inside(points)
            points, faces, edge = cut(points, faces, value, value)
            both, solid, _ = thicken(points, faces, .012)
            self._part(name, both, solid, self.matt("armour", tone, SHADES["metal"], zones=[("rim", metal, HORN_SHADE, None)], shine=.8, rim=.3), weights or self.weights(both), tone, rim=np.tile(.016 - edge, 2))
        for side, sign in (("left", 1), ("right", -1)):
            if f"{side}UpperArm" not in f.joints:
                continue
            at = np.array(f.joints[f"{side}UpperArm"]) * (1, 1, 1)
            size = f.limb * (.090 if self.upright else .125)
            centre = at + np.array((sign * size * .22, 0, size * .28))
            points, faces = skin(lambda p: np.maximum(ball(p, centre, (size * 1.02, size * 1.05, size * .95)), -(p[2] - centre[2] + size * .30)), centre - size * 1.2, centre + size * 1.2, size / 11)
            self._part(f"{side} pauldron", points, faces, self.matt("armour", tone, SHADES["metal"], zones=[("rim", metal, HORN_SHADE, None)], shine=.8, rim=.3), {f"{side}UpperArm": .55, "chest": .45}, tone, rim=size * -.10 - (points[:, 2] - centre[2]))

    # --- movement ---

    def solve(self, pose, aim=None):
        self.pose = pose
        if self.upright:
            return super().solve(pose, aim)
        return self._beast(pose, aim)

    def _beast(self, p, aim):
        rest, turns, places, L = self.rest, {}, {}, self.leg
        f = self.frame
        root = turned(UP, p["turn"]) @ turned(LEFT, p["pitch"])
        middle = UP * L
        origin = middle + toward(p["side"] / max(.2, self.scale), 0, p["up"] * L)
        whole = root @ turned(UP, p["hip_yaw"]) @ turned(LEFT, p["lean"]) @ turned(FORWARD, -p["hip_roll"])

        def child(name, turn):
            parent = f.parents[name]
            places[name] = places[parent] + turns[parent] @ (rest[name] - rest[parent])
            turns[name] = turn
        turns["hips"] = whole @ turned(LEFT, -p["arch"] * .5) @ turned(UP, -p["bend"] * .5)
        places["hips"] = origin + root @ (rest["hips"] - middle + toward(*p["hips"]) * L)
        spine = whole @ turned(FORWARD, -p["twist"] * .5)
        chest = whole @ turned(LEFT, p["arch"] * .5) @ turned(UP, p["bend"] * .5) @ turned(FORWARD, -p["twist"])
        head = root @ turned(UP, p["hip_yaw"] * .5 + p["look"] + p["bend"] * .3) @ turned(LEFT, p["nod"]) @ turned(FORWARD, p["tilt"])
        if self.stance == "serpent":
            self._coil(p, turns, places, origin, root, aim[1] if aim and aim[0] == "tail" else None)
        else:
            child("spine", spine)
            child("chest", chest)

        def neck(crane):
            names = [*f.necks, "head"]
            base = turns[f.parents["neck"]] if self.stance != "serpent" else turns[f.coils[0]]
            for i, name in enumerate(names):
                g = (i + 1) / len(names)
                parent = f.parents[name]
                places[name] = places[parent] + turns[parent] @ (rest[name] - rest[parent])
                bow = base @ turned(UP, p["look"] * .55 * g) @ turned(LEFT, -crane * (1.35 - .35 * g))
                turns[name] = head if name == "head" else bow.slerp(head, .30 * g)
        neck(p["crane"])
        if aim and aim[0] == "jaw" and p["aim"]:
            # Bite at the right height: bend the neck until the mouth is there.
            best, goal = p["crane"], aim[1]
            for shift in (48, 24, 12, 6, 3, 1.5, .75):  # up is always higher, so halving finds it
                best += shift if self._mouth_point(turns, places).z < goal else -shift
                neck(best)
            neck(p["crane"] + (best - p["crane"]) * p["aim"])
        ground = UP * -L

        def leg(names, slot, pole, foot_pitch, sign, last):
            """Two long bones to the ankle, then the foot below it."""
            upper, lower, ankle, foot = names
            child(upper, turns[f.parents[upper]])
            offset = p[slot]
            free = min(1, max(0, offset[2] / .16, abs(p["pitch"]) / 40))
            target = origin + root @ (ground + rest[foot] + toward(offset[0] * sign, offset[1], offset[2]) * L)
            if aim and aim[0] == slot and p["aim"]:
                target.z += (aim[1] - target.z) * p["aim"]
            below = rest[foot] - rest[ankle]
            pitch = foot_pitch(free)
            swing = root @ turned(UP, p["hip_yaw"] * .4) @ turned(LEFT, pitch)
            start = places[upper]
            first, second = (rest[lower] - rest[upper]).length, (rest[ankle] - rest[lower]).length
            pole = root @ turned(UP, p["hip_yaw"] * .6) @ pole
            goal = target - swing @ below
            joint, tip = reach(start, goal, first, second, pole)
            for bone, begin, stop, nxt in ((upper, start, joint, lower), (lower, joint, tip, ankle)):
                turns[bone] = (framed(stop - begin, pole) @ framed(rest[nxt] - rest[bone], Vector((0, 1 if pole_back else -1, 0))).transposed()).to_quaternion()
                places[bone] = begin
            places[ankle], turns[ankle] = tip, swing
            places[foot] = tip + swing @ below
            level = root @ turned(UP, p["hip_yaw"] * .5 + sign * p["ly" if sign > 0 else "ry"])
            turns[foot] = level.slerp(swing @ turned(LEFT, 26 * free), free)
            if last:
                places[last] = places[foot] + turns[foot] @ (rest[last] - rest[foot])
                turns[last] = turns[foot] if free > .5 else level
        for side, sign, front, back, toes in (("left", 1, "lh", "lf", "lt"), ("right", -1, "rh", "rf", "rt")):
            if self.stance == "four_legs":
                pole_back = True
                hang = 62 * p["curl"]
                leg([side + n for n in ("UpperArm", "LowerArm", "Hand", "Paw")], front, Vector((sign * .10, 1, .10)), lambda free: hang * free - (1 - p["curl"]) * 62 * free, sign, None)
            if self.stance in ("four_legs", "bird"):
                pole_back = False
                leg([side + n for n in ("UpperLeg", "LowerLeg", "Hock", "Foot")], back, Vector((sign * .14, -1, .10)), lambda free, toes=toes: p[toes] * (.5 + .5 * free) + (18 * free if self.stance == "bird" else 0), sign, side + "Toes")
            if self.stance == "floating":
                self._float_arm(side, sign, p, turns, places)
        return turns, places

    def _float_arm(self, side, sign, p, turns, places):
        rest = self.rest
        for name, parent, turn in ((f"{side}UpperArm", "chest", turned(FORWARD, sign * (10 + 40 * p["spread"] + .5 * p["flap"])) @ turned(LEFT, -30 * p["jaw"])), (f"{side}LowerArm", f"{side}UpperArm", turned(LEFT, -20 - 30 * p["jaw"])), (f"{side}Hand", f"{side}LowerArm", turned(LEFT, -14))):
            places[name] = places[parent] + turns[parent] @ (rest[name] - rest[parent])
            turns[name] = turns[parent] @ turn

    def _coil(self, p, turns, places, origin, root, strike=None):
        """A snake's body as one curve: the front third rises, the rest winds over the ground. strike: how high the tail hits."""
        f, L = self.frame, self.leg
        yaw = turned(UP, p["hip_yaw"])
        path = []
        t = self.clock
        count = len(f.coils)
        for i, name in enumerate(f.coils):
            g = i / (count - 1)
            x, y, z = f.spots[i]
            low = min(1, g / .36)
            amount = (.42 + .20 * p["wave"]) * f.long * .20 * low ** 1.4 * (1 - .30 * g)
            side = amount * math.sin(g * 9.0 - t * (1.2 + 3.2 * p["wave"]) + .6) + p["bend"] / 100 * f.long * (g - .3) ** 2 + math.radians(p["wag"]) * max(0, g - .5) * f.long * .6
            shrink = .74 - .08 * p["wave"]
            raised = 1 - low
            forward = p["hips"][1] * L * (raised * 1.15 + .10)
            up = z + p["hips"][2] * L * raised + math.sin(math.radians(-p["lean"])) * raised * .45
            path.append(Vector((side + p["hips"][0] * L * raised, y * (shrink if y > 0 else 1) - forward, max(f.width[i] * .96, up + p["up"] * L * raised ** .6))))
        if strike is not None:
            lift = (strike - path[-1].z) * p["aim"]
            path = [v + UP * lift * max(0, i / (count - 1) - .5) ** 2 * 4 for i, v in enumerate(path)]
        world = [origin - UP * L * (1 + p["up"]) + root @ (yaw @ v) for v in path]
        for i, name in enumerate(f.coils):
            a, b = (world[i], world[i + 1]) if i < count - 1 else (world[i - 1], world[i])
            c, d = (f.spots[i], f.spots[i + 1]) if i < count - 1 else (f.spots[i - 1], f.spots[i])
            turns[name] = (framed(b - a, root @ UP if abs((b - a).normalized().z) < .8 else root @ Vector((0, 1, 0))) @ framed(Vector(d) - Vector(c), UP if abs(Vector(np.subtract(d, c)).normalized().z) < .8 else Vector((0, 1, 0))).transposed()).to_quaternion()
            places[name] = world[i]

    def _mouth_point(self, turns=None, places=None):
        turns, places = turns or self.turns, places or self.places
        m, f = self.frame.face, self.frame
        tip = Vector(f.out((0, -(m["start"] + m["long"] * .92), m["mouth"][0] - m["drop"] * .5))) - self.rest["head"]
        return places["head"] + turns["head"] @ tip

    clock = 0.0  # body time, which stands still at a hit. The shot sets it

    def tip(self, limb):
        """The place of the part that strikes, in the world."""
        if limb == "jaw":
            return self.world @ self._mouth_point()
        if limb == "tail":
            return self.point(self.frame.tail[-1] if self.frame.tail else self.frame.coils[-1] if self.stance == "serpent" else "hips")
        if limb == "wing":
            return self.point("chest", (self.frame.shoulder[0] + self.frame.span * .9, 0, .1))
        if self.stance == "four_legs":
            return self.point({"lh": "leftPaw", "rh": "rightPaw", "rf": "rightFoot"}[limb])
        return super().tip(limb)

    def elbow(self, limb):
        if self.upright:
            return super().elbow(limb)
        if limb == "jaw":
            return self.point("neck")
        if limb == "tail":
            names = self.frame.tail or getattr(self.frame, "coils", None) or ["chest", "hips"]
            return self.point(names[len(names) * 2 // 3])
        if limb == "wing":
            return self.point("chest")
        return self.point({"lh": "leftLowerArm", "rh": "rightLowerArm", "rf": "rightHock"}[limb])

    def mark(self, name):
        """Where a blow lands on this body, and how far in front of that point the skin is."""
        f, m, s = self.frame, self.frame.face, self.scale
        if name in ("head", "guard") and not (self.upright and name == "guard"):
            return self.head_point(), (m["d"] * .72 if self.stance != "four_legs" else m["d"] * .5 + m["long"] * .75) * s  # a long face is met at the muzzle
        if self.upright:
            if name == "guard":
                return max((self.point("leftHand"), self.point("rightHand")), key=lambda hand: (hand - self.point("hips")).length), .02 * s
            return self.point({"chest": "chest", "knee": "leftLowerLeg"}[name]), {"chest": .10 * self.design["bulk"], "knee": .05}[name] * s
        if name == "knee" and self.stance == "four_legs":
            return self.point("leftPaw"), .06 * f.limb * s  # the paw stands farther forward than the leg above it
        if name == "knee" and self.stance == "bird":
            return self.point("leftHock"), .03 * s
        if self.stance == "serpent":
            return self.point(f.coils[1 if name == "chest" else 3]), f.thick * s
        base = self.point("neck")
        return base, f.nape[0] * .8 * s

    def point(self, role, offset=(0, 0, 0)):
        """Cameras and fights ask for the bones of a person. A creature answers with what it has there."""
        if role not in self.places:
            role = {"leftHand": "chest", "rightHand": "chest", "leftLowerLeg": "hips", "rightFoot": "hips", "leftLowerArm": "chest", "rightLowerArm": "chest", "rightLowerLeg": "hips"}.get(role, "spine")
        return super().point(role, offset)

    def head_point(self):
        return super().point("head", self._head_middle)

    def _dynamic(self, face, t, wind):
        """Jaw, ears and tail: the parts no pose places exactly."""
        p, turns, places, rest, f = self.pose, self.turns, self.places, self.rest, self.frame
        talk = min(1, sum(face["mouth"].values()))
        opened = max(p.get("jaw", 0), talk * .75, face.get("gap", 0) * .8 if self.upright else face.get("gap", 0) * .4)
        places["jaw"] = places["head"] + turns["head"] @ (rest["jaw"] - rest["head"])
        axis = Vector(f.look[:, 0])
        turns["jaw"] = turns["head"] @ Quaternion(axis, math.radians(27 * opened))
        if "leftEar" in rest:
            mood = p.get("ears", {"hurt": -1, "fight": -.7, "hard_brows_tight_mouth": -.7, "low_brows_eyes_down": -.8, "wide_eyes": .8, "smile_soft_eyes": .4}.get(face["face"], 0))
            flick = max(0, math.sin(t * 2.1) - .93) * 9
            for side, sign in (("left", 1), ("right", -1)):
                name = f"{side}Ear"
                places[name] = places["head"] + turns["head"] @ (rest[name] - rest["head"])
                swing = 28 * mood + (18 * flick if sign > 0 else 0)
                if self.design["ears"] in ("floppy", "elephant", "fin", "elf"):
                    turns[name] = turns["head"] @ turned(UP, sign * (14 * mood + 6 * math.sin(t * 1.7 + sign))) @ turned(FORWARD, sign * 7 * mood)
                else:
                    turns[name] = turns["head"] @ turned(LEFT, swing if mood > 0 else swing * 1.5) @ turned(FORWARD, sign * (-12 * min(0, mood)))
        if self.upright:
            for side in ("left", "right"):
                toes, foot = f"{side}Toes", f"{side}Foot"
                places[toes], turns[toes] = places[foot] + turns[foot] @ (rest[toes] - rest[foot]), turns[foot]
        if not f.tail:
            return
        names = f.tail
        raise_ = p.get("tail", 0)
        wag = p.get("wag", 10 * math.sin(t * 2.2))
        base = turns["hips"]
        spots, at, turn = [Vector((0, 0, 0))], Vector((0, 0, 0)), Quaternion()
        count = len(names) - 1
        for i in range(count):
            g = (i + 1) / count
            wave = 7 * math.sin(t * 2.6 - i * .8)
            turn = turn @ Quaternion((1, 0, 0), math.radians(raise_ * 1.7 / count * (1.4 - .8 * g))) @ turned(UP, (wag * 1.6 + wave) / count)
            at = at + turn @ (rest[names[i + 1]] - rest[names[i]])
            spots.append(at)
        root = places["hips"] + base @ (rest[names[0]] - rest["hips"])
        if not hasattr(self, "tail_strands"):
            firm = np.linspace(.96, .34 if self.design["tail"] not in ("thick", "fish") else .52, count + 1)
            firm[:2] = 1
            self.tail_strands = Strands(np.array(spots)[None], firm[None], heavy=.10, slow=.16)
        self.tail_strands.rest = np.array(spots)[None]
        matrix = np.array((self.world.to_quaternion() @ base).to_matrix())
        now = self.tail_strands.move(matrix, np.array(self.world @ root), self.scale, t, wind * .3, [])[0]
        inverse = self.world.inverted()
        local = [inverse @ Vector(v) for v in now]
        carried = base
        for i, name in enumerate(names):
            a, b = (local[i], local[i + 1]) if i < count else (local[i - 1], local[i])
            c, e = (rest[names[i]], rest[names[i + 1]]) if i < count else (rest[names[i - 1]], rest[names[i]])
            was = carried @ (e - c).normalized()
            carried = was.rotation_difference((b - a).normalized()) @ carried
            turns[name], places[name] = carried, local[i]

    def show(self, face, t, wind=.35):
        self._dynamic(face, t, wind)
        super().show(face, t, wind)

    def flow(self, t, heading, wind):
        self._swings_now(t, wind)
        if self.wing_kind != "none":
            self._wings_now(t)

    def restart(self):
        super().restart()
        self.wing_last = None
        for swing in getattr(self, "swinging", ()):
            swing["strands"].restart()
        if hasattr(self, "tail_strands"):
            self.tail_strands.restart()
