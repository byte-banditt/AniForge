"""What people and creatures share: horns, animal ears, wings, tufts, and hair that arrives late.

Whoever uses it has a `frame` with the measurements of the head, a `design`, and `tones`.
"""

import math

import bpy
import numpy as np
from mathutils import Vector

import look
from anatomy import unit
from look import mesh_object, move_points, tint
from paint import DARK_SHADE, SKIN_SHADE, line, paint, warm
from people import FORWARD, LEFT, UP, Body, turned
from sculpt import Strands, bend, between, facing, lock, lock_faces, thicken

SHADES = {"skin": (.68, .60, .72, 1), "fur": (.62, .56, .70, 1), "feathers": (.60, .60, .76, 1), "scales": (.50, .54, .70, 1), "stone": (.55, .55, .68, 1), "metal": (.42, .46, .62, 1)}
HORN_SHADE = (.62, .52, .56, 1)


def facing_any(points, faces):
    """The direction of every point of a mesh with faces of any size."""
    three = np.array([(f[0], f[i], f[i + 1]) for f in faces for i in range(1, len(f) - 1)])
    return facing(points, three)


class Features:
    upright = metal = False
    wing_kind = "none"

    def matt(self, name, colour, shade=DARK_SHADE, **more):
        name = f"{self.id} {name}"
        return bpy.data.materials.get(name) or paint(name, colour, shade, **more)

    def tie(self, thing, weights, outline=True, open_edge=False, tone=None):
        """Fine steps of weight, and an outline in a dark tone of the thing itself."""
        count = len(thing.data.vertices)
        for name, values in weights.items():
            group = thing.vertex_groups.new(name=name)
            steps = np.round(np.broadcast_to(values, count) * 100).astype(int)
            for size in np.unique(steps[steps > 0]):
                group.add(np.flatnonzero(steps == size).tolist(), size / 100, "REPLACE")
        Body.dress(self, thing, {}, outline, open_edge)
        if outline:
            ink = line(f"{self.id} line", tone or self.tones["main"])
            for number, one in enumerate(thing.data.materials):
                if one == look.ink():
                    thing.data.materials[number] = ink
        return thing

    def _part(self, name, points, faces, material, weights, tone, outline=True, open_edge=False, smooth=True, **attributes):
        if self.cover == "stone" and material in getattr(self, "rocks", ()):
            points = np.asarray(points, float)
            points = points + facing_any(points, faces) * (self.large * .030 * (np.sin(points[:, 0] * 31 + points[:, 2] * 17) * np.sin(points[:, 1] * 27 + 1) + np.sin(points[:, 2] * 23 - points[:, 1] * 12)))[:, None]
        thing = mesh_object(f"{self.id} {name}", points, faces, material, attributes=attributes, where=self.where, smooth=smooth)
        return self.tie(thing, weights, outline, open_edge, tone)

    def _spike(self, root, tip, thick, bow=(0, 0, 0), n=9, rows=7, flat_=1.0, ends=.04):
        """A horn, claw or tooth: a round cone that may be bent and flattened. Returns points and faces."""
        root, tip, bow = (np.asarray(v, float) for v in (root, tip, bow))
        t = np.linspace(0, 1, rows)[:, None]
        path = root + (tip - root) * t + bow * (4 * t * (1 - t))
        way = unit(np.gradient(path, axis=0))
        side = unit(np.cross(way, np.where(np.abs(way[:, 2:3]) > .9, (0, 1.0, 0), (0, 0, 1.0))))
        other = np.cross(way, side)
        a = np.linspace(0, 2 * np.pi, n, endpoint=False)
        size = thick * ((1 - t) * (1 - ends) + ends)
        points = (path[:, None] + side[:, None] * (np.cos(a)[None, :, None] * size[:, None]) + other[:, None] * (np.sin(a)[None, :, None] * size[:, None] * flat_)).reshape(-1, 3)
        r, i = np.meshgrid(np.arange(rows - 1), np.arange(n), indexing="ij")
        j = (i + 1) % n
        faces = np.stack([r * n + i, r * n + j, (r + 1) * n + j, (r + 1) * n + i], -1).reshape(-1, 4).tolist()
        return points, [tuple(f) for f in faces] + [tuple(reversed(range(n))), tuple(range((rows - 1) * n, rows * n))]

    @staticmethod
    def join(shapes):
        points, faces, count = [], [], 0
        for p, f in shapes:
            points.append(np.asarray(p, float))
            faces += [tuple(int(i) + count for i in face) for face in f]
            count += len(p)
        return np.concatenate(points), faces

    @staticmethod
    def mirror(shape):
        points, faces = shape
        return np.asarray(points) * (-1, 1, 1), [tuple(reversed(f)) for f in faces]

    @staticmethod
    def _disc(at, way, a, b, n=14):
        """A flat spot on the surface."""
        way = unit(way)
        u = unit(np.cross((0, 0, 1.0), way))
        v = np.cross(way, u)
        t = np.linspace(0, 2 * np.pi, n, endpoint=False)
        points = at + way * .0014 + np.outer(np.cos(t) * a, u) + np.outer(np.sin(t) * b, v)
        return points, [tuple(range(n))]

    def _tufts(self, name, specs, bone, tone, mirror=None, droop=.25):
        """Short pointed locks. specs: root, direction, length, half width, outside."""
        paths, half, outs = [], [], []
        for root, way, long, wide, out in specs:
            t = np.linspace(0, 1, 10)[:, None]
            paths.append(np.asarray(root) + np.asarray(way) * long * t + np.array((0, 0, -1.0)) * long * droop * t ** 2)
            half.append(wide * bend((0, .25, .6, 1), (.75, 1, .72, .02), t[:, 0]))
            outs.append(np.tile(out, (10, 1)))
        shape = lock(np.stack(paths), np.stack(half), np.stack(half) * .34 + .0006, np.stack(outs), 9)
        points, faces = shape.reshape(-1, 3), lock_faces(len(specs), 10, 9)
        material = self.matt(f"tuft {name}", tone, SHADES["fur"], rim=.1)
        weights = bone if isinstance(bone, dict) else {bone: 1.0}
        self._part(name, points, faces, material, weights, tone)
        if mirror:
            self._part(f"{name} right", *self.mirror((points, faces)), material, {mirror: 1.0}, tone)

    def _swing(self, name, paths, half, thick, outs, bone, material, tone, firm=(1, .92, .62, .36, .22, .15, .11, .08), solids=None, across=9, sharp=1.5):
        """Locks that hang from a bone and arrive late. paths: locks x 16 x 3, at rest."""
        paths = np.asarray(paths, float)
        n, rows = paths.shape[:2]
        shape = lock(paths, half, thick, outs, across, sharp)
        thing = mesh_object(f"{self.id} {name}", shape.reshape(-1, 3), lock_faces(n, rows, across), material, where=self.where)
        look.add_outline(thing)
        self.outlined.append(thing)
        ink = line(f"{self.id} {name} line", tone)
        for number, one in enumerate(thing.data.materials):
            if one == look.ink():
                thing.data.materials[number] = ink
        origin = np.array(self.rest[bone])
        few = (paths - origin)[:, np.linspace(0, rows - 1, 8).round().astype(int)]
        table = between(8, rows)
        self.swinging.append(dict(thing=thing, bone=bone, strands=Strands(few, np.tile(firm, (n, 1))), table=table, detail=paths - origin - table @ few, half=np.asarray(half), thick=np.asarray(thick), outs=np.asarray(outs), across=across, sharp=sharp, solids=solids or self._solid_rods))

    def _animal_ears(self):
        d, f, m, kind = self.design, self.frame, self.frame.face, self.design["ears"]
        if kind == "none":
            return
        size = m["h"] * 1.0 * d["ear_size"]
        # Each ear is a leaf: height, half width, how it leans (outwards, backwards), how deep the shell is, where it is widest.
        tall, wide, out, back, deep, belly = {"pointed": (1.05, .44, .24, .10, .36, .22), "round": (.62, .44, .40, .06, .34, .55), "long": (2.35, .33, .16, .34, .34, .55), "floppy": (1.25, .42, 1.0, .1, .30, .55), "horse": (.92, .27, .16, -.02, .60, .40),
                                              "fin": (1.25, .46, .95, .85, .12, .45), "elephant": (2.0, 1.05, .98, .62, .12, .50), "elf": (1.15, .24, .92, .62, .30, .25)}[kind]
        tall, wide = tall * size, wide * size
        rows, across = 15, 11
        t, s = np.linspace(0, 1, rows), np.linspace(-1, 1, across)
        width = wide * bend((0, belly * .5, belly, .8, 1), (.62, .92, 1.0, .52 if kind in ("pointed", "horse", "elf", "fin") else .78, .03), t) if kind != "round" else wide * np.sqrt(np.clip(1 - (1.55 * t - .55) ** 2, .0004, 1))
        up = unit(np.array((out, back, 1.0 if kind not in ("floppy", "elephant") else .15)))
        side = unit(np.cross(up, (0, -1.0, 0)) * -1)
        if kind in ("fin", "elephant", "elf"):
            side = unit(np.array((0, -.35, 1.0)) if kind != "elephant" else np.array((0, .1, 1.0)))
            up = unit(up - side * (up @ side))
        front = np.cross(side, up)
        front = front if front[1] < 0 else -front
        spine = np.outer(t * tall, up)
        if kind == "floppy":
            spine = np.stack([wide * .25 + tall * .30 * np.sin(np.minimum(t * 2.4, 1) * np.pi / 2), np.full(rows, 0) - .10 * tall * t, tall * (.12 * np.sin(t * 2.5) - .92 * t ** 1.4)], 1)
            side, front = np.array((0, -1.0, .1)), np.array((1.0, 0, .3))
        elif kind == "elephant":
            spine = spine + np.outer(-.45 * tall * t ** 1.5, (0, 0, 1.0))
        elif kind in ("pointed", "long", "horse"):
            spine = spine + np.outer(.06 * tall * np.sin(t * np.pi), front)
        cup = 1 - s[None] ** 2
        grid = spine[:, None] + side * (s[None, :, None] * width[:, None, None]) - front * (cup * (width * deep)[:, None])[..., None]
        root = np.array(f.joints["leftEar"])
        grid = grid @ f.look.T + root - f.look @ up * size * .10
        i, j = np.meshgrid(np.arange(rows - 1), np.arange(across - 1), indexing="ij")
        faces = np.stack([i * across + j, i * across + j + 1, (i + 1) * across + j + 1, (i + 1) * across + j], -1).reshape(-1, 4)
        points = grid.reshape(-1, 3)
        if (facing(points, faces) @ (f.look @ front)).mean() < 0:
            faces = faces[:, ::-1]
        inner = warm(self.tones["second"], 1.0, .72, .70) if self.cover in ("fur", "skin") else self.tones["second"]
        edge = np.minimum((1 - np.abs(np.tile(s, rows))) * np.repeat(width, across), np.repeat((1 - t) * tall, across)) - .16 * wide
        both, solid, _ = thicken(points, faces, .0045 * max(1, size / .1))
        count = len(points)
        tone = self.tones["mark"] if self.design["markings"] == "points" else self.tones["main"]
        if kind == "fin":
            tone, inner = self.tones["second"], self.tones["second"]
        material = self.matt("ear", tone, SHADES[self.cover], zones=[("inner", inner, SKIN_SHADE, None)], rim=.1)
        marks = np.concatenate([edge, np.full(count, -1.0)])
        self._part("left ear", both, solid, material, {"leftEar": 1.0}, tone, inner=marks)
        mirrored = self.mirror((both, solid))
        self._part("right ear", *mirrored, material, {"rightEar": 1.0}, tone, inner=marks)
        if self.cover == "fur" and kind in ("pointed", "long", "horse"):  # a tuft at the root
            self._tufts("ear hair", [(grid[1, 5] + f.look @ (np.array((k * .10, 0, 0)) * size), f.look @ unit(np.array((.10 + k * .5, -.4, 1.0))), .42 * size, .075 * size, f.look @ front) for k in (-.6, .1, .7)], "leftEar", inner, mirror="rightEar")

    def _horns(self):
        d, f, m, kind = self.design, self.frame, self.frame.face, self.design["horns"]
        if kind == "none":
            return
        size, tone = m["h"] * d["horn_size"], self.tones["accent"]
        w, deep, h = m["w"], m["d"], m["h"]
        shapes = []

        def curve(spots, thick, ends=.05, rings=True, n=12, rows=22):
            spots = np.asarray(spots, float)
            path = bend(np.linspace(0, 1, len(spots)), spots, np.linspace(0, 1, rows))
            t = np.linspace(0, 1, rows)
            size_ = thick * ((1 - t) ** .8 * (1 - ends) + ends)
            if rings:
                size_ = size_ * (1 + .07 * np.sin(t * 46) * (t < .8))
            way = unit(np.gradient(path, axis=0))
            helper = np.where(np.abs(way[:, :1]) > .9, (0, 1.0, 0), (1.0, 0, 0))
            side = unit(np.cross(way, helper))
            other = np.cross(way, side)
            a = np.linspace(0, 2 * np.pi, n, endpoint=False)
            points = path[:, None] + side[:, None] * (np.cos(a)[None, :, None] * size_[:, None, None]) + other[:, None] * (np.sin(a)[None, :, None] * size_[:, None, None])
            r, i = np.meshgrid(np.arange(rows - 1), np.arange(n), indexing="ij")
            j = (i + 1) % n
            faces = np.stack([r * n + i, r * n + j, (r + 1) * n + j, (r + 1) * n + i], -1).reshape(-1, 4).tolist()
            return f.out(points.reshape(-1, 3)), [tuple(x) for x in faces] + [tuple(reversed(range(n))), tuple(range((rows - 1) * n, rows * n))]
        if kind == "single":
            k = -.62 * deep
            shapes = [curve([(0, k, .66 * h), (0, k - .55 * size, .66 * h + 1.1 * size), (0, k - 1.0 * size, .66 * h + 2.2 * size)], .20 * size, .03)]
        else:
            root = np.array((w * .52, -deep * .02, h * .82))
            spots = {"short": [(0, 0, 0), (.16, -.05, .40), (.22, -.12, .80)],
                     "curved": [(0, 0, 0), (.42, .05, .22), (.72, -.05, .62), (.62, -.30, 1.10)],
                     "swept": [(0, 0, 0), (.18, .35, .42), (.28, .95, .72), (.24, 1.60, .78), (.16, 2.05, .98)],
                     "spiral": [(0, 0, 0), (.30, .42, .36), (.52, .72, -.10), (.62, .42, -.62), (.70, -.12, -.52), (.80, -.26, -.12)],
                     "antlers": [(0, 0, 0), (.30, .20, .70), (.72, .24, 1.35), (.92, -.10, 2.10), (.82, -.42, 2.60)]}[kind]
            main = curve([root + np.multiply(s, size) for s in spots], (.23 if kind != "antlers" else .12) * size, .05 if kind != "antlers" else .22, rings=kind in ("swept", "spiral", "curved"))
            shapes = [main, self.mirror(main)]
            if kind == "antlers":
                for start, tip in (((.24, .14, .55), (.12, -.52, 1.05)), ((.62, .24, 1.20), (.30, -.36, 1.75)), ((.84, .02, 1.80), (1.32, .26, 2.35)), ((.70, .24, 1.30), (1.16, .62, 1.70))):
                    middle = np.add(start, tip) / 2 + (.06, -.04, -.10)
                    one = curve([root + np.multiply(s, size) for s in (start, middle, tip)], .085 * size, .12, rings=False, rows=12)
                    shapes += [one, self.mirror(one)]
            if kind == "swept" and m["like"] in ("dragon", "lizard"):
                one = curve([np.array((w * .82, deep * .10, h * .30)) + np.multiply(s, size * .55) for s in ((0, 0, 0), (.20, .55, .10), (.22, 1.15, .30))], .15 * size, .05)
                shapes += [one, self.mirror(one)]
        self._part("horns", *self.join(shapes), self.matt("horn", tone, HORN_SHADE, shine=.5), {"head": 1.0}, tone)

    def _wing_parts(self):
        """Wings are worked out anew in every frame, so they can fold like real ones."""
        kind = self.design["wings"]
        self.wing_kind = kind
        if kind == "none":
            return
        main, second, accent = self.tones["main"], self.tones["second"], self.tones["accent"]
        shapes = self._wing_shape(.5, 0, .0)
        self.wing_things = []
        paints = {"arm": (self.matt("wing arm", main if kind != "mechanical" else accent, SHADES[self.cover]), main, False),
                  "web": (self.matt("wing web", second, SHADES["scales"], lining=tint(second, .72), zones=[("vein", tint(second, .55), SHADES["scales"], None)]), second, True),
                  "far": (self.matt("quill far", self.tones["mark"], SHADES["feathers"], lining=tint(self.tones["mark"], .7), zones=[("vane", tint(self.tones["mark"], .5), SHADES["feathers"], None)]), self.tones["mark"], True),
                  "mid": (self.matt("quill mid", second, SHADES["feathers"], lining=tint(second, .7), zones=[("vane", tint(second, .6), SHADES["feathers"], None)]), second, True),
                  "near": (self.matt("quill near", main, SHADES["feathers"], lining=tint(main, .7), zones=[("vane", tint(main, .6), SHADES["feathers"], None)]), main, True)}
        for side in ("left", "right"):
            for name, (points, faces, marks) in shapes.items():
                if side == "right":
                    points, faces = self.mirror((points, faces))
                material, tone, sheet = paints[name]
                thing = mesh_object(f"{self.id} {side} wing {name}", points, faces, material, attributes=marks, where=self.where, smooth=name == "arm" or name == "web")
                look.add_outline(thing, open_edge=sheet)
                self.outlined.append(thing)
                ink = line(f"{self.id} wing line {name}", tone)
                for number, one in enumerate(thing.data.materials):
                    if one == look.ink():
                        thing.data.materials[number] = ink
                self.wing_things.append((side, name, thing))
        self.wing_last = None

    def _wing_shape(self, spread, flap, lag):
        """The left wing in its own space: x along the open wing, y backwards, z up. 0 folded, 1 wide open."""
        f, kind = self.frame, self.wing_kind
        s = max(0.0, min(1.06, spread))
        k = s * s * (3 - 2 * min(1, s))
        size = f.span
        fold = lambda closed, open_: math.radians(closed + (open_ - closed) * k)
        a1, a2, a3 = fold(84, 16), fold(-82, -20), fold(88, 8)
        lengths = (.30 * size, .38 * size, .26 * size)
        way = lambda a: np.array((math.cos(a), math.sin(a), 0))
        # Tips bend against the stroke.
        rise = [0, .10 * k, .16 * k - .05 * lag, .12 * k - .16 * lag]
        shoulder = np.zeros(3)
        elbow = shoulder + way(a1) * lengths[0] + (0, 0, rise[1] * lengths[0])
        wrist = elbow + way(a2) * lengths[1] + (0, 0, rise[2] * lengths[1])
        tip = wrist + way(a3) * lengths[2] + (0, 0, rise[3] * lengths[2])
        out = {}
        thick = .020 * size + .006

        def tubes(paths):
            shapes = []
            for path, sizes in paths:
                shape = lock(np.asarray(path), sizes, sizes, np.tile((0, 0, 1.0), (len(path), 1)), 8)
                shapes.append((shape.reshape(-1, 3), lock_faces(1, len(path), 8)))
            return self.join(shapes)
        smooth = lambda spots, n: bend(np.linspace(0, 1, len(spots)), np.asarray(spots), np.linspace(0, 1, n))
        if kind in ("feathered", "mechanical"):
            arm = np.concatenate([np.linspace(shoulder - way(a1) * .02, elbow, 6)[:-1], np.linspace(elbow, wrist, 6)[:-1], np.linspace(wrist, tip, 5)])
            out["arm"] = (*tubes([(arm, thick * np.interp(np.linspace(0, 1, len(arm)), (0, .5, 1), (1.35, 1.0, .35)))]), {})
            back = math.radians(90)
            rows = {"far": [], "mid": [], "near": []}
            count = 9 if kind == "feathered" else 7
            for i in range(count):  # the long ones at the hand open like a fan
                g = i / (count - 1)
                root = wrist + (tip - wrist) * (g * .92)
                angle = (1 - g) * back + g * fold(96, 24) + (0 if k > .5 else 0)
                angle = angle * k + math.radians(97 + 3 * g) * (1 - k)
                long = size * (.62 + .22 * math.sin(math.pi * (.28 + .5 * g))) * (.92 + .08 * k)
                lift_ = .0025 * i + .001
                rows["far"].append((root, way(angle) + (0, 0, -.02 * lag), long, size * (.050 if kind == "feathered" else .040), lift_))
            for i in range(9):  # the arm's own row
                g = i / 8
                root = elbow + (wrist - elbow) * g if i > 2 else shoulder + (elbow - shoulder) * (.35 + .3 * i)
                angle = math.radians(94 - 4 * g) * k + math.radians(95) * (1 - k)
                rows["mid"].append((root, way(angle), size * (.44 + .10 * g), size * .052, .002 * i + .004))
            for i in range(13):  # short ones that cover the bones
                g = i / 12
                spine = smooth([shoulder, elbow, wrist, tip], 40)
                root = spine[int(g * 38)]
                angle = (math.radians(92) * (1 - g) + g * fold(95, 40)) * k + math.radians(94) * (1 - k)
                rows["near"].append((root + (0, 0, thick * .8), way(angle), size * (.24 - .05 * g), size * .046, .006 + .0015 * i))
            for name, specs in rows.items():
                points, faces = self.join([self._feather(root, direction, np.array((0, 0, 1.0)), long, wide, lift_) for root, direction, long, wide, lift_ in specs])
                out[name] = (points, faces, {"vane": np.tile(self._vane(), len(specs))})
            return out
        if kind == "insect":
            shapes, marks = [], []
            for shift, long, wide, turn in ((0, 1.0, .20, 12), (.05, .72, .17, 42)):
                a = fold(100, turn)
                t = np.linspace(0, 1, 13)
                half = wide * size * bend((0, .25, .65, .92, 1), (.10, .62, 1.0, .62, .06), t)
                direction, across = way(a), way(a + math.pi / 2)
                spine = np.outer(t * long * size, direction) + (0, shift * size, 0) + np.outer(.10 * k * t * size - .10 * lag * t ** 2 * size, (0, 0, 1.0))
                grid = spine[:, None] + across * (np.linspace(-.7, 1.0, 7)[None, :, None] * half[:, None, None])
                i, j = np.meshgrid(np.arange(12), np.arange(6), indexing="ij")
                shapes.append((grid.reshape(-1, 3), np.stack([i * 7 + j, i * 7 + j + 1, (i + 1) * 7 + j + 1, (i + 1) * 7 + j], -1).reshape(-1, 4).tolist()))
                marks.append(np.tile((-1, -1, .5, -1, .5, -1, -1), 13).astype(float))
            points, faces = self.join(shapes)
            arm = np.linspace(shoulder, way(fold(100, 12)) * .5 * size, 6)
            return {"arm": (*tubes([(arm, thick * .4 * np.linspace(1, .3, 6))]), {}), "web": (points, faces, {"vein": np.concatenate(marks)})}
        # Leather: four fingers spread from the wrist, and skin between them back to the flank.
        fingers = []
        for i, (open_, long) in enumerate(((8, 1.02), (38, .96), (68, .84), (98, .66))):
            a = fold(92 + 2 * i, open_)
            sag = -.10 * lag * long
            end = wrist + way(a) * long * size * .78 + (0, 0, (.10 * k + sag - .05 * i * k) * size * .5)
            middle = (wrist + end) / 2 + (0, 0, .045 * size * k)
            fingers.append(smooth([wrist, middle, end], 11))
        flank = np.array((-.02, .52 * size * (.8 + .2 * k), -.06 * size))
        inner = smooth([elbow, (elbow + flank) / 2 + (0, 0, .02 * size), flank], 11)
        arm = np.concatenate([np.linspace(shoulder, elbow, 6)[:-1], np.linspace(elbow, wrist, 7)])
        claw = wrist + way(a2 - .2) * .10 * size + (0, 0, .03 * size)
        paths = [(arm, thick * np.interp(np.linspace(0, 1, len(arm)), (0, .5, 1), (1.6, 1.15, .85)))] + [(path, thick * np.linspace(.62, .16, 11)) for path in fingers] + [(np.linspace(wrist, claw, 4), thick * np.linspace(.6, .04, 4))]
        out["arm"] = (*tubes(paths), {})
        curves = [*fingers, inner]
        shapes, marks = [], []
        for one, two in zip(curves, curves[1:]):
            g = np.linspace(0, 1, 8)
            grid = one[:, None] * (1 - g)[None, :, None] + two[:, None] * g[None, :, None]
            belly_ = np.sin(np.pi * g)[None] * np.linspace(0, 1, 11)[:, None]
            grid = grid - np.array((0, 0, 1.0)) * (belly_ * .055 * size * k)[..., None]
            last = grid[-1] + (wrist - grid[-1]) * (np.sin(np.pi * g) * .15)[:, None]  # scalloped edge
            grid[-1] = last
            i, j = np.meshgrid(np.arange(10), np.arange(7), indexing="ij")
            shapes.append((grid.reshape(-1, 3), np.stack([i * 8 + j, i * 8 + j + 1, (i + 1) * 8 + j + 1, (i + 1) * 8 + j], -1).reshape(-1, 4).tolist()))
            marks.append(np.full(88, -1.0))
        points, faces = self.join(shapes)
        out["web"] = (points, faces, {"vein": np.concatenate(marks)})
        return out

    def _wings_now(self, t):
        """Where the wings are in this frame: rooted at the shoulders, folded along the flanks or beating."""
        pose, f = self.pose, self.frame
        spread = pose.get("spread", .12 if self.upright else .08)
        flap = pose.get("flap", 0)
        if self.upright:  # people's poses know no wings, so they follow the mood of the body
            chest_up = max(0, -pose["lean"]) / 30 + max(0, pose["up"]) * 1.2 + max(0, pose["lh"][2] + .2) * .5 + max(0, pose["rh"][2] + .2) * .3
            spread, flap = min(1, .14 + chest_up), 8 + 20 * min(1, chest_up) * math.sin(t * 5)
        if self.stance in ("floating", "swimmer") and self.wing_kind == "insect":
            spread, flap = 1, 34 * math.sin(t * 47)
        before = self.wing_last if self.wing_last and 0 < t - self.wing_last[0] < .5 else (t, flap, 0.0)
        speed = (flap - before[1]) / max(1e-3, t - before[0]) if t > before[0] else 0
        lag = before[2] + (max(-1.6, min(1.6, speed / 260)) - before[2]) * .6
        self.wing_last = (t, flap, lag)
        shapes = self._wing_shape(spread, flap, lag)
        k = min(1, max(0, spread))
        dip = -62 * (1 - k) ** 1.5 + flap * (.35 + .65 * k)  # folded wings hang down the flanks
        if self.stance == "bird":
            dip = -80 * (1 - k) ** 1.3 + flap * (.35 + .65 * k)
        chest = self.turns["chest"]
        if self.upright:  # they stand on the back
            dip = 16 * k + flap * .8 - 30 * (1 - k)
        for side, name, thing in self.wing_things:
            sign = 1 if side == "left" else -1
            points = np.asarray(shapes[name][0], float)
            root = Vector(f.shoulder) - self.rest["chest"]
            if not self.upright:
                root.x += (1 - k) * f.shoulder[0] * (.42 if self.stance == "bird" else .75)
            if self.upright:
                # Turn the wing up, so that "backwards" of the wing is downwards on the body.
                q = np.stack([points[:, 0], points[:, 2] * .6 + .22 * points[:, 0], -points[:, 1] + .30 * points[:, 0]], 1)
            else:
                q = points
            q = q * (sign, 1, 1)
            turn = chest @ turned(FORWARD, sign * dip) if not self.upright else chest @ turned(UP, -sign * (34 * (1 - k) - 10)) @ turned(FORWARD, sign * dip * .4)
            if self.stance == "bird" and f.barrel is not None:
                pitch = math.degrees(math.atan2(f.barrel[-1][0][2] - f.barrel[0][0][2], -(f.barrel[-1][0][1] - f.barrel[0][0][1])))
                turn = chest @ turned(LEFT, -pitch * .85) @ turned(FORWARD, sign * dip)
            at = Vector((sign * root.x, root.y, root.z))
            place = self.world @ (self.places["chest"] + chest @ at)
            matrix = np.array((self.world.to_quaternion() @ turn).to_matrix())
            move_points(thing, q * self.scale @ matrix.T + np.array(place))

    @staticmethod
    def _feather(root, way, out, long, wide, lift_=0.0, rows=9):
        way, out = unit(way), unit(out)
        side = np.cross(way, out)
        t = np.linspace(0, 1, rows)
        size = wide * bend((0, .12, .5, .86, 1), (.18, .62, 1.0, .80, .16), t)
        spine = np.asarray(root) + np.outer(t * long, way) - np.outer(.10 * long * t ** 2, out) + out * lift_
        points = np.stack([spine - side * size[:, None], spine + out * wide * .10, spine + side * size[:, None]], 1).reshape(-1, 3)
        faces = []
        for r in range(rows - 1):
            for k in range(2):
                faces.append((r * 3 + k, r * 3 + k + 1, (r + 1) * 3 + k + 1, (r + 1) * 3 + k))
        return points, faces

    @staticmethod
    def _vane(rows=9):
        """The line along the middle of a feather."""
        return np.concatenate([(-1.0, .5, -1.0) for _ in range(rows)])

    def _swings_now(self, t, wind):
        """Everything that hangs is moved by its bone and arrives late."""
        for swing in self.swinging:
            turn = np.array((self.world.to_quaternion() @ self.turns[swing["bone"]]).to_matrix())
            place = np.array(self.world @ self.places[swing["bone"]])
            chains = swing["strands"].move(turn, place, self.scale, t, wind * 1.2, list(swing["solids"]()))
            path = swing["table"] @ chains + (swing["detail"] * self.scale) @ turn.T
            shape = lock(path, swing["half"] * self.scale, swing["thick"] * self.scale, swing["outs"] @ turn.T, swing["across"], swing["sharp"])
            move_points(swing["thing"], shape.reshape(-1, 3))
