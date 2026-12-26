"""Machines: the same skeleton as an animal's, but plates, joints and lights instead of a skin."""

import numpy as np

from anatomy import unit
from look import glow

DARK = (.045, .050, .065, 1)


def block(p, centre, size, power=4.0):
    """A box with round edges, as a solid."""
    a = sum(np.abs((q - c) / s) ** power for q, c, s in zip(p, centre, size)) ** (1 / power)
    return (a - 1) * min(size)


def loft(path, wides, talls, power=4.5, n=32, up=(0, 0, 1.0)):
    """A plate around a line: cuts like a box with round corners, and a small edge at both ends."""
    path = np.asarray(path, float)
    way = unit(np.gradient(path, axis=0))
    helper = np.broadcast_to(np.asarray(up, float), way.shape)
    helper = np.where(np.abs((helper * way).sum(1, keepdims=True)) > .95, (0, 1.0, 0), helper)
    side = unit(np.cross(way, helper))
    top = np.cross(side, way)
    # Tight rows at the ends keep the faces flat and the edge crisp.
    far = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))])
    edge = min(.10 * far[-1], .012)
    at = np.concatenate([[0, edge * .35, edge, edge * 1.6], np.linspace(edge * 3, far[-1] - edge * 3, 7), [far[-1] - edge * 1.6, far[-1] - edge, far[-1] - edge * .35, far[-1]]])
    grow = np.array([.80, .95, 1, 1, *np.ones(7), 1, 1, .95, .80])
    read = lambda rows: np.stack([np.interp(at, far, row) for row in np.asarray(rows).T], 1)
    path, side, top = read(path), unit(read(side)), unit(read(top))
    wide, tall = np.interp(at, far, wides) * grow, np.interp(at, far, talls) * grow
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    c, s = np.cos(a), np.sin(a)
    r = (np.abs(c) ** power + np.abs(s) ** power) ** (-1 / power)
    points = path[:, None] + side[:, None] * (c * r)[None, :, None] * wide[:, None, None] + top[:, None] * (s * r)[None, :, None] * tall[:, None, None]
    rows = len(at)
    i, j = np.meshgrid(np.arange(rows - 1), np.arange(n), indexing="ij")
    k = (j + 1) % n
    faces = np.stack([i * n + j, i * n + k, (i + 1) * n + k, (i + 1) * n + j], -1).reshape(-1, 4)
    points = points.reshape(-1, 3)
    middle = np.repeat(path, n, 0)
    a0, b0, c0 = points[faces[:, 0]], points[faces[:, 1]], points[faces[:, 2]]
    if (np.cross(b0 - a0, c0 - a0) * (a0 - middle[faces[:, 0]])).sum(1).mean() < 0:
        faces = faces[:, ::-1]
        ends = [tuple(range(n)), tuple(reversed(range((rows - 1) * n, rows * n)))]
    else:
        ends = [tuple(reversed(range(n))), tuple(range((rows - 1) * n, rows * n))]
    return points, [tuple(f) for f in faces.tolist()] + ends


class Plates:
    """Dresses the skeleton of a creature in armour. Mixed into Creature."""

    def _machine(self):
        f, tones = self.frame, self.tones
        main, second = tones["main"], tones["second"]
        shade = (.42, .46, .62, 1)
        self.metals = {"main": (self.matt("plate", main, shade, rim=.42, shine=.7), main), "second": (self.matt("plate two", second, shade, rim=.42, shine=.7), second), "dark": (self.matt("joint", DARK, (.5, .5, .6, 1), rim=.5), DARK),
                       "mark": (self.matt("plate three", tones["mark"], shade, rim=.42, shine=.5), tones["mark"])}
        self.light = glow(f"{self.id} light", tones["eyes"], 1.8)
        self.stony = self.cover == "stone"
        if self.stony:
            shade = (.50, .50, .64, 1)
            self.metals = {"main": (self.matt("rock", main, shade, rim=.25), main), "second": (self.matt("rock two", tuple(c * .86 for c in main[:3]) + (1,), shade, rim=.25), main), "dark": (self.matt("rock dark", tuple(c * .45 for c in main[:3]) + (1,), shade, rim=.1), main),
                           "mark": (self.matt("moss", tones["mark"], shade, rim=.1), tones["mark"])}
            self.rocks = [material for material, _ in self.metals.values()]
        for chain in f.chains:
            last = len(chain.spots) - 1
            if chain.part == "neck":
                self._segments(chain, "dark", .84)
                continue
            for i in range(last):
                a, b, r, s = chain.spots[i], chain.spots[i + 1], chain.thick[i], chain.thick[i + 1]
                bone = chain.bones[i]
                if np.linalg.norm(b - a) < .02:
                    continue
                self._joint(f"{bone} joint", a, r * (.66 if i else .74), bone, side=chain.part in ("arm", "leg"))
                if chain.part in ("tail", "body"):
                    self._plate(f"{bone} plate", a + (b - a) * .06, a + (b - a) * .92, (r * 1.02, s * .98), (r * 1.02, s * .98), bone, "main" if i % 2 == 0 else "second", 3.2)
                    continue
                paw = self.stance == "four_legs" and i >= 2
                grow = 1.10 if i == 0 else 1.22
                if paw:
                    self._plate(f"{bone} plate", a + (b - a) * .12, a + (b - a) * .95, (r * 1.15, s * 1.05), (r * 1.25, s * 1.1), bone, "second", 4)
                    continue
                middle = a + (b - a) * .55
                self._plate(f"{bone} plate", a + (b - a) * .14, a + (b - a) * .90, (r * grow, max(s * 1.12, r * .74)), (r * grow * 1.06, max(s * 1.16, r * .74)), bone, "main" if i == 0 else "second", 4.2)
                if i == 1:  # a bright line down the shin and the forearm
                    out = unit(np.array((0, -1.0, 0)) if chain.part == "leg" else np.array((np.sign(a[0]) or 1.0, 0, 0)))
                    way = unit(b - a)
                    out = unit(out - way * (out @ way))
                    size = np.linalg.norm(b - a)
                    self._plate(f"{bone} light", middle - way * size * .16 + out * r * grow * .98, middle + way * size * .16 + out * r * grow * .94, (.007, .007), (.010, .010), bone, "light", 3)
            if chain.part in ("arm", "leg") and self.upright:
                self._joint(f"{chain.bones[-1]} end joint", chain.spots[-1], chain.thick[-1] * .95, chain.bones[-1])
        self._hull()
        self._shoulders()
        self._machine_feet()

    def _plate(self, name, a, b, wides, talls, bone, paint, power=4.5, up=(0, -1.0, .3)):
        if self.stony:
            power, wides, talls = 2.7, [w * 1.12 for w in wides], [t * 1.12 for t in talls]
            if paint == "light" and "lamp" not in name:
                return None
        material, tone = (self.light, None) if paint == "light" else self.metals[paint]
        points, faces = loft(np.stack([a, (np.asarray(a) + b) / 2, b]), (wides[0], (wides[0] + wides[1]) / 2, wides[1]), (talls[0], (talls[0] + talls[1]) / 2, talls[1]), power, up=up)
        weights = bone if isinstance(bone, dict) else {bone: 1.0}
        return self._part(name, points, faces, material, weights, tone or DARK, outline=paint != "light")

    def _joint(self, name, at, size, bone, side=False):
        """A dark ball, and on limbs a round cap outside."""
        from people import ball
        points, faces = ball(at, (size,) * 3, 18, 12)
        self._part(name, points, faces, self.metals["dark"][0], {bone: 1.0}, DARK)
        if side and abs(at[0]) > .02 and not self.stony:
            out = np.array((np.sign(at[0]), 0, 0))
            self._plate(f"{name} cap", at + out * size * .72, at + out * size * 1.28, (size * .74, size * .60), (size * .74, size * .60), bone, "mark", 2.2)

    def _segments(self, chain, paint, grow):
        """A neck of rings."""
        for i in range(len(chain.spots) - 1):
            a, b, r, s = chain.spots[i], chain.spots[i + 1], chain.thick[i], chain.thick[i + 1]
            count = max(2, int(np.linalg.norm(b - a) / .045))
            for k in range(count):
                g, h = k / count, (k + .74) / count
                self._plate(f"{chain.bones[i]} ring {k}", a + (b - a) * g, a + (b - a) * h, (r * grow, s * grow), (r * grow, s * grow), chain.bones[i], paint if k % 2 == 0 else "second", 2.6)

    def _hull(self):
        """Rump, waist and chest."""
        f = self.frame
        if f.trunk:
            rows = [(np.array((0, y, z + (up - down) * .5)), w, (up + down) / 2) for y, z, w, up, down in f.trunk]
        elif hasattr(f, "barrel"):
            rows = f.barrel
        else:
            return
        at = np.array([r[0] for r in rows])
        far = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(at, axis=0), axis=1))])
        wide, tall = np.array([r[1] for r in rows]), np.array([r[2] for r in rows])

        def piece(name, start, end, bone, paint, grow=1.0, power=4.2):
            s = np.linspace(start, end, 6) * far[-1]
            path = np.stack([np.interp(s, far, at[:, k]) for k in range(3)], 1)
            material, tone = self.metals[paint]
            points, faces = loft(path, np.interp(s, far, wide) * grow, np.interp(s, far, tall) * grow, power)
            self._part(name, points, faces, material, {bone: 1.0} if isinstance(bone, str) else bone, tone)
        if self.upright or self.stance == "floating":
            piece("pelvis", .02, .20, "hips", "second", 1.06)
            piece("waist", .20, .42, "spine", "dark", .84, 2.6)
            piece("belly plate", .30, .46, "spine", "second", .98)
            piece("breast", .46, .92, "chest", "main", 1.12)
            front = np.array([np.interp(.70 * far[-1], far, at[:, k]) for k in range(3)])
            deep = np.interp(.70 * far[-1], far, tall) * 1.12
            self._lamp(front + (0, -deep * 1.04, 0), (0, -1.0, 0), deep * .36, "chest")
        elif self.stance == "four_legs":
            piece("breast", .02, .40, "chest", "main", 1.06)
            piece("waist", .38, .62, "spine", "dark", .86, 2.6)
            piece("ribs", .43, .57, "spine", "second", 1.0)
            piece("rump", .60, .96, "hips", "main", 1.06)
            for sign in (1, -1):
                i = 3
                self._lamp(at[i] + (sign * wide[i] * 1.05, 0, tall[i] * .25), (sign, 0, 0), tall[i] * .20, "chest")
        else:
            count = 7
            names = {0: "chest", 1: "chest", 2: "spine", 3: "spine", 4: "hips", 5: "hips", 6: "hips"}
            for k in range(count):
                piece(f"hull {k}", .02 + k * .96 / count, .02 + (k + .90) * .96 / count, names[k], "main" if k % 2 == 0 else "second", 1.02, 3.0)

    def _lamp(self, at, way, size, bone):
        way = unit(way)
        self._plate("lamp rim", at - way * size * .2, at + way * size * .16, (size * 1.25, size * 1.15), (size * 1.25, size * 1.15), bone, "dark", 2.2)
        self._plate("lamp", at - way * size * .1, at + way * size * .24, (size * .86, size * .78), (size * .86, size * .78), bone, "light", 2.1)

    def _shoulders(self):
        f = self.frame
        for side, sign in (("left", 1), ("right", -1)):
            if f"{side}UpperArm" not in f.joints or self.stance == "floating":
                continue
            at, r = np.array(f.joints[f"{side}UpperArm"]), .054 * f.limb if self.upright else .088 * f.limb
            top = at + (sign * r * .50, 0, r * (.95 if self.upright else 1.2))
            self._plate(f"{side} shoulder", top + (-sign * r * .95, 0, r * .25), top + (sign * r * 1.05, 0, -r * .30), (r * 1.7, r * 1.45), (r * .62, r * .50), {f"{side}UpperArm": .5, "chest": .5}, "main", 4.5, up=(0, 0, 1.0))

    def _machine_feet(self):
        f = self.frame
        if self.stance == "upright":
            r = f.foot
            for side, sign in (("left", 1), ("right", -1)):
                x, y, _ = f.joints[f"{side}Foot"]
                self._plate(f"{side} foot", np.array((x, y + r * 1.0, r * .86)), np.array((x * 1.03, y - r * 2.7, r * .52)), (r * .86, r * 1.02), (r * .84, r * .46), {f"{side}Foot": 1.0}, "main", 5, up=(0, 0, 1.0))
                wrist, way, _, palm, h, fingers = self._fingers()
                flip = np.array((sign, 1, 1))
                self._plate(f"{side} palm", (wrist + way * h * .2) * flip, (wrist + way * h * 2.1) * flip, (h * 1.15, h * 1.2), (h * .62, h * .55), {f"{side}Hand": 1.0}, "second", 5, up=palm * flip)
                for n, (a, b, c) in enumerate(fingers):
                    self._plate(f"{side} finger {n}", a * flip, b * flip, (h * .40, h * .36), (h * .40, h * .36), {f"{side}Hand": 1.0}, "dark", 4)
                    self._plate(f"{side} finger tip {n}", b * flip, c * flip, (h * .34, h * .22), (h * .34, h * .22), {f"{side}Hand": 1.0}, "main", 4)
        elif self.stance in ("four_legs", "bird"):
            r = f.foot
            for name in ("Paw", "Toes") if self.stance == "four_legs" else ("Foot",):
                for side in ("left", "right"):
                    x, y, _ = f.joints[f"{side}{name}"]
                    if name == "Toes":
                        y += .5 * r
                    self._plate(f"{side} {name} sole", np.array((x, y + r * .9, r * .50)), np.array((x, y - r * 1.15, r * .42)), (r * .80, r * .98), (r * .48, r * .38), {f"{side}{name}": 1.0}, "main", 5, up=(0, 0, 1.0))

    def _machine_head(self, q):
        """Skull and muzzle with the hard edges of a helmet."""
        m = self.frame.face
        w, d, h = m["w"], m["d"], m["h"]
        out = block(q, (0, 0, 0), (w * .94, d * .96, h * .94), 3.6)
        if self.cover == "stone":
            out = out + .05 * h * (np.sin(q[0] * 60 + q[2] * 38) * np.sin(q[1] * 47 + 1) + .6 * np.sin(q[2] * 52 - q[1] * 25))
        if m["like"] == "human":
            jaw = block(q, (0, -.30 * d, -.62 * h), (w * .66, d * .64, h * .44), 4)
            brow = block(q, (0, -.72 * d, .34 * h), (w * .84, d * .34, h * .16), 4)
            if self.cover == "stone":
                return np.minimum(np.minimum(out, jaw), brow)
            ear = block(q, (w * .98, d * .06, -.05 * h), (w * .16, d * .34, h * .30), 2.4)
            aerial = block(q, (w * 1.08, d * .16, .62 * h), (w * .05, d * .07, h * .62), 3)
            return np.minimum(np.minimum(np.minimum(out, jaw), brow), np.minimum(ear, aerial))
        long, (bw, bh), (tw, th) = m["long"], m["base"], m["tip"]
        t = np.clip((-q[1] - m["start"] * .5) / (long + m["start"] * .5), 0, 1)
        wide, tall = bw * 1.1 + (tw * 1.05 - bw * 1.1) * t, bh * 1.05 + (th * 1.05 - bh * 1.05) * t
        low = -.26 * h - m["drop"] * t
        cut = (np.abs(q[0] / wide) ** 5 + np.abs((q[2] - low) / tall) ** 5) ** .2
        past = -q[1] - (m["start"] + long)
        snout = np.maximum((cut - 1) * np.minimum(wide, tall), past)
        snout = np.maximum(snout, q[1] + m["start"] * .2)
        ear = block(q, (w * .96, d * .14, 0), (w * .14, d * .34, h * .36), 4)
        return np.minimum(np.minimum(out, snout), ear)
