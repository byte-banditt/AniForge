"""The 28 moves as poses, and who does what at which moment of a shot. Plain Python, no Blender in here.

A pose says where the hands and feet are, not how each joint bends, so it fits a body of any size.
Hands: (outwards, forwards, up) from the shoulder, in arm lengths. Feet: (outwards, forwards, up) from the ground
below the hips, in leg lengths. Hips: the same, as an offset. Angles are degrees. Whole-body offsets are metres.

A blow is a chain, and each link starts the next one: weight goes onto one foot, the hips turn, the chest follows,
the limb snaps out last and comes back the way it went. So hips lead and head and free hand arrive late.
"""

import math
from functools import lru_cache

FPS = 24
VERSION = 2  # one more whenever the moves look different, so drafts are drawn again
REST = {
    "turn": 0, "pitch": 0, "fwd": 0, "up": 0, "side": 0,  # the whole body
    "hips": (0, 0, 0), "hip_yaw": 0, "lean": 2, "twist": 0, "bend": 0, "nod": 0, "look": 0, "tilt": 0,
    "hip_roll": 0,  # lifts the right side of the hips
    "lh": (.16, .10, -.93), "rh": (.16, .04, -.93), "lf": (.12, .03, 0), "rf": (.13, -.05, 0), "lt": 0, "rt": 0,  # lt, rt: toes down
    "lk": (.18, 1, .15), "rk": (.18, 1, .15), "ly": 0, "ry": 0,  # where the knee points, seen from the foot, and how far the foot is turned out
    "step": 0,  # how much of the way to the target is done
    "aim": 0,   # how strongly the striking hand or foot goes for its target's height
}


def pose(base=REST, **changes):
    return {**base, **changes}


GUARD = pose(hips=(0, .01, -.11), hip_yaw=-26, twist=-14, lean=11, nod=7, lh=(-.02, .62, .00), rh=(-.12, .36, -.02), lf=(.11, .34, 0), rf=(.17, -.32, 0), rt=22, lt=2)
BLOCK = pose(GUARD, hips=(0, -.07, -.17), hip_yaw=-14, lean=9, twist=-4, nod=17, lh=(-.20, .40, .24), rh=(-.22, .46, .16), rt=30)
LYING = pose(pitch=-84, up=-.72, lean=-4, nod=14, lh=(.75, .1, -.35), rh=(.8, .0, -.1), lf=(.16, .02, .06), rf=(.22, .1, .22))
KNEEL = pose(hips=(0, .02, -.47), hip_yaw=-10, lean=34, nod=18, lh=(.05, .55, -.52), rh=(.05, .62, -.78), lf=(.13, .36, 0), rf=(.14, -.42, .02), rt=62)
HURT = pose(GUARD, hips=(0, -.10, -.10), lean=-12, nod=-20, twist=14, look=12, lh=(.30, .30, -.25), rh=(.34, .20, -.30))


def _attack(contact, seconds, limb, target, *keys, stop=2):
    """keys: (time, pose, how much of the step is done). The pose at `contact` is the blow. It arrives at full speed and stops dead.

    `stop` is how many frames both bodies freeze when it lands: even, because bodies move on every second frame."""
    path = [(0, GUARD)] + [(t, {**one, "step": done, "aim": max(0.0, 1 - abs(t - contact) * 6)}) for t, one, done in keys]
    return {"seconds": seconds, "keys": path, "contact": contact, "limb": limb, "target": target, "stop": stop}


# The kicks. The support foot turns away from the target, the hips roll over, and only then the knee opens.
CHAMBER = pose(GUARD, hips=(0, .10, .0), hip_yaw=36, hip_roll=18, twist=-16, lean=-15, nod=6, lf=(.09, .22, 0), ly=70, lt=14, rf=(.40, .02, .84), rk=(1, .75, .75), rt=46,
               lh=(-.08, .42, .10), rh=(.12, .22, -.20))
HIGH = pose(GUARD, hips=(0, .05, .03), hip_yaw=82, hip_roll=34, twist=-30, lean=-40, nod=0, tilt=-6, lf=(.08, .20, 0), ly=98, lt=26, rf=(-.04, .80, 1.42), rk=(.9, .3, .7), rt=44,
            lh=(-.12, .34, .12), rh=(.44, -.34, -.60))
LOW = pose(GUARD, hips=(0, .13, -.08), hip_yaw=64, hip_roll=8, twist=-34, lean=-14, bend=-8, nod=8, lf=(.12, .30, 0), ly=82, lt=16, rf=(-.08, .88, .34), rk=(.8, .7, .1), rt=40,
           lh=(-.12, .36, .12), rh=(.46, -.34, -.60))
SIDE = pose(GUARD, turn=-360, hips=(0, .05, .0), hip_yaw=88, hip_roll=30, twist=-34, lean=-42, nod=2, lf=(.06, .10, 0), ly=112, lt=24, rf=(-.02, 1.2, 1.06), rk=(.8, .2, .9), rt=-16,
            lh=(-.10, .34, .06), rh=(.34, .10, -.45))
CROUCH = pose(GUARD, hips=(0, -.05, -.32), hip_yaw=-34, twist=-24, lean=30, nod=20, lh=(.02, .42, -.42), rh=(.22, .02, -.62), lf=(.13, .40, 0), rf=(.18, -.38, 0), rt=34)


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
    "guard": {"seconds": 1.2, "keys": [(0, GUARD), (.34, pose(GUARD, hips=(0, .05, -.135), lean=13, twist=-11, lh=(-.02, .60, -.04), rh=(-.12, .38, .01), rt=27)),
                                       (.76, pose(GUARD, hips=(0, -.03, -.115), lean=10, twist=-17, lh=(-.02, .63, .03), rh=(-.12, .34, -.05), rt=18)), (1.2, GUARD)], "loop": True},
    "walk": {"seconds": 1.1, "gait": (.30, .10, 5, .30)},  # stride, foot lift, lean, arm swing
    "run": {"seconds": .56, "gait": (.52, .30, 20, .62)},
    "jump": {"seconds": 1.1, "keys": [(0, GUARD), (.22, pose(GUARD, hips=(0, -.02, -.34), lean=32, nod=2, lh=(.24, -.50, -.62), rh=(.24, -.54, -.62), lt=16, rt=26)),
                                      (.36, pose(GUARD, up=.42, lean=8, hip_yaw=-10, lh=(.30, .52, .40), rh=(.30, .44, .44), lf=(.10, .06, .02), rf=(.12, -.10, .02), lt=52, rt=52)),
                                      (.56, pose(GUARD, up=.78, lean=16, nod=8, lh=(.52, .20, .30), rh=(.52, .10, .30), lf=(.12, .30, .46), rf=(.15, -.02, .40), lt=30, rt=40)),
                                      (.76, pose(GUARD, up=.26, lean=12, nod=16, lh=(.50, .30, .10), rh=(.50, .20, .10), lf=(.13, .26, .06), rf=(.16, -.22, .10), lt=18, rt=26)),
                                      (.88, pose(GUARD, hips=(0, .02, -.36), lean=34, nod=12, lh=(.34, .34, -.46), rh=(.34, .24, -.50), rt=30)), (1.1, GUARD)]},
    "dodge": {"seconds": .8, "keys": [(0, GUARD), (.08, pose(GUARD, hips=(0, -.02, -.16), bend=-6)),
                                      (.22, pose(GUARD, side=.34, fwd=-.16, hips=(.03, -.05, -.31), bend=30, twist=12, lean=10, nod=10, tilt=10, lf=(.24, .20, 0), rf=(.10, -.30, 0), rt=36)),
                                      (.46, pose(GUARD, side=.32, fwd=-.18, hips=(0, -.02, -.24), bend=14, lean=16, lf=(.18, .28, 0))), (.8, pose(GUARD, fwd=-.10))]},
    "block": {"seconds": 1.0, "keys": [(0, GUARD), (.12, BLOCK), (.30, pose(BLOCK, hips=(0, -.12, -.20), lean=13)), (.72, BLOCK), (1.0, GUARD)]},
    "punch_jab": _attack(.24, .75, "lh", "head",
                         (.10, pose(GUARD, hips=(0, -.02, -.14), twist=2, lean=9, lh=(-.02, .42, -.02), lf=(.11, .36, .04)), .1),
                         (.24, pose(GUARD, hips=(0, .18, -.14), hip_yaw=-42, twist=-32, lean=15, nod=12, tilt=-5, lh=(-.16, .99, .08), rh=(-.18, .27, .10), lf=(.11, .54, 0), rf=(.15, -.34, 0), rt=38), 1),
                         (.30, pose(GUARD, hips=(0, .18, -.14), hip_yaw=-42, twist=-32, lean=15, nod=12, tilt=-5, lh=(-.16, .99, .08), rh=(-.18, .27, .10), lf=(.11, .54, 0), rf=(.15, -.34, 0), rt=38), 1),
                         (.43, pose(GUARD, hips=(0, .09, -.13), hip_yaw=-30, twist=-14, lh=(-.02, .50, .06), rh=(-.14, .34, .04)), .95), (.75, GUARD, .5)),
    "punch_cross": _attack(.30, .85, "rh", "head",
                           (.14, pose(GUARD, hips=(0, -.03, -.17), hip_yaw=-44, twist=-26, lean=9, bend=-5, rh=(-.02, .08, .02), lh=(-.04, .68, .06), rt=8), .1),
                           (.30, pose(GUARD, hips=(0, .24, -.16), hip_yaw=34, twist=30, lean=20, bend=7, nod=12, tilt=5, rh=(-.18, .99, .06), lh=(-.12, .26, .08), lf=(.14, .52, 0), rf=(.11, -.42, 0), rt=56, ry=-34), 1),
                           (.37, pose(GUARD, hips=(0, .25, -.16), hip_yaw=36, twist=33, lean=21, bend=7, nod=12, tilt=5, rh=(-.18, .99, .06), lh=(-.12, .26, .08), lf=(.14, .52, 0), rf=(.11, -.42, 0), rt=56, ry=-34), 1),
                           (.54, pose(GUARD, hips=(0, .12, -.14), hip_yaw=0, twist=4, rh=(-.06, .46, -.02), rt=34), .95), (.85, GUARD, .55)),
    "punch_heavy": _attack(.46, 1.2, "rh", "chest",
                           (.14, pose(GUARD, hips=(0, -.06, -.19), hip_yaw=-40, twist=-30, lean=12, rh=(.18, -.10, -.22)), 0),
                           (.29, pose(GUARD, hips=(0, -.17, -.25), hip_yaw=-58, twist=-58, lean=0, bend=-12, look=16, rh=(.42, -.58, .04), lh=(-.04, .88, .14), lf=(.12, .40, .16), lt=-12, rt=4), .1),
                           (.39, pose(GUARD, hips=(0, .12, -.29), hip_yaw=-6, twist=-52, lean=14, bend=-6, rh=(.44, -.40, -.04), lh=(.06, .66, .02), lf=(.13, .66, 0), rf=(.14, -.48, 0), rt=40), .7),
                           (.46, pose(GUARD, hips=(0, .32, -.24), hip_yaw=38, twist=44, lean=30, bend=12, nod=6, rh=(-.16, 1.0, .0), lh=(.40, -.44, -.30), lf=(.14, .68, 0), rf=(.11, -.58, 0), rt=60, ry=-30), 1),
                           (.63, pose(GUARD, hips=(0, .35, -.25), hip_yaw=42, twist=50, lean=33, bend=13, nod=4, rh=(-.20, .99, -.02), lh=(.42, -.50, -.26), lf=(.14, .68, 0), rf=(.11, -.58, 0), rt=62, ry=-30), 1),
                           (.88, pose(GUARD, hips=(0, .16, -.20), hip_yaw=4, twist=10, lean=20, rh=(.02, .48, -.18), lh=(.14, .30, -.18), rt=40), 1), (1.2, GUARD, 1), stop=4),
    "kick_low": _attack(.32, .9, "rf", "knee",
                        (.12, pose(GUARD, hips=(0, .12, -.13), hip_yaw=-20, twist=-6, lean=9, lf=(.15, .38, 0), ly=36, rt=52), .15),
                        (.22, pose(GUARD, hips=(0, .15, -.08), hip_yaw=20, hip_roll=6, twist=-14, lean=0, lf=(.14, .34, 0), ly=62, lt=8, rf=(.42, -.10, .34), rk=(1, .8, .2), rt=44, lh=(-.06, .46, .10), rh=(.10, .10, -.30)), .6),
                        (.32, LOW, 1), (.42, pose(LOW, rf=(-.18, .84, .32), hip_yaw=72), 1),
                        (.56, pose(GUARD, hips=(0, .12, -.07), hip_yaw=34, hip_roll=8, twist=-16, lean=-4, lf=(.13, .30, 0), ly=66, rf=(.24, .30, .44), rk=(.8, 1, .3), rt=40, rh=(.12, .16, -.24)), 1),
                        (.74, pose(GUARD, hips=(0, .06, -.11), hip_yaw=-6, ly=24, rf=(.18, -.14, .08), rt=34), 1), (.9, GUARD, 1)),
    "kick_high": _attack(.42, 1.1, "rf", "head",
                         (.10, pose(GUARD, hips=(0, -.03, -.19), lean=19, twist=-22, nod=9, rh=(-.06, .26, -.08)), 0),
                         (.20, pose(GUARD, hips=(0, .15, -.09), hip_yaw=-6, twist=-10, lean=8, lf=(.11, .28, 0), ly=38, rf=(.24, -.26, .16), rk=(.6, 1, .2), rt=56, lh=(-.06, .50, .08), rh=(.06, .24, -.12)), .3),
                         (.32, CHAMBER, .8), (.42, HIGH, 1), (.53, pose(HIGH, rf=(-.20, .76, 1.36), hip_yaw=90, lean=-38), 1),
                         (.68, pose(CHAMBER, hip_yaw=48, lean=-20, rf=(.30, .26, .86)), 1), (.88, pose(GUARD, hips=(0, .08, -.10), hip_yaw=2, lean=10, ly=26, rf=(.20, -.10, .12), rk=(.4, 1, .2), rt=36), 1), (1.1, GUARD, 1), stop=4),
    "kick_spin": _attack(.56, 1.3, "rf", "chest",
                         (.12, pose(GUARD, hips=(0, .02, -.20), hip_yaw=-8, twist=22, lean=14, ly=-24, rt=30), 0),
                         (.27, pose(GUARD, turn=-140, hips=(0, .08, -.15), look=-60, lean=14, twist=-26, lf=(.07, .10, 0), ly=10, lt=16, rf=(.14, .10, .10), rt=40, lh=(-.14, .30, -.02), rh=(-.14, .30, -.02)), .2),
                         (.42, pose(GUARD, turn=-300, hips=(0, .07, -.04), hip_yaw=34, hip_roll=16, look=-24, lean=-10, twist=-24, lf=(.06, .06, 0), ly=70, lt=20, rf=(.16, .34, .80), rk=(.5, .8, 1), rt=0,
                                    lh=(-.12, .32, .02), rh=(-.08, .30, -.08)), .7),
                         (.56, SIDE, 1), (.68, pose(SIDE, rf=(-.02, 1.2, 1.04)), 1),
                         (.86, pose(GUARD, turn=-360, hips=(0, .06, -.02), hip_yaw=50, hip_roll=16, lean=-16, twist=-20, lf=(.07, .12, 0), ly=74, lt=8, rf=(.14, .36, .72), rk=(.6, .9, .8), rt=10), 1),
                         (1.08, pose(GUARD, turn=-360, hips=(0, .06, -.14), hip_yaw=2, lean=14, ly=20, rf=(.18, -.12, .06), rt=36), 1), (1.3, pose(GUARD, turn=-360), 1), stop=4),
    "final_blow": _attack(.62, 1.7, "rh", "chest",
                          (.15, CROUCH, 0), (.33, pose(GUARD, hips=(0, -.20, -.35), hip_yaw=-62, twist=-62, lean=6, bend=-14, nod=-2, look=20, rh=(.40, -.66, -.02), lh=(-.04, .92, .10), lf=(.12, .52, 0), rf=(.17, -.50, 0), rt=10), 0),
                          (.44, pose(GUARD, hips=(0, -.23, -.37), hip_yaw=-66, twist=-66, lean=4, bend=-15, nod=-4, look=22, rh=(.40, -.70, .02), lh=(-.04, .93, .12), lf=(.12, .52, .02), rf=(.17, -.50, 0), rt=6), .05),
                          (.55, pose(GUARD, hips=(0, .16, -.33), hip_yaw=-4, twist=-58, lean=20, bend=-6, rh=(.44, -.44, -.06), lh=(.10, .62, .0), lf=(.15, .84, .05), rf=(.14, -.60, 0), rt=48), .7),
                          (.62, pose(GUARD, hips=(0, .38, -.29), hip_yaw=42, twist=48, lean=36, bend=14, nod=-10, rh=(-.16, 1.0, .02), lh=(.46, -.62, -.06), lf=(.15, .84, 0), rf=(.11, -.72, 0), rt=64, ry=-30), 1),
                          (.80, pose(GUARD, hips=(0, .42, -.31), hip_yaw=46, twist=55, lean=39, bend=15, nod=-13, rh=(-.20, .99, .02), lh=(.48, -.66, .0), lf=(.15, .84, 0), rf=(.11, -.72, 0), rt=66, ry=-30), 1),
                          (1.32, pose(GUARD, hips=(0, .41, -.31), hip_yaw=45, twist=54, lean=38, bend=15, nod=-12, rh=(-.20, .99, .0), lh=(.47, -.65, -.02), lf=(.15, .84, 0), rf=(.11, -.72, 0), rt=66, ry=-30), 1),
                          (1.7, GUARD, 1), stop=4),
    "hit_light": {"seconds": .7, "keys": [(0, GUARD), (.06, pose(HURT, nod=-28, look=26, lean=-4, twist=8)), (.17, HURT), (.36, pose(GUARD, hips=(0, -.06, -.15), lean=18, nod=16, lh=(.10, .48, -.20), rh=(.06, .34, -.20))), (.7, GUARD)], "face": "hurt"},
    "hit_heavy": {"seconds": 1.1, "keys": [(0, GUARD), (.07, pose(HURT, lean=-18, nod=-36, twist=30, look=20, lh=(.44, .52, .06), rh=(.50, .40, .02))),
                                           (.20, pose(HURT, fwd=-.20, hips=(0, -.16, -.10), lean=-30, bend=10, nod=-30, twist=42, lh=(.70, .34, .10), rh=(.72, .10, .06), rf=(.18, -.44, .12), rt=36)),
                                           (.36, pose(HURT, fwd=-.40, hips=(0, -.14, -.20), lean=-8, nod=6, twist=20, look=0, lh=(.44, .40, -.30), rh=(.36, .20, -.50), rf=(.18, -.46, 0), rt=20)),
                                           (.56, pose(HURT, fwd=-.48, hips=(0, -.08, -.30), lean=36, nod=30, twist=6, look=0, lh=(.06, .38, -.66), rh=(-.20, .30, -.52), rf=(.18, -.40, 0), rt=30)),
                                           (.80, pose(GUARD, fwd=-.50, hips=(0, -.02, -.20), lean=26, nod=12, rh=(-.10, .32, -.30))), (1.1, pose(GUARD, fwd=-.5))], "face": "hurt"},
    "thrown_back": {"seconds": 1.0, "keys": [(0, GUARD), (.07, pose(HURT, lean=40, nod=30, look=0, hips=(0, -.34, -.02), lh=(.16, .96, .10), rh=(.18, .96, .02), lf=(.13, .30, 0), rf=(.18, -.24, .02), rt=40)),
                                             (.22, pose(LYING, pitch=-10, up=.20, fwd=-.60, lean=38, nod=30, hips=(0, -.12, 0), lh=(.20, .96, .30), rh=(.24, .94, .18), lf=(.13, .72, .30), rf=(.20, .58, .40), lt=30, rt=40)),
                                             (.42, pose(LYING, pitch=-42, up=.22, fwd=-1.12, lean=22, lh=(.34, .82, .50), rh=(.40, .78, .36), lf=(.14, .46, .28), rf=(.22, .34, .46), lt=30, rt=20)),
                                             (.60, pose(LYING, pitch=-70, up=-.24, fwd=-1.52, lean=6, nod=30, lh=(.60, .50, .60), rh=(.66, .44, .44), lf=(.15, .24, .24), rf=(.22, .16, .40))),
                                             (.72, pose(LYING, fwd=-1.75)), (.80, pose(LYING, fwd=-1.84, up=-.64, lean=6, nod=26, lf=(.18, .14, .24), rf=(.24, .14, .36))), (.90, pose(LYING, fwd=-1.92)), (1.0, pose(LYING, fwd=-1.95))], "face": "hurt", "stay": True, "lands": .82},
    "knockdown": {"seconds": 1.3, "keys": [(0, GUARD), (.08, pose(HURT, lean=42, nod=34, look=0, hips=(0, -.36, -.06), lh=(.12, .96, .02), rh=(.14, .96, -.08), fwd=-.10, rf=(.18, -.36, 0), rt=30)),
                                           (.26, pose(HURT, lean=10, nod=-10, look=0, hips=(0, -.30, -.10), fwd=-.42, lh=(.44, .80, .30), rh=(.52, .70, .20), lf=(.14, .40, .08), lt=-14, rf=(.20, -.40, 0), rt=10)),
                                           (.56, pose(LYING, pitch=-44, up=.0, fwd=-.92, lean=8, lh=(.50, .72, .52), rh=(.60, .60, .40), lf=(.14, .34, .16), rf=(.22, .26, .06))),
                                           (.95, pose(LYING, fwd=-1.35)), (1.03, pose(LYING, fwd=-1.39, up=-.66, lean=4, nod=24, lf=(.18, .10, .18), rf=(.24, .14, .30))), (1.14, pose(LYING, fwd=-1.4)), (1.3, pose(LYING, fwd=-1.4))], "face": "hurt", "stay": True, "lands": 1.05},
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


# --- temperament: how somebody stands, walks and gestures ---

def _acts(seconds, *beats):
    """Standing still as acting: a weight shift, a look, a small habit. Never the same breath for ever."""
    first = beats[0][1]
    return {"seconds": seconds, "keys": [*beats, (seconds, first)], "loop": True}


_PROUD = pose(hips=(.035, 0, -.008), hip_roll=-5, lean=-5, nod=-7, bend=-3, lh=(.13, .06, -.62), rh=(.13, .04, -.62), lf=(.20, .08, 0), ly=16, rf=(.10, -.04, 0))
_FIERCE = pose(hips=(0, .02, -.045), lean=11, nod=10, lh=(.28, .20, -.82), rh=(.28, .16, -.82), lf=(.17, .12, 0), rf=(.18, -.12, 0), ly=10, ry=10, rt=6)
_PLAYFUL = pose(hips=(.03, 0, -.012), hip_roll=-7, tilt=9, lean=2, twist=6, lh=(-.12, -.26, -.74), rh=(-.12, -.26, -.74), lf=(.08, .02, 0), rf=(.10, .12, .0), rt=-12)
_SHY = pose(hips=(0, -.02, -.02), lean=7, nod=13, look=-16, tilt=6, lh=(-.26, .32, -.70), rh=(-.27, .31, -.70), lf=(.05, .03, 0), rf=(.06, -.02, 0), ly=-22, ry=-18)
_HEAVY = pose(hips=(0, 0, -.045), lean=8, nod=3, lh=(.42, .14, -.80), rh=(.42, .10, -.80), lf=(.24, .06, 0), rf=(.25, -.06, 0), ly=16, ry=18)
_SLY = pose(hips=(-.045, 0, -.014), hip_roll=8, bend=5, lean=-2, tilt=-8, nod=5, look=8, lh=(-.10, .34, -.22), rh=(.14, .02, -.60), lf=(.17, .14, 0), ly=20, rf=(.08, -.03, 0))
_GRACEFUL = pose(hips=(.02, 0, -.004), hip_roll=-4, lean=-2, nod=-2, tilt=3, lh=(-.22, .34, -.60), rh=(-.22, .33, -.64), lf=(.07, .08, 0), ly=14, rf=(.07, -.04, 0), ry=8)
_WEARY = pose(hips=(0, .02, -.05), lean=17, nod=24, tilt=5, twist=5, lh=(.12, .26, -.92), rh=(.12, .24, -.92), lf=(.12, .05, 0), rf=(.14, -.05, 0))
_MACHINE = pose(lean=0, nod=0, lh=(.24, .10, -.90), rh=(.24, .10, -.90), lf=(.15, .02, 0), rf=(.15, .02, 0))
# tempo: speed of everything except blows. gait: stride, foot lift, bounce, roll of the hips, swing of the arms. big: size of gestures.
# face: what the face does when nothing else happens. add: what stays of the posture while walking, gesturing or on guard.
MANNERS = {
    "steady": {},
    "proud": dict(tempo=.88, gait=(1.12, 1.0, .8, 1.1, 1.15), big=1.05, face=("narrow_eyes_small_mouth", .30), add=dict(lean=-6, nod=-7), idle=_acts(
        5.2, (0, _PROUD), (1.6, pose(_PROUD, look=-26, nod=-9, twist=-6)), (2.7, pose(_PROUD, look=-24, nod=-6)), (3.5, pose(_PROUD, hips=(-.02, 0, -.01), hip_roll=4, look=8, nod=-10)))),
    "fierce": dict(tempo=1.12, gait=(1.08, .9, 1.2, 1.2, 1.1), big=1.12, face=("hard_brows_tight_mouth", .55), add=dict(lean=8, nod=5), idle=_acts(
        4.0, (0, _FIERCE), (.9, pose(_FIERCE, tilt=17, nod=6, twist=6)), (1.25, pose(_FIERCE, tilt=-17, nod=6, twist=-6)), (1.7, _FIERCE), (2.8, pose(_FIERCE, hips=(0, .05, -.09), lean=16, lh=(.24, .30, -.70), rh=(.24, .26, -.70))))),
    "playful": dict(tempo=1.16, gait=(.92, 1.5, 2.0, 1.3, 1.2), big=1.15, face=("smile_soft_eyes", .60), add=dict(tilt=5, lean=-2), idle=_acts(
        3.6, (0, _PLAYFUL), (.5, pose(_PLAYFUL, hips=(.0, 0, .0), lt=22, rt=22, rf=(.10, .04, 0), tilt=0)), (.95, pose(_PLAYFUL, hips=(-.03, 0, -.014), hip_roll=7, tilt=-10, twist=-6, rf=(.09, .02, 0), lf=(.10, .12, 0), rt=0, lt=-12)),
        (2.2, pose(_PLAYFUL, hips=(-.03, 0, -.014), hip_roll=7, tilt=-12, look=20, rf=(.09, .02, 0), lf=(.10, .12, 0), rt=0, lt=-12)), (2.8, pose(_PLAYFUL, hips=(0, 0, -.05), lean=8, rf=(.10, .04, 0), rt=0)))),
    "shy": dict(tempo=.92, gait=(.72, .8, .7, .6, .45), big=.72, face=("low_brows_eyes_down", .30), add=dict(lean=5, nod=10), idle=_acts(
        5.0, (0, _SHY), (1.5, pose(_SHY, look=10, nod=4, tilt=2)), (2.0, pose(_SHY, look=12, nod=6)), (2.5, pose(_SHY, look=-22, nod=18, lh=(-.30, .36, -.60), rh=(-.20, .30, -.74))), (3.8, pose(_SHY, look=-20, nod=15, hips=(.02, -.02, -.02))))),
    "heavy": dict(tempo=.78, gait=(.95, .8, 1.5, 2.4, .7), big=.9, face=("calm", 1), add=dict(lean=5, bend=0), idle=_acts(
        5.6, (0, _HEAVY), (1.6, pose(_HEAVY, hips=(.05, 0, -.055), hip_roll=-4, bend=-5, look=14)), (2.8, pose(_HEAVY, hips=(.05, 0, -.05), hip_roll=-4, bend=-4, look=12)), (4.2, pose(_HEAVY, hips=(-.05, 0, -.055), hip_roll=4, bend=5, look=-10)))),
    "sly": dict(tempo=.96, gait=(1.0, .9, .6, 2.0, .8), big=.95, face=("narrow_eyes_small_mouth", .60), add=dict(tilt=-6, nod=4, twist=8), idle=_acts(
        4.6, (0, _SLY), (1.3, pose(_SLY, lh=(-.16, .30, .02), tilt=-12, look=-14)), (2.4, pose(_SLY, lh=(-.16, .30, .04), tilt=-10, look=-18, nod=8)), (3.3, pose(_SLY, lh=(.02, .44, -.30), look=22, tilt=-4)))),
    "graceful": dict(tempo=.90, gait=(.96, 1.0, .5, 1.5, .8), big=1.0, face=("smile_soft_eyes", .28), add=dict(lean=-3, nod=-2), idle=_acts(
        5.4, (0, _GRACEFUL), (1.8, pose(_GRACEFUL, look=18, tilt=-3, nod=2)), (3.4, pose(_GRACEFUL, hips=(-.02, 0, -.006), hip_roll=4, look=-6, tilt=5)))),
    "weary": dict(tempo=.80, gait=(.74, .55, .9, 1.0, .5), big=.75, face=("low_brows_eyes_down", .50), add=dict(lean=11, nod=14), idle=_acts(
        5.0, (0, _WEARY), (1.4, pose(_WEARY, lean=10, nod=10, hips=(0, 0, -.03))), (2.3, pose(_WEARY, lean=21, nod=30, hips=(0, .02, -.065))), (3.6, pose(_WEARY, look=12)))),
    "mechanical": dict(tempo=1.0, gait=(.94, .9, .3, .3, .5), big=.95, face=("calm", 1), add={}, idle=_acts(
        4.0, (0, _MACHINE), (.16, pose(_MACHINE, look=-34)), (1.2, pose(_MACHINE, look=-34)), (1.36, pose(_MACHINE, look=30, twist=8)), (2.4, pose(_MACHINE, look=30, twist=8)), (2.56, pose(_MACHINE, look=0, nod=8)), (3.0, pose(_MACHINE, nod=8)), (3.16, _MACHINE))),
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


# Seconds by which a part of the body is ahead of the limb in a blow or a fall. The hips start, the head comes last.
AHEAD = {"hips": .040, "hip_yaw": .045, "hip_roll": .030, "ly": .045, "twist": .012, "lean": .015, "nod": -.030, "look": -.030, "tilt": -.045}


def _flat(one):
    return [x for value in one.values() for x in (value if isinstance(value, tuple) else (value,))]


def line_up(keys, contact=None):
    """Times, numbers and speeds at every key. Between two keys that go the same way the body flows through. It rests only where it turns back."""
    times, rows = [key[0] for key in keys], [_flat(key[1]) for key in keys]
    speeds_in, speeds_out = [], []
    for i in range(len(times)):
        if i in (0, len(times) - 1):
            speeds_in.append([0.0] * len(rows[0]))
            speeds_out.append([0.0] * len(rows[0]))
            continue
        before, after = times[i] - times[i - 1], times[i + 1] - times[i]
        arrive, leave = [], []
        for a, b, c in zip(rows[i - 1], rows[i], rows[i + 1]):
            u, v = (b - a) / before, (c - b) / after
            through = 0.0 if u * v <= 0 else 3 * (before + after) / ((2 * after + before) / u + (after + 2 * before) / v)
            hit = times[i] == contact
            arrive.append(2.4 * u if hit else through)  # a blow is fastest where it lands
            leave.append(0.0 if hit else through)
        speeds_in.append(arrive)
        speeds_out.append(leave)
    return times, rows, speeds_in, speeds_out


@lru_cache(maxsize=None)
def _track(name, manner=None):
    move = MANNERS[manner]["idle"] if manner else MOVES[name]
    return line_up(move["keys"], move.get("contact"))


def _between(track, t, column):
    times, rows, arrive, leave = track
    if t <= times[0]:
        return rows[0][column]
    i = next((n for n in range(1, len(times)) if t <= times[n]), None)
    if i is None:
        return rows[-1][column]
    long = times[i] - times[i - 1]
    f = (t - times[i - 1]) / long
    a, b, u, v = rows[i - 1][column], rows[i][column], leave[i - 1][column] * long, arrive[i][column] * long
    return a + f * f * (3 - 2 * f) * (b - a) + f * (1 - f) * ((1 - f) * u - f * v)


def gait(name, t, manner=None):
    """A foot on the ground moves back exactly as fast as the body moves forward, so feet do not slide."""
    move, own = MOVES[name], MANNERS[manner or "steady"]
    stride, lift, lean, swing = move["gait"]
    longer, higher, bounce, roll, arms = own.get("gait", (1, 1, 1, 1, 1))
    stride, lift, swing = stride * longer, lift * higher, swing * arms
    phase = t * own.get("tempo", 1) / move["seconds"]
    run = name == "run"

    def foot(p):
        p %= 1
        if p < .5:  # on the ground: the heel lands, the sole rolls over, the ball pushes off
            return stride * (1 - 4 * p), 0.0, (-16 * max(0, 1 - p / .09) if not run else 0) + 34 * ease((p - .32) / .18)
        q = (p - .5) * 2
        return stride * (2 * ease(q) - 1), lift * math.sin(math.pi * q ** .8), 34 * (1 - q) ** 2 + (18 if run else 10) * math.sin(math.pi * q) - (0 if run else 16 * q ** 4)
    (lx, lz, lt), (rx, rz, rt) = foot(phase), foot(phase + .5)
    bent = .35 if run else .05
    turn = math.cos(2 * math.pi * phase)
    arm = swing * turn
    beat = math.sin(2 * math.pi * phase)
    return pose(hips=(.016 * (roll - 1) * beat, 0, -.05 - .025 * bounce * math.cos(4 * math.pi * phase) - .03 * run), hip_yaw=-9 * turn, hip_roll=(5 if run else 3.5) * roll * beat,
                lean=lean, nod=lean * .4, twist=(24 if run else 15) * turn, tilt=1.5 * math.sin(2 * math.pi * phase),
                lh=(.10, -arm * .7 + bent * .6, -.90 + bent + .10 * max(0, -turn)), rh=(.10, arm * .7 + bent * .6, -.90 + bent + .10 * max(0, turn)), lf=(.08, lx, lz), rf=(.08, rx, rz), lt=lt, rt=rt)


def speed(name, leg, manner=None):
    """Metres each second for a body with this leg length."""
    own = MANNERS[manner or "steady"]
    return 4 * MOVES[name]["gait"][0] * own.get("gait", (1,))[0] * leg * own.get("tempo", 1) / MOVES[name]["seconds"]


def sample(name, t, manner=None):
    """The pose at second t of a move. Temperament colours everything but blows and falls: those obey the target."""
    move, own = MOVES[name], MANNERS[manner or "steady"]
    if "gait" in move:
        return coloured(gait(name, t, manner), own, 1)
    if name == "idle" and "idle" in own:
        return _read("idle", t % own["idle"]["seconds"], {}, manner)
    if manner == "mechanical" and (move.get("gesture") or name == "guard"):  # a machine goes from stop to stop
        whole = math.floor(t * 5)
        t = min((whole + ease(min(1, (t * 5 - whole) / .45))) / 5, move["seconds"] if not move.get("loop") else math.inf)
    t = t % move["seconds"] if move.get("loop") else min(max(t, 0), move["seconds"])
    now = _read(name, t, move)
    if not own or "contact" in move or move.get("face"):
        return now
    much = math.sin(math.pi * t / move["seconds"]) if move.get("gesture") else .5 if name == "guard" else 0
    if move.get("gesture") and own["big"] != 1:
        now = {k: tuple(r + (x - r) * own["big"] for x, r in zip(v, REST[k])) if isinstance(v, tuple) else REST[k] + (v - REST[k]) * own["big"] for k, v in now.items()}
    return coloured(now, own, much)


def coloured(now, own, much):
    for name, value in own.get("add", {}).items():
        now[name] += value * much
    return now


def _read(name, t, move, manner=None):
    return read(_track(name, manner), REST, t, move)


def read(track, rest, t, move):
    """The pose at second t. In a blow or a fall some parts of the body are early and some are late."""
    seconds, column, out = move.get("seconds", math.inf), 0, {}
    # Early and late parts meet again at both ends, so moves still join.
    room = min(1.0, t / .08, (seconds - t) / .08) if "contact" in move or move.get("face") else 0
    free = {"lh", "rh"} - {move.get("limb")}
    for part, usual in rest.items():
        now = t + room * AHEAD.get(part, -.025 if part in free else 0)
        size = len(usual) if isinstance(usual, tuple) else 1
        values = tuple(_between(track, now, column + n) for n in range(size))
        out[part] = values if isinstance(usual, tuple) else values[0]
        column += size
    return out


def freeze(t, stops):
    """Turns film time into body time: at each hit both bodies stand still for a moment."""
    for moment, seconds in stops:
        if t > moment:
            t -= min(seconds, t - moment)
    return t


class Part:
    """Everything one character does in one shot."""

    def __init__(self, base, leg, length, moves=None, manner=None):
        """moves: whatever knows how this kind of body moves: something with `sample` and `speed`. People, if nothing is given."""
        self.base, self.leg, self.length, self.acts, self.start_fwd = base, leg, length, [], 0.0
        self.sample = lambda name, t: (moves.sample if moves else sample)(name, t, manner)
        self.speed = lambda name: (moves.speed if moves else speed)(name, leg, manner)

    def add(self, name, start, **more):
        self.acts.append({"move": name, "start": start, "lunge": 0.0, "rise": 0.0, "back": 0.0, **more})
        self.acts.sort(key=lambda act: act["start"])

    def settle(self):
        """Whoever walks in arrives at their place, so they have to start further back."""
        self.start_fwd = -sum(self._walked(n, self.length) for n in range(len(self.acts)))

    def _until(self, n):
        return self.acts[n + 1]["start"] if n + 1 < len(self.acts) else self.length

    def _walked(self, n, t):
        act = self.acts[n]
        return self.speed(act["move"]) * max(0, min(t, self._until(n)) - act["start"]) if "gait" in MOVES[act["move"]] else 0.0

    def at(self, t, count=None):
        """The pose at body time t. `fwd` is the distance from the character's place."""
        n = next((i for i in reversed(range(len(self.acts) if count is None else count)) if self.acts[i]["start"] <= t), None)
        if n is None:
            return {**self.sample(self.base, t), "fwd": self.start_fwd}
        act = self.acts[n]
        move, local = MOVES[act["move"]], t - act["start"]
        now = self.sample(act["move"], local)
        now["fwd"] += now["step"] * act["lunge"] + self._walked(n, t)
        if act["back"]:  # out from under a large body, once the blow has landed
            now["fwd"] -= act["back"] * ease((local - move["contact"] - .12) / .45)
        now["up"] += now["aim"] * act["rise"]
        before = self.at(act["start"], n)
        origin = before["fwd"] if n or self.start_fwd else 0.0
        if act["start"] > 0 and local < .12:
            now = {**mix({**before, "fwd": 0.0, "turn": now["turn"]}, now, ease(local / .12))}
        end = move["seconds"]
        if local > end and not move.get("loop") and not move.get("stay") and "gait" not in move:
            rest = {**self.sample(self.base, t), "fwd": now["fwd"], "side": now["side"], "turn": now["turn"]}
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
