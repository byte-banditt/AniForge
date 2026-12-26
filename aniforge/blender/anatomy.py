"""Where the joints of a creature are and how thick it is around them. Plain numpy, no Blender in here.

One animal stands for a family: a lion is measured like "cat", a wolf like "dog". Sliders then stretch the measurements.
Lengths are metres at the family's own size. X is the creature's left, -Y is forwards, Z is up.
"""

import math

import numpy as np

# --- measurements of the families ---

# Four legs. elbow, wrist, knee, hock: heights above the ground. long: from shoulder to hip.
# chest, waist, rump: half width, depth above and below the middle line. neck: length, rise in degrees, thickness below and above.
# limb: thickness of the legs, foot: half width of a paw. tail: length, thickness, droop in degrees.
WALKERS = {
    "cat": dict(elbow=.40, wrist=.085, knee=.43, hock=.17, long=.72, chest=(.150, .150, .205), waist=(.118, .130, .135), rump=(.140, .150, .150), neck=(.21, 40, .125, .098), limb=1.0, foot=.060, tail=(.95, .034, 38)),
    "dog": dict(elbow=.43, wrist=.100, knee=.45, hock=.19, long=.64, chest=(.120, .140, .205), waist=(.088, .110, .110), rump=(.112, .130, .130), neck=(.27, 50, .108, .080), limb=.84, foot=.047, tail=(.62, .036, 30)),
    "fox": dict(elbow=.38, wrist=.085, knee=.39, hock=.17, long=.60, chest=(.100, .115, .160), waist=(.080, .095, .095), rump=(.100, .110, .115), neck=(.21, 46, .090, .070), limb=.66, foot=.038, tail=(.72, .050, 24)),
    "horse": dict(elbow=.64, wrist=.33, knee=.68, hock=.39, long=.80, chest=(.165, .190, .250), waist=(.182, .175, .235), rump=(.185, .205, .205), neck=(.60, 47, .185, .092), limb=1.06, foot=.056, tail=(.50, .040, 70)),
    "deer": dict(elbow=.58, wrist=.29, knee=.60, hock=.34, long=.60, chest=(.118, .130, .180), waist=(.112, .120, .160), rump=(.125, .135, .140), neck=(.42, 56, .112, .058), limb=.66, foot=.036, tail=(.16, .034, 45)),
    "bull": dict(elbow=.46, wrist=.23, knee=.48, hock=.26, long=.84, chest=(.215, .270, .290), waist=(.215, .190, .265), rump=(.200, .200, .210), neck=(.24, 18, .200, .150), limb=1.22, foot=.066, tail=(.70, .024, 82)),
    "bear": dict(elbow=.38, wrist=.075, knee=.36, hock=.075, long=.70, chest=(.225, .225, .250), waist=(.235, .205, .250), rump=(.230, .225, .220), neck=(.20, 24, .185, .150), limb=1.58, foot=.086, tail=(.10, .05, 45)),
    "rabbit": dict(elbow=.19, wrist=.050, knee=.24, hock=.050, long=.36, chest=(.105, .105, .110), waist=(.120, .115, .110), rump=(.142, .150, .130), neck=(.08, 50, .080, .070), limb=.72, foot=.040, tail=(.05, .05, 0)),
    "elephant": dict(elbow=.62, wrist=.12, knee=.62, hock=.14, long=.84, chest=(.315, .300, .360), waist=(.345, .300, .370), rump=(.315, .290, .310), neck=(.16, 24, .235, .200), limb=2.45, foot=.150, tail=(.62, .026, 80)),
    "lizard": dict(elbow=.24, wrist=.060, knee=.24, hock=.075, long=.82, chest=(.150, .105, .115), waist=(.168, .110, .125), rump=(.140, .100, .105), neck=(.17, 14, .105, .082), limb=.92, foot=.058, tail=(1.25, .092, 12)),
    "dragon": dict(elbow=.44, wrist=.105, knee=.48, hock=.20, long=.88, chest=(.178, .185, .235), waist=(.135, .150, .165), rump=(.160, .165, .175), neck=(.80, 58, .150, .076), limb=1.12, foot=.066, tail=(1.55, .110, 24)),
}
# Two legs and wings. leg: height of the hip, knee: of the heel joint. body: length, half width, depth. pitch: how upright.
BIRDS = {
    "eagle": dict(leg=.30, hock=.13, body=(.40, .105, .115), pitch=42, neck=(.10, 70, .082, .066), limb=.80, foot=.050, tail=(.30, .05, 28)),
    "owl": dict(leg=.24, hock=.10, body=(.40, .125, .125), pitch=66, neck=(.05, 80, .110, .108), limb=.80, foot=.044, tail=(.16, .05, 58)),
    "songbird": dict(leg=.18, hock=.085, body=(.30, .090, .095), pitch=36, neck=(.05, 70, .070, .064), limb=.36, foot=.030, tail=(.24, .04, 14)),
    "heron": dict(leg=.62, hock=.33, body=(.42, .092, .105), pitch=24, neck=(.52, 76, .062, .036), limb=.46, foot=.046, tail=(.16, .04, 12)),
    "hen": dict(leg=.24, hock=.11, body=(.34, .115, .120), pitch=26, neck=(.17, 68, .080, .052), limb=.55, foot=.042, tail=(.24, .05, -34)),
}
# No legs. body: length, half width, depth.
SWIMMERS = {"fish": dict(body=(1.0, .105, .185)), "shark": dict(body=(1.35, .150, .155)), "whale": dict(body=(1.45, .205, .200))}

# The head. skull: half width, depth, height. muzzle: length, half width and height at the face and at the tip, how far it drops.
# bend: how far the whole face points down. eye: angle from the front, height, size in metres, how far ahead. mouth: height of its line, how far back it goes.
HEADS = {
    "cat": dict(skull=(.110, .114, .094), muzzle=(.088, .066, .050, .050, .036, .024), bend=6, eye=(27, .16, .027, .62), mouth=(-.44, .74), cheek=.050, nose=("small", .021)),
    "dog": dict(skull=(.092, .106, .084), muzzle=(.142, .050, .045, .032, .029, .026), bend=8, eye=(31, .22, .025, .62), mouth=(-.36, .86), cheek=.040, nose=("wide", .018)),
    "fox": dict(skull=(.088, .092, .076), muzzle=(.115, .044, .036, .016, .015, .020), bend=8, eye=(32, .16, .027, .62), mouth=(-.38, .80), cheek=.044, nose=("small", .012)),
    "horse": dict(skull=(.080, .125, .108), muzzle=(.265, .062, .072, .046, .050, .012), bend=36, eye=(58, .24, .027, .50), mouth=(-.42, .42), cheek=.046, nose=("nostrils", .013)),
    "deer": dict(skull=(.070, .096, .078), muzzle=(.155, .046, .048, .029, .029, .020), bend=24, eye=(56, .20, .026, .52), mouth=(-.44, .50), cheek=.032, nose=("wide", .018)),
    "bull": dict(skull=(.125, .130, .120), muzzle=(.205, .092, .082, .074, .056, .030), bend=26, eye=(54, .14, .029, .54), mouth=(-.46, .52), cheek=.050, nose=("wide", .036)),
    "bear": dict(skull=(.136, .128, .118), muzzle=(.105, .068, .056, .046, .040, .040), bend=6, eye=(28, .10, .026, .64), mouth=(-.44, .66), cheek=.066, nose=("wide", .024)),
    "rabbit": dict(skull=(.080, .094, .078), muzzle=(.046, .046, .038, .034, .028, .020), bend=12, eye=(50, .14, .024, .58), mouth=(-.50, .42), cheek=.040, nose=("small", .010)),
    "elephant": dict(skull=(.215, .200, .240), muzzle=(.085, .125, .110, .098, .092, .110), bend=10, eye=(50, -.10, .030, .66), mouth=(-.70, .60), cheek=.080, nose=("none", 0)),
    "lizard": dict(skull=(.088, .105, .068), muzzle=(.150, .070, .042, .038, .026, .016), bend=2, eye=(50, .34, .029, .52), mouth=(-.34, 1.05), cheek=.034, nose=("nostrils", .007)),
    "dragon": dict(skull=(.100, .125, .088), muzzle=(.190, .068, .050, .046, .034, .012), bend=10, eye=(42, .22, .034, .58), mouth=(-.36, .98), cheek=.044, nose=("nostrils", .012)),
    "eagle": dict(skull=(.070, .080, .068), muzzle=(.080, .026, .030, .008, .016, .014), bend=6, eye=(44, .14, .024, .58), mouth=(-.16, .9), cheek=.02, nose=("beak", 0)),
    "owl": dict(skull=(.114, .094, .098), muzzle=(.050, .026, .036, .008, .012, .034), bend=4, eye=(27, .16, .037, .66), mouth=(-.24, .6), cheek=.03, nose=("beak", 0)),
    "songbird": dict(skull=(.066, .070, .062), muzzle=(.050, .017, .018, .004, .004, .004), bend=2, eye=(50, .10, .023, .56), mouth=(-.10, .9), cheek=.02, nose=("beak", 0)),
    "heron": dict(skull=(.046, .062, .044), muzzle=(.190, .017, .018, .003, .003, .008), bend=8, eye=(50, .12, .019, .56), mouth=(-.08, .9), cheek=.012, nose=("beak", 0)),
    "hen": dict(skull=(.054, .060, .054), muzzle=(.045, .018, .019, .004, .007, .006), bend=6, eye=(52, .12, .021, .56), mouth=(-.10, .9), cheek=.016, nose=("beak", 0)),
    "snake": dict(skull=(.082, .100, .056), muzzle=(.085, .062, .038, .042, .026, .010), bend=4, eye=(46, .30, .028, .56), mouth=(-.30, 1.15), cheek=.034, nose=("nostrils", .006)),
    "fish": dict(skull=(.095, .120, .125), muzzle=(.070, .056, .062, .034, .034, .006), bend=0, eye=(62, .16, .036, .44), mouth=(-.20, .40), cheek=.030, nose=("none", 0)),
    "shark": dict(skull=(.120, .150, .110), muzzle=(.160, .090, .062, .026, .022, -.012), bend=0, eye=(62, .06, .024, .46), mouth=(-.52, .62), cheek=.030, nose=("nostrils", .007)),
    "whale": dict(skull=(.165, .180, .165), muzzle=(.120, .098, .086, .048, .040, .030), bend=0, eye=(64, -.06, .026, .50), mouth=(-.34, .92), cheek=.040, nose=("none", 0)),
    "human": dict(skull=(.092, .098, .106), muzzle=(.020, .046, .040, .036, .030, .026), bend=0, eye=(24, -.02, .033, .74), mouth=(-.46, .48), cheek=.040, nose=("small", .010)),
}
FAMILIES = {"four_legs": tuple(WALKERS), "bird": tuple(BIRDS), "swimmer": tuple(SWIMMERS), "serpent": ("snake",), "floating": tuple(HEADS), "upright": tuple(HEADS)}


def unit(way):
    way = np.asarray(way, float)
    return way / np.maximum(np.linalg.norm(way, axis=-1, keepdims=True), 1e-9)


class Chain:
    """A row of joints with a thickness at each. The skin between two joints belongs to the first one's bone."""

    def __init__(self, name, bones, spots, thick, part):
        self.name, self.bones, self.part = name, list(bones), part
        self.spots = np.asarray(spots, float)
        self.thick = np.asarray(thick, float)

    def nearest(self, points):
        """How far along the chain (in joints) each point is, and its distance measured in thicknesses."""
        best, place = np.full(len(points), 1e9), np.zeros(len(points))
        for i, (a, b) in enumerate(zip(self.spots, self.spots[1:])):
            way = b - a
            t = np.clip(((points - a) @ way) / max(way @ way, 1e-12), 0, 1)
            thick = self.thick[i] + (self.thick[i + 1] - self.thick[i]) * t
            far = np.linalg.norm(points - a - t[:, None] * way, axis=1) / thick
            place, best = np.where(far < best, i + t, place), np.minimum(best, far)
        return place, best


class Frame:
    """The skeleton of one creature: joints, their parents, chains with a thickness, and the place of the head."""

    def __init__(self, design):
        self.design, self.stance = design, design["stance"]
        self.joints, self.parents, self.chains = {}, {}, []
        self.trunk = None
        getattr(self, f"_{self.stance}")()
        self._head()
        self._tail()
        self._wings()

    def joint(self, name, parent, at):
        self.joints[name] = np.asarray(at, float)
        if parent:
            self.parents[name] = parent

    def both(self, name, parent, at):
        """A joint on the left, and the same on the right."""
        for side, sign in (("left", 1), ("right", -1)):
            up = f"{side}{parent[4:]}" if parent.startswith("left") else parent
            self.joint(side + name, up, np.multiply(at, (sign, 1, 1)))

    def limbs(self, part, names, thick):
        for side in ("left", "right"):
            bones = [side + name for name in names]
            self.chains.append(Chain(f"{side} {part}", bones, [self.joints[b] for b in bones], thick, part))

    # --- how the families stand ---

    def _four_legs(self):
        d, m = self.design, WALKERS[self.design["like"]] if self.design["like"] in WALKERS else WALKERS["cat"]
        tall, bulk, long = d["legs"], d["bulk"], m["long"] * d["length"]
        elbow, wrist, knee, hock = (m[k] * tall for k in ("elbow", "wrist", "knee", "hock"))
        chest, waist, rump = (np.multiply(m[k], (bulk, .5 + .5 * bulk, .35 + .65 * bulk)) for k in ("chest", "waist", "rump"))
        limb, foot = m["limb"] * (.45 + .55 * bulk), m["foot"] * (.55 + .45 * bulk)
        self.foot, self.limb = foot, limb
        middle = elbow + chest[2] * .92
        back = middle + chest[1] - rump[1] * .92 - .02 * long
        front, rear = -long / 2, long / 2
        self.middle, self.long = middle, long
        # Cuts across the trunk from chest to rump: place along Y, middle height, half width, above, below.
        self.trunk = [(front - .13 * chest[1] / .15, middle + .02, chest[0] * .42, chest[1] * .52, chest[2] * .42), (front - .06, middle + .005, chest[0] * .82, chest[1] * .90, chest[2] * .82),
                      (front + .06, middle, *chest), (front + .30 * long, middle, chest[0] * 1.0, chest[1] * .97, chest[2] * .96),
                      (rear - .30 * long, (middle + back) / 2 + .01, *waist), (rear - .04, back, *rump), (rear + .07, back + .01, rump[0] * .80, rump[1] * .84, rump[2] * .74), (rear + .14, back + .03, rump[0] * .34, rump[1] * .42, rump[2] * .30)]
        self.joint("hips", None, (0, rear - .06, back + rump[1] * .15))
        self.joint("spine", "hips", (0, rear - .38 * long, (middle + back) / 2 + waist[1] * .2))
        self.joint("chest", "spine", (0, front + .34 * long, middle + chest[1] * .2))
        wide, broad = chest[0] * .70, rump[0] * .74
        spread = .045 if self.design["like"] == "lizard" else 0
        self.both("UpperArm", "chest", (wide, front + .01, middle - chest[2] * .12))
        self.both("LowerArm", "leftUpperArm", (wide * 1.04 + spread, front + .115 * (elbow / .4) ** .5, elbow * 1.02))
        under = front + .100 * (elbow / .4) ** .5
        flat = .10 if self.design["like"] == "elephant" or self.design["feet"] == "hooves" else .75  # an elephant stands on columns
        self.both("Hand", "leftLowerArm", (wide * 1.0 + spread, under, wrist))
        self.both("Paw", "leftHand", (wide * 1.0 + spread, under - foot * flat, foot * .62))
        self.both("UpperLeg", "hips", (broad, rear - .03, back - rump[2] * .05))
        self.both("LowerLeg", "leftUpperLeg", (broad * 1.12 + spread, rear - .14 * (knee / .43) ** .5, knee))
        self.both("Hock", "leftLowerLeg", (broad * 1.10 + spread, rear + .11 * (knee / .43) ** .5, hock + .02))
        self.both("Foot", "leftHock", (broad * 1.10 + spread, rear + .055, foot * .62))
        self.both("Toes", "leftFoot", (broad * 1.10 + spread, rear + .055 - foot * (.95 if flat > .5 else .12), foot * .50))
        thin = .030 * limb ** .8 if self.design["feet"] == "hooves" else .036 * limb
        self.limbs("arm", ("UpperArm", "LowerArm", "Hand", "Paw"), (.088 * limb, .056 * limb, thin, max(thin * .95, foot * .55)))
        self.limbs("leg", ("UpperLeg", "LowerLeg", "Hock", "Foot", "Toes"), (.112 * limb, .070 * limb, thin * 1.02, max(thin * .95, foot * .55), foot * .5))
        length, rise, low, high = m["neck"]
        self._neck((0, front + low * .42 * bulk, middle + chest[1] * .34), length * d["neck"], rise, low * (.5 + .5 * bulk), high * (.5 + .5 * bulk) * (.4 + .6 * d["head"]))
        self.ride = (0, rear + .06, back + rump[1] * .50)
        self.shoulder = (chest[0] * .50, front + .16 * long, middle + chest[1] * .80)
        self.leg, self.front = float(self.joints["leftUpperLeg"][2]), long / 2 + chest[1]
        self.size = middle + chest[1]  # height of the back

    def _bird(self):
        d, m = self.design, BIRDS.get(self.design["like"], BIRDS["eagle"])
        bulk, tall = d["bulk"], d["legs"]
        long, wide, deep = m["body"][0] * d["length"], m["body"][1] * bulk, m["body"][2] * bulk
        leg, hock, pitch = m["leg"] * tall, m["hock"] * tall, math.radians(m["pitch"])
        self.limb, self.foot = m["limb"] * (.6 + .4 * bulk), m["foot"]
        ahead, up = -math.cos(pitch), math.sin(pitch)
        middle = np.array((0, 0, leg + deep * .75 + .5 * abs(up) * long * .55))
        line = lambda s, lift=0: middle + np.array((0, ahead * s * long + up * lift, up * s * long - ahead * lift))
        self.line, self.middle, self.long = line, middle[2], long
        self.barrel = [(line(s), wide * w, deep * w) for s, w in ((-.62, .20), (-.45, .52), (-.22, .86), (.05, 1.0), (.28, .96), (.46, .70), (.56, .45))]
        self.joint("hips", None, line(-.22))
        self.joint("spine", "hips", line(-.05))
        self.joint("chest", "spine", line(.14))
        broad = wide * .52
        root = line(-.12, -deep * .45)
        self.both("UpperLeg", "hips", (broad, root[1], root[2]))
        self.both("LowerLeg", "leftUpperLeg", (broad * 1.05, root[1] - .055 * (leg / .3), (root[2] + hock) / 2 + .02))
        self.both("Hock", "leftLowerLeg", (broad, root[1] + .045 * (leg / .3), hock))
        self.both("Foot", "leftHock", (broad, root[1] - .010, self.foot * .32))
        self.both("Toes", "leftFoot", (broad, root[1] - .010 - self.foot * .9, self.foot * .22))
        limb = self.limb
        self.limbs("leg", ("UpperLeg", "LowerLeg", "Hock", "Foot", "Toes"), (.062 * limb + .012, .044 * limb + .008, .016 * limb + .004, .016 * limb + .004, .012))
        length, rise, low, high = m["neck"]
        self._neck(line(.40), length * d["neck"], rise, low * bulk, high * (.4 + .6 * d["head"]))
        self.ride = tuple(line(-.55))
        self.shoulder = (wide * .72, *line(.30, deep * .34)[1:])
        self.leg, self.front, self.size = float(root[2]), .5 * long * abs(ahead) + .1, float(self.joints["head"][2]) + .08

    def _serpent(self):
        """The front third is raised, the rest lies in curves on the ground."""
        d = self.design
        self.limb, self.foot = 1.0, .05
        long, thick = 2.6 * d["length"], .092 * d["bulk"]
        count = 16
        self.thick, self.long = thick, long
        along = np.linspace(0, 1, count + 1)  # 0 at the neck, 1 at the end of the tail
        spots = []
        # Lying behind, then up in a bow and forwards again, as a cobra stands.
        rise = .36 * long
        fine = np.linspace(0, 1, 120)
        turn = np.radians(92 * np.clip(fine / .30, 0, 1) ** 1.2 - 66 * np.clip((fine - .52) / .48, 0, 1) ** 1.1)
        steps = rise * (.55 + .45 * d["neck"]) / 120
        y_, z_ = -np.cumsum(np.cos(turn)) * steps, np.cumsum(np.sin(turn)) * steps
        for f in along:
            s = f * long
            if s < rise:
                g = 1 - s / rise
                spots.append((0, np.interp(g, fine, y_), thick + np.interp(g, fine, z_)))
            else:
                spots.append((0, s - rise, thick))
        self.spots = np.array(spots)
        names = ["hips" if i == 6 else "spine" if i == 4 else "chest" if i == 2 else f"coil{i}" for i in range(count + 1)]
        self.coils = names
        self.joint("hips", None, self.spots[6])
        for i in list(range(5, -1, -1)):
            self.joint(names[i], names[i + 1], self.spots[i])
        for i in range(7, count + 1):
            self.joint(names[i], names[i - 1], self.spots[i])
        width = np.interp(along, (0, .05, .16, .45, .75, 1), (.74, .88, 1.05, 1.0, .62, .10)) * thick
        self.chains.append(Chain("body", names, self.spots, width, "body"))
        self.width = width
        self._neck(self.spots[0], .10, 40, thick * .74, thick * .72)
        self.ride, self.shoulder = tuple(self.spots[-1]), (thick * .6, self.spots[2][1], self.spots[2][2] + thick * .5)
        self.leg, self.front, self.size = .45, .34 * long, float(self.spots[0][2]) + .10

    def _swimmer(self):
        d, m = self.design, SWIMMERS.get(self.design["like"], SWIMMERS["fish"])
        long, wide, deep = m["body"][0] * d["length"], m["body"][1] * d["bulk"], m["body"][2] * (.4 + .6 * d["bulk"])
        self.limb, self.foot, self.long = 1.0, .05, long
        middle = 1.05
        self.middle = middle
        self.barrel = [(np.array((0, s * long, middle)), wide * w, deep * h) for s, w, h in ((-.40, .62, .62), (-.30, .92, .88), (-.16, 1.0, 1.0), (.02, .94, .94), (.20, .66, .66), (.36, .34, .36), (.48, .15, .20))]
        self.joint("hips", None, (0, .02 * long, middle))
        self.joint("spine", "hips", (0, -.08 * long, middle))
        self.joint("chest", "spine", (0, -.20 * long, middle))
        self._neck((0, -.30 * long, middle), .06, 0, deep * .8, deep * .74)
        self.ride, self.shoulder = (0, .24 * long, middle), (wide * .85, -.16 * long, middle - deep * .35)
        self.leg, self.front, self.size = .60, .5 * long, middle + deep

    def _floating(self):
        """A body that hangs in the air: a spirit, a drone, a jellyfish."""
        d = self.design
        self.limb, self.foot, self.long = 1.0, .05, .5
        wide = .17 * d["bulk"]
        self.middle = 1.02
        self.barrel = [(np.array((0, 0, 1.02 + s)), wide * w, wide * w * .92) for s, w in ((-.62 * d["length"], .07), (-.46 * d["length"], .30), (-.28 * d["length"], .66), (-.14 * d["length"], .90), (0, 1.0), (.13, .94), (.22, .62))]
        self.joint("hips", None, (0, 0, .92))
        self.joint("spine", "hips", (0, 0, 1.00))
        self.joint("chest", "spine", (0, 0, 1.10))
        self._neck((0, 0, 1.22), .05 * d["neck"], 88, wide * .62, wide * .60)
        self.ride, self.shoulder = (0, .02, .80), (wide * .85, .02, 1.12)
        self.both("UpperArm", "chest", (wide * .95, 0, 1.13))
        self.both("LowerArm", "leftUpperArm", (wide * .95 + .13, .02, 1.00))
        self.both("Hand", "leftLowerArm", (wide * .95 + .22, -.04, .88))
        self.limbs("arm", ("UpperArm", "LowerArm", "Hand"), (.042, .036, .034))
        self.leg, self.front, self.size = .60, .2, 1.55

    def _upright(self):
        """Two legs and two arms: it uses the same poses as a person."""
        d = self.design
        bulk, tall = d["bulk"], d["legs"]
        hip = .84 * tall
        long = .50 * d["length"]
        self.limb, self.foot, self.long = .55 + .45 * bulk, .052 * (.6 + .4 * bulk), long
        self.middle = hip + long * .5
        broad = .150 * (.35 + .65 * bulk)
        self.barrel = [(np.array((0, y, hip + s * long)), w * (.35 + .65 * bulk), h * (.25 + .75 * bulk)) for s, w, h, y in
                       ((-.10, .070, .070, .005), (.0, .128, .104, .004), (.16, .130, .106, .002), (.36, .116, .100, -.004), (.58, .142, .116, -.002), (.80, .150, .112, .008), (.95, .100, .080, .014), (1.03, .055, .055, .016))]
        self.joint("hips", None, (0, .004, hip + .04))
        self.joint("spine", "hips", (0, .004, hip + .26 * long))
        self.joint("chest", "spine", (0, .006, hip + .52 * long))
        shoulder = hip + long * .86
        self.both("UpperArm", "chest", (broad + .030, .010, shoulder))
        way = unit((.42, .02, -.90))
        arm = .245 * (.5 + .5 * tall) * d.get("arms", 1), .235 * (.5 + .5 * tall) * d.get("arms", 1)
        elbow = np.array((broad + .030, .010, shoulder)) + way * arm[0]
        wrist = elbow + way * arm[1] + (0, -.012, 0)
        self.both("LowerArm", "leftUpperArm", elbow)
        self.both("Hand", "leftLowerArm", wrist)
        side = .082 * (.45 + .55 * bulk)
        self.both("UpperLeg", "hips", (side, .004, hip))
        self.both("LowerLeg", "leftUpperLeg", (side * 1.03, -.008, hip * .55))
        self.both("Foot", "leftLowerLeg", (side * 1.06, .020, .088))
        self.both("Toes", "leftFoot", (side * 1.10, -.080, .032))
        limb = self.limb
        self.limbs("arm", ("UpperArm", "LowerArm", "Hand"), (.054 * limb, .042 * limb, .032 * limb))
        self.limbs("leg", ("UpperLeg", "LowerLeg", "Foot"), (.086 * limb, .056 * limb, .042 * limb))
        self._neck((0, .016, hip + long * 1.0), .085 * d["neck"], 84, .052 * (.5 + .5 * bulk), .050 * (.5 + .5 * bulk))
        self.ride = (0, .075 * bulk, hip + .02)
        self.shoulder = (broad * .45, .085 * (.25 + .75 * bulk), shoulder - .02)
        self.leg, self.front, self.size = hip, .2, float(self.joints["head"][2]) + .22

    # --- parts that every family has ---

    def _neck(self, start, length, rise, low, high):
        """From one to four joints, in a soft S if the neck is long."""
        a, start = math.radians(rise), np.asarray(start, float)
        count = 1 if length < .30 else 2 if length < .5 else 4
        spots = []
        for i in range(count + 1):
            f = i / count
            curve = .13 * length * math.sin(f * 2 * math.pi) if count > 1 else 0
            spots.append(start + np.array((0, -math.cos(a) * length * f + math.sin(a) * curve * -1, math.sin(a) * length * f + math.cos(a) * curve * -1)))
        names = ["neck", *(f"neck{i}" for i in range(2, count + 1))]
        parent = "coil1" if self.stance == "serpent" else "chest"
        parent = self.coils[0] if self.stance == "serpent" else parent
        for name, at in zip(names, spots):
            self.joint(name, parent, at)
            parent = name
        self.joint("head", parent, spots[-1])
        self.necks = names
        self.nape = (low, high)
        self.chains.append(Chain("neck", [*names, "head"], spots, np.linspace(low, high, count + 1), "neck"))

    def _head(self):
        d = self.design
        like = d["like"] if d["like"] in HEADS else "cat"
        m, grow = HEADS[like], d["head"] * (1.14 if self.stance == "four_legs" else 1)
        grow *= {"upright": 1.12 if like != "human" else 1.18, "floating": 1.35}.get(self.stance, 1)
        w, deep, h = (v * grow for v in m["skull"])
        length, bw, bh, tw, th, drop = (v * grow for v in m["muzzle"])
        length *= d["muzzle"]
        bend = math.radians(m["bend"] if self.stance != "upright" else m["bend"] * .3)
        c, s = math.cos(bend), math.sin(bend)
        self.look = np.array(((1, 0, 0), (0, c, -s), (0, s, c)))  # columns: the head's own axes in the creature's space
        nape = self.joints["head"]
        rise = {"upright": .80, "floating": .72, "serpent": .10, "swimmer": 0}.get(self.stance, .30)
        self.skull = nape + np.array((0, -deep * (.10 if self.stance in ("upright", "floating") else .55), h * rise))
        self.face = dict(w=w, d=deep, h=h, long=length, base=(bw, bh), tip=(tw, th), drop=drop, cheek=m["cheek"] * grow, nose=(m["nose"][0], m["nose"][1] * grow),
                         eye=(math.radians(m["eye"][0]), m["eye"][1] * h, min(m["eye"][2] * grow * d["eye_size"], .40 * h), m["eye"][3] * deep), mouth=(m["mouth"][0] * h, m["mouth"][1]), like=like)
        start = deep * .52
        self.face["start"], self.face["corner"] = start, -(start + length) + (length + start * .5) * min(1.1, m["mouth"][1])
        self.joint("jaw", "head", self.out(np.array((0, self.face["corner"] + .012 * grow, self.face["mouth"][0] + .004))))

    def out(self, q):
        """From the head's own space into the creature's."""
        return self.skull + np.asarray(q, float) @ self.look.T

    def into(self, points):
        return (np.asarray(points, float) - self.skull) @ self.look

    def _tail(self):
        d, start = self.design, np.asarray(self.ride, float)
        self.tail = []
        if d["tail"] == "none" or self.stance == "serpent":
            return
        table = WALKERS.get(d["like"]) if self.stance == "four_legs" else BIRDS.get(d["like"]) if self.stance == "bird" else None
        length, thick, droop = (table or {}).get("tail", (.70, .034, 34))
        if self.stance == "swimmer":
            length, thick, droop = .30 * self.long, .04, 0
        if d["tail"] == "short":
            length, thick, droop = min(length, .16), max(min(thick, .06), .034), min(droop, 40)
        if d["tail"] == "thick" and length < .9:
            length, thick, droop = 1.0, .085 * (.4 + .6 * d["bulk"]), max(20, min(droop, 40))
        elif d["tail"] in ("tufted", "thin", "stinger") and length < .5:
            length, thick, droop = .75, .024, 40
        elif d["tail"] == "bushy":
            length, thick, droop = max(.55, min(length, .8)), .036, min(droop, 28)
        elif d["tail"] == "horse":
            length, thick = .30, .036
        if self.stance == "upright":
            droop = 52 if d["tail"] != "bushy" else 10
        length *= d["tail_length"]
        count = 2 if length < .2 else 5 if length < .6 else 8
        spots, at, angle = [start], start, math.radians(droop)
        for i in range(count):
            f = (i + 1) / count
            bend = angle * (1 - 1.05 * f ** 1.6) if d["tail"] != "horse" else angle  # it lifts again towards its end
            at = at + np.array((0, math.cos(bend), -math.sin(bend))) * length / count
            spots.append(at)
        spots = np.array(spots)
        spots[:, 2] = np.maximum(spots[:, 2], .03 + thick * np.linspace(1, .2, len(spots)))
        names = [f"tail{i + 1}" for i in range(count + 1)]
        parent = "hips"
        for name, spot in zip(names, spots):
            self.joint(name, parent, spot)
            parent = name
        self.tail, self.tail_thick, self.tail_length = names, thick, length
        if d["tail"] == "bushy":  # full in the second half, like a fox's brush
            g = np.linspace(0, 1, count + 1)
            swell = np.interp(g, (0, .18, .55, .82, 1), (.9, 1.5, 2.9, 2.5, .7))
            self.chains.append(Chain("tail", names, spots, thick * swell, "tail"))
            return
        ends = .08 if d["tail"] in ("thick", "stinger") else .55
        self.chains.append(Chain("tail", names, spots, thick * np.linspace(1, ends, count + 1) ** (1 if ends > .3 else .8), "tail"))

    def _wings(self):
        d = self.design
        self.wings = d["wings"] != "none"
        if not self.wings:
            return
        x, y, z = self.shoulder
        span = d["wing_span"] * {"four_legs": 1.0, "bird": .62, "upright": .92, "serpent": .95, "swimmer": .8, "floating": .7}[self.stance] * (1.0 if self.stance != "four_legs" else self.long / .9)
        if self.stance == "bird":
            span *= {"heron": 1.25, "songbird": .72, "owl": 1.1, "hen": .8}.get(d["like"], 1.15)
        self.span = span
        # Half open and level: arm out and back, forearm out and forward, hand out.
        self.both("Wing", "chest", (x, y, z))
        self.both("Wing2", "leftWing", (x + .26 * span, y + .10 * span, z + .10 * span))
        self.both("Wing3", "leftWing2", (x + .60 * span, y - .10 * span, z + .16 * span))
        self.both("Wing4", "leftWing3", (x + .84 * span, y - .02 * span, z + .15 * span))
