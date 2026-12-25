"""The 20 moves as poses, and who does what at which moment of a shot. Plain Python, no Blender in here.

A pose says where the hands and feet are, not how each joint bends, so it fits a body of any size.
Hands: (outwards, forwards, up) from the shoulder, in arm lengths. Feet: (outwards, forwards, up) from the ground
below the hips, in leg lengths. Hips: the same, as an offset. Angles are degrees. Whole-body offsets are metres.
"""

import math

FPS = 24
REST = {
    "turn": 0, "pitch": 0, "fwd": 0, "up": 0, "side": 0,  # the whole body
    "hips": (0, 0, 0), "hip_yaw": 0, "lean": 2, "twist": 0, "bend": 0, "nod": 0, "look": 0, "tilt": 0,
    "lh": (.16, .10, -.93), "rh": (.16, .04, -.93), "lf": (.12, .03, 0), "rf": (.13, -.05, 0), "lt": 0, "rt": 0,  # lt, rt: toes down
    "step": 0,  # how much of the way to the target is done
    "aim": 0,   # how strongly the striking hand or foot goes for its target's height
}


def pose(base=REST, **changes):
    return {**base, **changes}


GUARD = pose(hips=(0, 0, -.09), hip_yaw=-22, twist=-14, lean=9, nod=4, lh=(-.04, .64, -.12), rh=(-.06, .42, -.20), lf=(.10, .34, 0), rf=(.17, -.32, 0), rt=14)
BLOCK = pose(GUARD, hips=(0, -.06, -.13), lean=2, twist=0, nod=10, lh=(-.16, .44, .22), rh=(-.20, .52, .14))
LYING = pose(pitch=-84, up=-.72, lean=-4, nod=14, lh=(.75, .1, -.35), rh=(.8, .0, -.1), lf=(.16, .02, .06), rf=(.22, .1, .22))
KNEEL = pose(hips=(0, .02, -.47), hip_yaw=-10, lean=34, nod=18, lh=(.05, .55, -.52), rh=(.05, .62, -.78), lf=(.13, .36, 0), rf=(.14, -.42, .02), rt=62)
HURT = pose(GUARD, hips=(0, -.10, -.10), lean=-10, nod=-16, twist=14, lh=(.30, .30, -.25), rh=(.34, .20, -.30))


def _attack(contact, seconds, limb, target, wind, hit, after=GUARD, hold=.10, stop=2):
    """`stop` is how many frames both bodies freeze when it lands: even, because bodies move on every second frame."""
    hit = {**hit, "step": 1, "aim": 1}
    keys = [(0, GUARD), (contact * .55, {**wind, "step": .15}), (contact, hit), (contact + hold, hit), (seconds, {**after, "step": 1})]
    return {"seconds": seconds, "keys": keys, "contact": contact, "limb": limb, "target": target, "stop": stop}


WAVE = pose(lh=(.35, .43, .55), tilt=-7, twist=9)
BOW = pose(lean=33, nod=36, hips=(0, -.08, -.035), lh=(-.29, .48, -.68), rh=(-.32, .49, -.62))
WONDER = pose(nod=-25, tilt=6, look=18, lean=-6, lh=(.32, .16, -.85), rh=(.28, .51, -.18))
OFFER = pose(lean=9, nod=7, lh=(-.16, .85, -.27), rh=(-.16, .85, -.27))
CHEER = pose(lh=(.44, .18, .84), rh=(.44, .18, .84), nod=-12, lean=-6)
PONDER = pose(tilt=12, nod=14, look=-13, rh=(-.29, .35, .11), lh=(-.48, .41, -.36))
DANCE = pose(bend=13, tilt=-13, twist=18, hips=(-.065, 0, -.06), lh=(.81, .33, .24), rh=(.32, .36, .72))
FLINCH = pose(lean=-17, nod=-11, hips=(0, -.1, -.12), lh=(.06, .64, .07), rh=(.14, .59, .19))


def gesture(seconds, *beats, loop=False):
    return {"seconds": seconds, "keys": [(0, REST), *beats, (seconds, REST)], "loop": loop, "gesture": True}


MOVES = {
    "wave": gesture(1.95, (.38, WAVE), (.67, pose(WAVE, lh=(.05, .46, .63))), (.94, WAVE),
                    (1.2, pose(WAVE, lh=(.01, .46, .63))), (1.48, WAVE)),
    "bow": gesture(2.1, (.78, BOW), (1.3, pose(BOW, nod=41))),
    "wonder": gesture(2.4, (.7, WONDER), (1.9, pose(WONDER, look=-18, tilt=-4))),
    "offer": gesture(2.05, (.4, pose(lh=(-.15, .51, -.43), rh=(-.15, .51, -.43))), (.88, OFFER), (1.65, OFFER)),
    "celebrate": gesture(1.95, (.28, pose(hips=(0, 0, -.14), lean=13)), (.66, CHEER), (1.04, pose(CHEER, bend=7)), (1.36, CHEER)),
    "think": gesture(2.4, (.55, PONDER), (1.92, pose(PONDER, tilt=3, look=12))),
    "sway": gesture(2.4, (.54, DANCE), (1.2, pose(hips=(0, 0, -.11), lh=(.5, .4, -.4), rh=(.5, .4, -.4))),
                    (1.82, pose(DANCE, bend=-13, tilt=13, twist=-18, hips=(.065, 0, -.06), lh=DANCE["rh"], rh=DANCE["lh"])), loop=True),
    "recoil": gesture(1.85, (.28, FLINCH), (.94, pose(FLINCH, tilt=-9, look=15))),
    "idle": {"seconds": 2.6, "keys": [(0, REST), (1.3, pose(hips=(0, 0, -.006), lean=3)), (2.6, REST)], "loop": True},
    "guard": {"seconds": 1.2, "keys": [(0, GUARD), (.6, pose(GUARD, hips=(0, .01, -.105), lh=(-.04, .63, -.14))), (1.2, GUARD)], "loop": True},
    "walk": {"seconds": 1.1, "gait": (.30, .10, 5, .30)},  # stride, foot lift, lean, arm swing
    "run": {"seconds": .56, "gait": (.52, .30, 20, .62)},
    "jump": {"seconds": 1.1, "keys": [(0, GUARD), (.25, pose(GUARD, hips=(0, 0, -.28), lean=24, lh=(.2, -.4, -.7), rh=(.2, -.45, -.7))),
                                      (.55, pose(GUARD, up=.75, lean=4, lh=(.35, .4, .5), rh=(.35, .3, .5), lf=(.10, .22, .25), rf=(.13, -.2, .30), lt=25, rt=35)),
                                      (.85, pose(GUARD, hips=(0, 0, -.30), lean=26)), (1.1, GUARD)]},
    "dodge": {"seconds": .8, "keys": [(0, GUARD), (.16, pose(GUARD, side=.32, fwd=-.18, hips=(0, -.05, -.24), bend=20, lean=-6)),
                                      (.5, pose(GUARD, side=.32, fwd=-.18, hips=(0, -.03, -.18), bend=12)), (.8, pose(GUARD, fwd=-.10))]},
    "block": {"seconds": 1.0, "keys": [(0, GUARD), (.14, BLOCK), (.8, BLOCK), (1.0, GUARD)]},
    "punch_jab": _attack(.24, .75, "lh", "head", pose(GUARD, twist=4, lh=(.02, .40, -.05)),
                         pose(GUARD, hips=(0, .16, -.12), hip_yaw=-34, twist=-26, lean=12, lh=(-.14, .99, .08), lf=(.10, .55, 0), rf=(.15, -.36, 0), rt=30), stop=2),
    "punch_cross": _attack(.30, .85, "rh", "head", pose(GUARD, twist=-34, hip_yaw=-34, rh=(.10, .02, -.12)),
                           pose(GUARD, hips=(0, .20, -.14), hip_yaw=24, twist=30, lean=16, rh=(-.16, .99, .06), lh=(.02, .30, -.10), lf=(.12, .52, 0), rf=(.10, -.46, 0), rt=42), stop=2),
    "punch_heavy": _attack(.46, 1.2, "rh", "chest", pose(GUARD, hips=(0, -.12, -.22), hip_yaw=-46, twist=-50, lean=6, rh=(.34, -.50, -.10), lh=(-.05, .80, .05)),
                           pose(GUARD, hips=(0, .28, -.20), hip_yaw=30, twist=40, lean=24, rh=(-.14, 1.0, .0), lh=(.35, -.35, -.35), lf=(.13, .66, 0), rf=(.10, -.58, 0), rt=48), hold=.16, stop=4),
    "kick_low": _attack(.32, .9, "rf", "knee", pose(GUARD, hip_yaw=-10, rf=(.12, -.2, .22), rt=35),
                        pose(GUARD, hips=(0, .02, -.07), hip_yaw=36, twist=-10, lean=-8, rf=(-.06, .86, .34), rt=20, lf=(.08, .05, 0)), stop=2),
    "kick_high": _attack(.42, 1.1, "rf", "head", pose(GUARD, hip_yaw=8, hips=(0, .02, -.05), rf=(.12, .28, .58), rt=40, lf=(.06, .04, 0)),
                         pose(GUARD, hips=(0, .04, .0), hip_yaw=58, twist=-34, lean=-34, nod=6, rf=(-.02, .72, 1.42), rt=34, lf=(.04, .02, 0), lt=8, lh=(.2, .5, .0), rh=(.45, -.3, -.5)), stop=4),
    "kick_spin": _attack(.56, 1.3, "rf", "chest", pose(GUARD, turn=190, hips=(0, 0, -.12), lean=10, rf=(.12, .2, .35), rt=30, lf=(.06, .02, 0), lh=(.0, .35, -.2), rh=(.0, .3, -.2)),
                         pose(GUARD, turn=360, hips=(0, .04, -.03), hip_yaw=52, twist=-26, lean=-24, rf=(-.02, .88, 1.08), rt=16, lf=(.04, .02, 0), lt=10, lh=(.35, .4, .1), rh=(.6, -.2, -.3)),
                         after=pose(GUARD, turn=360), stop=4),
    "final_blow": _attack(.62, 1.7, "rh", "chest", pose(GUARD, hips=(0, -.16, -.34), hip_yaw=-56, twist=-58, lean=16, nod=-6, rh=(.30, -.62, -.24), lh=(-.02, .84, -.05), lf=(.12, .5, 0), rf=(.16, -.5, 0)),
                          pose(GUARD, hips=(0, .34, -.24), hip_yaw=34, twist=44, lean=30, nod=-14, rh=(-.12, 1.0, .02), lh=(.42, -.55, -.10), lf=(.14, .78, 0), rf=(.10, -.70, 0), rt=54), hold=.7, stop=4),
    "hit_light": {"seconds": .7, "keys": [(0, GUARD), (.07, HURT), (.25, HURT), (.7, GUARD)], "face": "hurt"},
    "hit_heavy": {"seconds": 1.1, "keys": [(0, GUARD), (.08, pose(HURT, lean=-24, nod=-24, twist=34, lh=(.55, .4, .0), rh=(.6, .3, -.05))),
                                           (.45, pose(HURT, fwd=-.45, lean=14, nod=16, hips=(0, -.12, -.20))), (1.1, pose(GUARD, fwd=-.5))], "face": "hurt"},
    "thrown_back": {"seconds": 1.0, "keys": [(0, GUARD), (.08, pose(HURT, lean=26, nod=20, hips=(0, -.22, -.05), lh=(.2, .9, .1), rh=(.2, .9, .0))),
                                             (.40, pose(LYING, pitch=-40, up=.18, fwd=-1.1, lean=22, lh=(.3, .8, .4), rh=(.3, .8, .3), lf=(.14, .45, .25), rf=(.2, .35, .4))),
                                             (.72, pose(LYING, fwd=-1.75)), (.82, pose(LYING, fwd=-1.85, up=-.67)), (1.0, pose(LYING, fwd=-1.95))], "face": "hurt", "stay": True, "lands": .82},
    "knockdown": {"seconds": 1.3, "keys": [(0, GUARD), (.10, pose(HURT, lean=30, nod=26, hips=(0, -.30, -.08), lh=(.1, .9, .0), rh=(.1, .9, -.1), fwd=-.1)),
                                           (.55, pose(LYING, pitch=-46, up=.02, fwd=-.9, lean=10, lh=(.4, .7, .5), rh=(.5, .6, .4), lf=(.14, .3, .1), rf=(.2, .3, .25))),
                                           (.95, pose(LYING, fwd=-1.35)), (1.05, pose(LYING, fwd=-1.4, up=-.68)), (1.3, pose(LYING, fwd=-1.4))], "face": "hurt", "stay": True, "lands": 1.05},
    "get_up": {"seconds": 3.2, "keys": [(0, pose(KNEEL, lean=52, nod=30, hips=(0, .02, -.50))), (.9, KNEEL), (1.7, pose(KNEEL, lean=26, nod=2)),
                                        (2.4, pose(GUARD, hips=(0, .04, -.24), lean=26, nod=6)), (3.2, GUARD)]},
    "power_up": {"seconds": 1.1, "keys": [(0, GUARD), (.35, pose(hips=(0, 0, -.24), lean=26, nod=22, lh=(.10, .30, -.52), rh=(.10, .30, -.52), lf=(.26, .10, 0), rf=(.26, -.14, 0))),
                                          (.62, pose(hips=(0, 0, -.16), lean=-9, nod=-9, lh=(.42, -.18, -.62), rh=(.42, -.18, -.62), lf=(.27, .12, 0), rf=(.27, -.16, 0))),
                                          (1.1, pose(hips=(0, 0, -.15), lean=-7, nod=-6, lh=(.40, -.16, -.62), rh=(.40, -.16, -.62), lf=(.27, .12, 0), rf=(.27, -.16, 0)))], "stay": True, "tremble": .006},
}
ATTACKS = [name for name, move in MOVES.items() if "contact" in move]

# What the voice direction adds to the body of the speaker, at full strength.
BODIES = {
    "still": {}, "relaxed": {"lean": -3, "nod": -3, "tilt": 3},
    "lean_in": {"lean": 12, "nod": 4}, "forward_tense": {"lean": 10, "nod": 5},
    "chest_out_arms_back": {"lean": -9, "nod": -8, "lh": (.46, -.30, -.60), "rh": (.46, -.30, -.60)},
    "shoulders_drop": {"lean": 10, "nod": 16, "hips": (0, 0, -.02)},
    "lean_away": {"lean": -12, "nod": -2, "hips": (0, -.06, -.04)}, "head_tilt": {"tilt": 13, "nod": 2},
}


def mix(a, b, f):
    out = {}
    for name, value in a.items():
        other = b[name]
        out[name] = tuple(x + (y - x) * f for x, y in zip(value, other)) if isinstance(value, tuple) else value + (other - value) * f
    return out


def ease(f):
    f = min(1.0, max(0.0, f))
    return f * f * (3 - 2 * f)


def gait(name, t):
    """A foot on the ground moves back exactly as fast as the body moves forward, so feet do not slide."""
    move = MOVES[name]
    stride, lift, lean, swing = move["gait"]
    phase = t / move["seconds"]

    def foot(p):
        p %= 1
        if p < .5:
            return stride * (1 - 4 * p), 0.0, 0.0
        q = (p - .5) * 2
        return stride * (2 * ease(q) - 1), lift * math.sin(math.pi * q), 40 * math.sin(math.pi * q)
    (lx, lz, lt), (rx, rz, rt) = foot(phase), foot(phase + .5)
    bent = .35 if name == "run" else .05
    arm = swing * math.cos(2 * math.pi * phase)
    return pose(hips=(0, 0, -.05 - .025 * math.cos(4 * math.pi * phase)), lean=lean, nod=lean * .4, hip_yaw=-6 * math.cos(2 * math.pi * phase), twist=16 * math.cos(2 * math.pi * phase) * (swing > .5),
                lh=(.10, -arm * .7 + bent * .6, -.90 + bent), rh=(.10, arm * .7 + bent * .6, -.90 + bent), lf=(.08, lx, lz), rf=(.08, rx, rz), lt=lt, rt=rt)


def speed(name, leg):
    """Metres each second for a body with this leg length."""
    stride = MOVES[name]["gait"][0]
    return 4 * stride * leg / MOVES[name]["seconds"]


def sample(name, t):
    move = MOVES[name]
    if "gait" in move:
        return gait(name, t)
    t = t % move["seconds"] if move.get("loop") else min(t, move["seconds"])
    keys = move["keys"]
    for (t0, a), (t1, b) in zip(keys, keys[1:]):
        if t <= t1:
            f = (t - t0) / (t1 - t0)
            # A strike speeds up until it lands. Everything else starts and ends softly.
            return mix(a, b, f * f if t1 == move.get("contact") else ease(f))
    return dict(keys[-1][1])


def freeze(t, stops):
    """Turns film time into body time: at each hit both bodies stand still for a moment."""
    for moment, seconds in stops:
        if t > moment:
            t -= min(seconds, t - moment)
    return t


class Part:
    """Everything one character does in one shot."""

    def __init__(self, base, leg, length):
        self.base, self.leg, self.length, self.acts, self.start_fwd = base, leg, length, [], 0.0

    def add(self, name, start, **more):
        self.acts.append({"move": name, "start": start, "lunge": 0.0, "rise": 0.0, **more})
        self.acts.sort(key=lambda act: act["start"])

    def settle(self):
        """Whoever walks in arrives at their place, so they have to start further back."""
        self.start_fwd = -sum(self._walked(n, self.length) for n in range(len(self.acts)))

    def _until(self, n):
        return self.acts[n + 1]["start"] if n + 1 < len(self.acts) else self.length

    def _walked(self, n, t):
        act = self.acts[n]
        return speed(act["move"], self.leg) * max(0, min(t, self._until(n)) - act["start"]) if "gait" in MOVES[act["move"]] else 0.0

    def at(self, t, count=None):
        """The pose at body time t. `fwd` is the distance from the character's place."""
        n = next((i for i in reversed(range(len(self.acts) if count is None else count)) if self.acts[i]["start"] <= t), None)
        if n is None:
            return {**sample(self.base, t), "fwd": self.start_fwd}
        act = self.acts[n]
        move, local = MOVES[act["move"]], t - act["start"]
        now = sample(act["move"], local)
        now["fwd"] += now["step"] * act["lunge"] + self._walked(n, t)
        now["up"] += now["aim"] * act["rise"]
        before = self.at(act["start"], n)
        origin = before["fwd"] if n or self.start_fwd else 0.0
        if act["start"] > 0 and local < .12:
            now = {**mix({**before, "fwd": 0.0, "turn": now["turn"]}, now, ease(local / .12))}
        end = move["seconds"]
        if local > end and not move.get("loop") and not move.get("stay") and "gait" not in move:
            rest = {**sample(self.base, t), "fwd": now["fwd"], "side": now["side"], "turn": now["turn"]}
            now = mix(now, rest, ease((local - end) / .3))
        now["fwd"] += origin
        return now

    def doing(self, t):
        act = next((a for a in reversed(self.acts) if a["start"] <= t), None)
        return act if act and (t - act["start"] <= MOVES[act["move"]]["seconds"] or MOVES[act["move"]].get("stay") or MOVES[act["move"]].get("loop") or "gait" in MOVES[act["move"]]) else None


def fight(shot, reactions):
    """When every blow of a shot arrives and what it does. The picture and the sound both follow this.

    reactions: {attack: reaction}. Returns the blows in order, and the moments at which somebody falls to the ground.
    `moment` is in body time. `time` is in film time, which is later, because both bodies stand still for a moment at every hit.
    """
    length, parts, stops, blows = shot["frames"] / FPS, {}, [], []
    for action in shot["actions"]:
        for name in filter(None, (action["who"], action.get("target"))):
            parts.setdefault(name, Part("guard", 1, length))
        parts[action["who"]].add(action["move"], action["start"])

    def film(moment):
        return moment + sum(seconds for start, seconds in stops if start < moment)

    order = sorted((a["start"] + MOVES[a["move"]]["contact"], n, a) for n, a in enumerate(shot["actions"]) if a["move"] in ATTACKS and a.get("target"))
    for moment, _, action in order:
        if moment >= length or action["who"] == action["target"]:
            continue
        defender = parts[action["target"]]
        answer = defender.doing(moment)
        answer = answer["move"] if answer else None
        blow = {"action": action, "moment": moment, "answer": answer, "hit": answer not in ("dodge", "jump"), "reaction": None,
                "time": 2 * math.ceil(round((moment + sum(seconds for _, seconds in stops)) * FPS / 2, 4)) / FPS}
        blows.append(blow)
        if blow["hit"]:
            stops.append((moment, MOVES[action["move"]]["stop"] / FPS))
            planned = any(a["who"] == action["target"] and abs(a["start"] - moment) < .4 and MOVES[a["move"]].get("face") for a in shot["actions"])
            if answer != "block" and not planned:
                blow["reaction"] = reactions[action["move"]]
                defender.add(blow["reaction"], moment)
    falls = []
    for part in parts.values():
        for act, after in zip(part.acts, [*part.acts[1:], None]):
            ground = act["start"] + MOVES[act["move"]].get("lands", math.inf)
            if ground < length and (not after or after["start"] > ground):
                falls.append(film(ground))
    return blows, sorted(falls)


def speak(pose_now, body, strength, talking):
    """Adds the voice direction to the body. `talking` is 0 to 1 and nods with the voice."""
    amount, out = .4 + .6 * strength, dict(pose_now)
    for name, value in BODIES[body].items():
        if name in ("lh", "rh"):
            out[name] = tuple(x + (y - x) * amount * .8 for x, y in zip(out[name], value))
        elif name == "hips":
            out[name] = tuple(x + y * amount for x, y in zip(out[name], value))
        else:
            out[name] += value * amount
    for hand in ("lh", "rh"):  # raised fists would hide the face from the camera
        x, y, z = out[hand]
        out[hand] = (x + .10, y * .85, z - .30) if z > -.35 else (x, y, z)
    out["nod"] -= 3.5 * talking
    return out
