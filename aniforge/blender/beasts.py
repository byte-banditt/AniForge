"""How everything moves that is no person: on four legs, on two with wings, on none. Plain Python, no Blender in here.

The names and the timing of the moves are the same as for people, so a dragon can fight a person and the sound still fits.
Feet: (outwards, forwards, up) from where that foot rests, in leg lengths. lh and rh are the front feet, lf and rf the back feet.
"""

import math
from functools import lru_cache

import moves
from moves import ease, line_up, read

REST = {
    "turn": 0, "pitch": 0, "fwd": 0, "up": 0, "side": 0, "hips": (0, 0, 0), "hip_yaw": 0, "hip_roll": 0,
    "lean": 0,   # the whole trunk about the hips: below 0 the front goes up
    "arch": 0,   # above 0 the back is round
    "twist": 0, "bend": 0,  # chest against hips: rolled, and curved to the left
    "crane": 0,  # lifts the neck
    "nod": 0, "look": 0, "tilt": 0,
    "lh": (0, 0, 0), "rh": (0, 0, 0), "lf": (0, 0, 0), "rf": (0, 0, 0), "lt": 0, "rt": 0, "ly": 0, "ry": 0, "lk": (0, 1, 0), "rk": (0, 1, 0),
    "curl": 1,   # 1: a lifted front foot hangs, 0: it reaches out
    "jaw": 0, "ears": 0, "tail": 0, "wag": 0, "spread": .08, "flap": 0, "wave": 0,
    "step": 0, "aim": 0,
}


def pose(base=REST, **changes):
    return {**base, **changes}


def _attack(name, limb, target, start, *keys):
    old = moves.MOVES[name]
    contact = old["contact"]
    path = [(0, start)] + [(t, {**one, "step": done, "aim": max(0.0, 1 - abs(t - contact) * 6)}) for t, one, done in keys]
    return {**{k: v for k, v in old.items() if k != "keys"}, "limb": limb, "target": target, "keys": path}


def _like(name, *keys):
    return {**{k: v for k, v in moves.MOVES[name].items() if k not in ("keys", "gait")}, "keys": list(keys)}


def _walkers():
    low = pose(hips=(0, -.03, -.15), lean=3, arch=8, crane=-16, nod=7, lh=(.05, .12, 0), rh=(.05, -.14, 0), lf=(.06, -.08, 0), rf=(.06, .12, 0), ears=-.7, tail=10, jaw=.22, spread=.25)
    sit = pose(hips=(0, -.10, -.50), lean=-34, arch=16, lf=(.10, .20, 0), rf=(.10, .20, 0), lh=(0, -.10, 0), rh=(0, -.10, 0), crane=6, tail=-6, ears=.6)
    down = pose(hips=(.05, 0, -.66), hip_roll=10, lean=5, crane=-34, nod=14, tilt=24, lh=(.34, .42, 0), rh=(.20, .50, 0), lf=(.36, -.30, 0), rf=(.30, .30, 0), ears=-1, tail=-20, jaw=.3, spread=.4)
    rear = pose(low, hips=(0, .02, -.14), lean=-46, arch=6, crane=-20, nod=2, lh=(.10, .30, 1.10), rh=(.14, .18, 1.25), lf=(.10, .16, 0), rf=(.10, .22, 0), jaw=.7, tail=20, spread=.8)
    shot = pose(low, hips=(0, .34, -.10), lean=-7, arch=-14, crane=2, nod=2, jaw=.45, lh=(.05, .46, .12), rh=(.05, .34, .20), lf=(.05, -.34, 0), rf=(.05, -.42, 0), lt=46, rt=50, tail=26, ears=-1, spread=.5)
    leap = pose(low, up=.42, hips=(0, .10, -.02), lean=-20, arch=-16, crane=-2, lh=(.04, .74, .62), rh=(.04, .80, .74), lf=(.05, -.70, .16), rf=(.05, -.78, .10), lt=60, rt=60, curl=.1, jaw=.8, tail=30, ears=-1, spread=1, flap=30)
    roar = pose(hips=(0, -.03, -.05), lean=-9, crane=16, nod=-20, jaw=1, lh=(.09, .14, 0), rh=(.09, .02, 0), lf=(.08, -.10, 0), rf=(.08, -.06, 0), ears=-1, tail=34, spread=1, flap=18)
    hurt = pose(low, hips=(.05, -.12, -.20), bend=16, twist=8, look=34, tilt=22, nod=-14, crane=2, ears=-1, jaw=.6, tail=-14, lh=(.10, -.10, 0), rh=(.14, -.24, .06))
    return {
        "idle": {"seconds": 5.0, "loop": True, "keys": [(0, REST), (1.1, pose(look=-24, crane=5, ears=.8, wag=10, hips=(.02, 0, -.006))), (2.0, pose(look=-22, crane=4, ears=-.2, wag=-8, hips=(.02, 0, -.010))),
                                                        (3.0, pose(look=14, crane=-5, nod=6, ears=.5, wag=12, hips=(-.02, 0, -.006), tilt=5)), (4.0, pose(look=8, crane=-3, nod=3, wag=-10, ears=0)), (5.0, REST)]},
        "guard": _like("guard", (0, low), (.4, pose(low, hips=(.02, .02, -.18), wag=16, jaw=.30)), (.8, pose(low, hips=(-.02, -.04, -.14), wag=-16, jaw=.16)), (1.2, low)),
        "jump": _like("jump", (0, REST), (.22, pose(hips=(0, -.12, -.30), arch=16, crane=-8, tail=-6, ears=.5, lh=(0, .04, 0), rh=(0, -.04, 0))), (.38, pose(leap, up=.40, lean=-24, jaw=0, spread=.8)), (.58, pose(leap, up=.62, lean=2, jaw=0, lh=(.02, .50, .50), rh=(.02, .56, .52), lf=(.04, -.40, .42), rf=(.04, -.46, .44), spread=1, flap=-10)),
                      (.80, pose(lean=16, up=.12, arch=6, lh=(0, .22, 0), rh=(0, .16, 0), lf=(0, .10, .30), rf=(0, .04, .34), crane=8, spread=.7)), (.92, pose(hips=(0, .04, -.24), arch=14, crane=6, nod=4)), (1.1, REST)),
        "dodge": _like("dodge", (0, low), (.10, pose(low, hips=(0, -.06, -.26), bend=-10)), (.26, pose(low, side=.42, fwd=-.24, up=.10, hips=(.04, -.04, -.12), bend=18, hip_roll=-9, lh=(.22, .10, .22), rh=(-.04, .0, .10), lf=(.20, .06, .16), rf=(-.02, .06, .08), ears=-1)),
                       (.46, pose(low, side=.44, fwd=-.26, hips=(0, -.04, -.26), bend=10)), (.8, pose(low, fwd=-.10))),
        "block": _like("block", (0, low), (.13, pose(low, hips=(0, -.12, -.30), arch=18, crane=-30, nod=36, ears=-1, lh=(.02, .22, 0), rh=(.02, .18, 0), spread=.9, flap=-24, jaw=0)), (.72, pose(low, hips=(0, -.15, -.32), arch=20, crane=-32, nod=38, ears=-1, lh=(.02, .22, 0), rh=(.02, .18, 0), spread=.9, flap=-28, jaw=0)), (1.0, low)),
        "punch_jab": _attack("punch_jab", "lh", "head", low, (.11, pose(low, hips=(0, -.06, -.16), lean=-9, twist=8, lh=(.22, .02, .52), jaw=.4), .1), (.24, pose(low, hips=(0, .12, -.12), lean=-20, twist=-14, bend=-8, lh=(-.10, .86, 1.0), curl=0, jaw=.7, crane=-6), 1),
                             (.31, pose(low, hips=(0, .12, -.12), lean=-19, twist=-18, bend=-10, lh=(-.24, .80, .90), curl=0, jaw=.6, crane=-6), 1), (.48, pose(low, hips=(0, .06, -.12), lean=-4, lh=(.0, .30, .16)), .9), (.75, low, .5)),
        "punch_cross": _attack("punch_cross", "rh", "head", low, (.14, pose(low, hips=(0, -.08, -.18), lean=-12, twist=-12, bend=8, rh=(.30, -.10, .60), jaw=.4), .1), (.30, pose(low, hips=(0, .16, -.12), lean=-24, twist=20, bend=12, rh=(-.12, .92, 1.05), curl=0, jaw=.8, crane=-8, lh=(.04, .24, 0)), 1),
                               (.38, pose(low, hips=(0, .16, -.12), lean=-22, twist=24, bend=14, rh=(-.28, .84, .92), curl=0, jaw=.7, crane=-8, lh=(.04, .24, 0)), 1), (.56, pose(low, hips=(0, .08, -.13), lean=-4, rh=(.0, .26, .14)), .9), (.85, low, .5)),
        "punch_heavy": _attack("punch_heavy", "jaw", "chest", low, (.15, pose(low, hips=(0, -.16, -.26), arch=20, crane=-14, jaw=.3, ears=-1, wag=10), 0), (.32, pose(low, hips=(0, -.26, -.32), arch=26, lean=6, crane=-4, nod=0, jaw=.9, ears=-1, tail=-8, wag=-10), 0),
                               (.46, shot, 1), (.54, pose(shot, tilt=16, look=8, jaw=.2), 1), (.64, pose(shot, tilt=-16, look=-8, jaw=.2, hips=(0, .28, -.12)), 1), (.90, pose(low, hips=(0, .10, -.16), jaw=.5), .9), (1.2, low, .8)),
        "kick_low": _attack("kick_low", "rh", "knee", low, (.14, pose(low, hips=(0, -.05, -.24), lean=2, twist=-10, rh=(.36, -.06, .26), crane=-20), .1), (.32, pose(low, hips=(0, .12, -.22), lean=2, twist=14, bend=10, rh=(-.16, .80, .22), curl=0, crane=-20, jaw=.5, lh=(.06, .22, 0)), 1),
                            (.42, pose(low, hips=(0, .12, -.22), lean=2, twist=18, bend=14, rh=(-.34, .70, .16), curl=0, crane=-20, jaw=.4, lh=(.06, .22, 0)), 1), (.62, pose(low, hips=(0, .05, -.17), rh=(.0, .16, .08)), .9), (.9, low, .7)),
        "kick_high": _attack("kick_high", "rh", "head", low, (.12, pose(low, hips=(0, -.12, -.30), arch=18, lean=6), 0), (.27, rear, .4), (.42, pose(rear, hips=(0, .12, -.12), lean=-42, twist=18, rh=(-.06, .96, 1.22), lh=(.12, .40, 1.05), curl=0, jaw=1, spread=1, flap=-20), 1),
                             (.54, pose(rear, hips=(0, .14, -.12), lean=-36, twist=22, rh=(-.18, .92, 1.0), lh=(.12, .44, .90), curl=0, jaw=.8, spread=.9, flap=-34), 1), (.80, pose(low, lean=6, hips=(0, .08, -.24), arch=12, lh=(.04, .24, 0), rh=(.04, .16, 0)), .9), (1.1, low, .8)),
        "kick_spin": _attack("kick_spin", "rf", "chest", low, (.14, pose(low, hips=(0, 0, -.26), bend=20, look=20), 0), (.32, pose(low, turn=-110, hips=(0, 0, -.18), bend=-26, look=-40, lh=(.10, .10, .14), rh=(.10, .05, .10), lf=(.05, .05, .12), rf=(.05, .02, .16)), .2),
                             (.45, pose(low, turn=-172, hips=(0, .02, -.10), lean=12, arch=20, look=-60, lf=(.0, .22, .55), rf=(.0, .26, .62), lt=30, rt=30, lh=(.06, .10, 0), rh=(.06, .06, 0), tail=30), .6),
                             (.56, pose(low, turn=-180, hips=(0, -.10, .06), lean=24, arch=-8, look=-54, crane=12, lf=(-.02, -.95, .90), rf=(-.02, -1.05, 1.0), lt=10, rt=10, lh=(.06, .14, 0), rh=(.06, .10, 0), tail=46, ears=-1, jaw=.6), 1),
                             (.68, pose(low, turn=-184, hips=(0, -.10, .05), lean=22, arch=-6, look=-50, crane=12, lf=(-.02, -.90, .84), rf=(-.02, -1.0, .92), lt=20, rt=20, lh=(.06, .14, 0), rh=(.06, .10, 0), tail=44, ears=-1, jaw=.5), 1),
                             (.92, pose(low, turn=-280, hips=(0, 0, -.16), bend=-20, look=-20, lh=(.08, .06, .10), rh=(.08, .10, .06)), 1), (1.3, pose(low, turn=-360), 1)),
        "final_blow": _attack("final_blow", "rh", "chest", low, (.18, pose(low, hips=(.03, -.20, -.38), arch=22, crane=-20, wag=22, tail=4), 0), (.30, pose(low, hips=(-.03, -.22, -.39), arch=23, crane=-20, wag=-22, tail=4), 0), (.43, pose(low, hips=(0, -.26, -.42), arch=26, crane=-16, wag=0, jaw=.5, ears=-1), 0),
                              (.54, pose(leap, up=.40), .7), (.62, pose(leap, up=.34, lean=-26, rh=(-.04, .98, .92), lh=(-.02, .90, .86), flap=-24), 1), (.80, pose(leap, up=.16, lean=-22, rh=(-.02, .94, .74), lh=(-.02, .88, .66), lf=(.06, -.10, .10), rf=(.06, -.20, .06), lt=30, rt=30, flap=-36), 1),
                              (1.08, pose(low, hips=(0, .10, -.30), arch=16, lean=6, jaw=.7, lh=(.08, .30, 0), rh=(.08, .24, 0)), 1), (1.34, pose(roar, crane=8, nod=-10), 1), (1.7, low, 1)),
        "hit_light": _like("hit_light", (0, low), (.07, pose(hurt, hips=(.02, -.06, -.15), bend=8)), (.18, hurt), (.40, pose(low, hips=(0, -.08, -.20), ears=-1, tilt=-6)), (.7, low)),
        "hit_heavy": _like("hit_heavy", (0, low), (.08, pose(hurt, look=44, tilt=30)), (.24, pose(hurt, fwd=-.24, side=.10, hips=(.08, -.10, -.26), hip_roll=-14, look=40, tilt=34, lh=(.24, -.10, 0), rh=(.05, -.10, .24), lf=(.22, -.05, 0))), (.48, pose(hurt, fwd=-.44, side=.12, hips=(0, -.06, -.40), look=6, tilt=8, nod=20, crane=-26, lh=(.20, .16, 0), rh=(.20, .10, 0), jaw=.4)),
                           (.80, pose(low, fwd=-.48, hips=(0, -.04, -.26), crane=-24, tilt=-12)), (1.1, pose(low, fwd=-.5))),
        "thrown_back": _like("thrown_back", (0, low), (.08, pose(hurt, arch=28, crane=-20, nod=30)), (.26, pose(down, up=.46, fwd=-.70, hips=(0, 0, -.10), lean=-24, hip_roll=30, crane=-10, lh=(.10, .40, .70), rh=(.10, .30, .80), lf=(.10, .20, .50), rf=(.10, .10, .60), curl=.3, spread=.8, flap=30)),
                             (.52, pose(down, up=.40, fwd=-1.35, hips=(0, 0, -.20), lean=-10, hip_roll=54, lh=(.10, .30, .80), rh=(.10, .20, .90), lf=(.10, .10, .70), rf=(.10, .0, .80), curl=.3, spread=1, flap=10)), (.82, pose(down, fwd=-1.85)), (.90, pose(down, fwd=-1.92, hips=(.05, 0, -.60))), (1.0, pose(down, fwd=-1.95))),
        "knockdown": _like("knockdown", (0, low), (.10, pose(hurt, look=46, tilt=34)), (.40, pose(hurt, fwd=-.50, hips=(.10, -.10, -.32), hip_roll=-18, lh=(.30, .0, 0), rh=(.0, -.10, .20))), (.72, pose(down, fwd=-.95, hips=(.06, 0, -.46), crane=-10)), (1.05, pose(down, fwd=-1.35)), (1.14, pose(down, fwd=-1.38, hips=(.05, 0, -.62), crane=-26)), (1.3, pose(down, fwd=-1.4))),
        "get_up": _like("get_up", (0, down), (.9, pose(down, crane=-8, tilt=4, nod=8, ears=0)), (1.6, pose(sit, hips=(0, -.06, -.52), crane=-10, nod=10, ears=0)), (2.3, pose(low, hips=(0, -.02, -.24), tilt=18)), (2.6, pose(low, hips=(0, -.02, -.20), tilt=-18)), (3.2, low)),
        "power_up": _like("power_up", (0, low), (.34, pose(low, hips=(0, -.08, -.34), arch=24, crane=-28, nod=34, ears=-1, spread=.1, jaw=0)), (.60, roar), (1.1, pose(roar, crane=18, nod=-22, flap=24))),
        "wave": _like("wave", (0, REST), (.42, pose(sit, rh=(.12, .34, 1.05), tilt=8)), (.70, pose(sit, rh=(.02, .42, 1.20), tilt=6)), (.96, pose(sit, rh=(.16, .36, 1.02), tilt=10)), (1.22, pose(sit, rh=(.02, .42, 1.18), tilt=6)), (1.5, pose(sit, rh=(.12, .30, .70))), (1.95, REST)),
        "bow": _like("bow", (0, REST), (.70, pose(lean=25, hips=(0, -.10, -.02), arch=-14, lh=(.03, .42, 0), rh=(.03, .36, 0), crane=22, nod=-2, ears=.4, tail=36, wag=18)), (1.35, pose(lean=27, hips=(0, -.12, -.03), arch=-15, lh=(.03, .42, 0), rh=(.03, .36, 0), crane=-6, nod=26, tail=38, wag=-18)), (2.1, REST)),
        "wonder": _like("wonder", (0, REST), (.7, pose(crane=20, nod=-26, look=18, ears=1, tail=12, lh=(0, .04, 0), rh=(.0, .10, .20))), (1.9, pose(crane=18, nod=-22, look=-20, ears=1, tilt=8, tail=12)), (2.4, REST)),
        "offer": _like("offer", (0, REST), (.5, sit), (.95, pose(sit, rh=(.0, .52, .74), curl=.35, tilt=6)), (1.6, pose(sit, rh=(.0, .52, .72), curl=.35, tilt=10)), (2.05, REST)),
        "celebrate": _like("celebrate", (0, REST), (.22, pose(hips=(0, -.02, -.22), arch=12, ears=1, tail=20)), (.46, pose(up=.22, lean=-22, arch=-8, lh=(.05, .22, .50), rh=(.05, .16, .60), jaw=.5, ears=1, tail=44, wag=22, spread=1, flap=30, crane=10)), (.70, pose(hips=(0, .02, -.18), lean=6, tail=40, wag=-22, ears=1, jaw=.4, spread=.8, flap=-20)),
                            (.96, pose(up=.20, lean=16, arch=6, lf=(.04, -.20, .44), rf=(.04, -.26, .50), jaw=.5, ears=1, tail=44, wag=22, spread=1, flap=30, crane=12)), (1.30, pose(hips=(0, 0, -.14), tail=36, wag=-18, ears=1, jaw=.3, spread=.5)), (1.95, REST)),
        "think": _like("think", (0, REST), (.6, pose(sit, tilt=20, look=8, nod=4, ears=1)), (1.3, pose(sit, tilt=22, look=10, nod=2, ears=1)), (1.7, pose(sit, tilt=-16, look=-10, nod=4, ears=.6)), (2.0, pose(sit, tilt=-16, look=-10, nod=4, ears=1)), (2.4, REST)),
        "sway": _like("sway", (0, REST), (.6, pose(hips=(.10, 0, -.05), bend=14, tilt=12, wag=26, tail=30, rh=(0, .06, .22), ears=.6)), (1.2, pose(hips=(0, 0, -.10), tail=30)), (1.8, pose(hips=(-.10, 0, -.05), bend=-14, tilt=-12, wag=-26, tail=30, lh=(0, .06, .22), ears=.6)), (2.4, REST)),
        "recoil": _like("recoil", (0, REST), (.26, pose(hips=(0, -.20, -.18), lean=-9, arch=24, crane=14, nod=8, ears=-1, tail=-16, jaw=.3, lh=(.04, .10, .10), rh=(.06, -.10, 0), lf=(.06, -.10, 0), rf=(.06, -.16, 0))), (.9, pose(hips=(0, -.18, -.16), lean=-6, arch=20, crane=6, nod=10, look=14, ears=-1, tail=-14)), (1.85, REST)),
        "walk": {**moves.MOVES["walk"], "stride": .30, "duty": .62, "phases": (.25, .75, 0, .5), "lift": .15},  # left front, right front, left back, right back
        "run": {**moves.MOVES["run"], "stride": .62, "duty": .34, "phases": (.50, .62, .0, .12), "lift": .34},
    }


def _birds():
    low = pose(hips=(0, 0, -.16), lean=10, crane=-10, nod=-4, spread=.45, flap=10, jaw=.3, lf=(.05, .10, 0), rf=(.05, -.14, 0), tail=10)
    up = pose(up=.85, lean=-28, crane=4, nod=14, spread=1, flap=34, lf=(.04, .50, .62), rf=(.04, .60, .66), lt=-10, rt=-10, jaw=.7, tail=-24)
    down = pose(hips=(.05, 0, -.62), hip_roll=16, lean=20, crane=-40, nod=20, tilt=30, spread=.8, flap=-26, lf=(.2, .3, 0), rf=(.2, -.3, 0), jaw=.4)
    hurt = pose(low, hips=(0, -.14, -.12), lean=-14, look=36, tilt=26, nod=-10, spread=.7, flap=26, jaw=.7)
    return {
        "idle": {"seconds": 4.6, "loop": True, "keys": [(0, REST), (.7, REST), (.82, pose(look=-34, tilt=10)), (1.6, pose(look=-34, tilt=10, nod=4)), (1.72, pose(look=22, tilt=-14)), (2.5, pose(look=22, tilt=-14)), (2.62, pose(look=6, nod=16, crane=-10)),
                                                        (3.1, pose(spread=.30, flap=12, hips=(0, 0, -.05))), (3.35, pose(spread=.05, flap=0)), (3.8, pose(tilt=12)), (4.6, REST)]},
        "guard": _like("guard", (0, low), (.4, pose(low, hips=(.03, .03, -.20), flap=18, look=6)), (.8, pose(low, hips=(-.03, -.03, -.14), flap=4, look=-6)), (1.2, low)),
        "jump": _like("jump", (0, REST), (.20, pose(hips=(0, 0, -.30), lean=14, spread=.6, flap=40)), (.34, pose(up=.60, spread=1, flap=-34, lean=-10)), (.50, pose(up=.95, spread=1, flap=36, lf=(0, -.1, .30), rf=(0, -.1, .30))), (.66, pose(up=.90, spread=1, flap=-30, lf=(0, 0, .30), rf=(0, 0, .30))), (.86, pose(up=.10, spread=.9, flap=30, lean=-14, lf=(0, .1, 0), rf=(0, .1, 0))), (1.1, REST)),
        "dodge": _like("dodge", (0, low), (.12, pose(low, hips=(0, 0, -.30), flap=40, spread=.8)), (.30, pose(low, side=.46, fwd=-.30, up=.55, spread=1, flap=-24, bend=16, hip_roll=-14)), (.5, pose(low, side=.46, fwd=-.32, up=.30, spread=1, flap=24)), (.8, pose(low, fwd=-.10))),
        "block": _like("block", (0, low), (.13, pose(low, hips=(0, -.08, -.26), spread=.95, flap=-30, crane=-26, nod=30)), (.72, pose(low, hips=(0, -.10, -.28), spread=.95, flap=-34, crane=-28, nod=32)), (1.0, low)),
        "punch_jab": _attack("punch_jab", "jaw", "head", low, (.12, pose(low, hips=(0, -.14, -.14), lean=-10, crane=22, nod=-14, jaw=.6), .1), (.24, pose(low, hips=(0, .20, -.08), lean=22, crane=-6, nod=4, jaw=.1, spread=.7, flap=30), 1), (.31, pose(low, hips=(0, .20, -.08), lean=22, crane=-6, nod=6, jaw=.1, spread=.7, flap=26), 1), (.75, low, .5)),
        "punch_cross": _attack("punch_cross", "jaw", "head", low, (.15, pose(low, hips=(0, -.18, -.12), lean=-16, crane=28, nod=-18, tilt=14, jaw=.8, flap=34, spread=.8), .1), (.30, pose(low, hips=(0, .24, -.08), lean=26, crane=-8, nod=6, tilt=-6, jaw=.1, spread=.9, flap=-16), 1), (.38, pose(low, hips=(0, .24, -.08), lean=26, crane=-8, nod=8, jaw=.1, spread=.9, flap=-20), 1), (.85, low, .55)),
        "punch_heavy": _attack("punch_heavy", "rf", "chest", low, (.16, pose(low, hips=(0, -.06, -.34), lean=16, spread=.7, flap=44), 0), (.32, pose(up, up=.60, flap=-30, lf=(.04, .10, .50), rf=(.04, .16, .56)), .4), (.46, pose(up, up=.62, lf=(.0, .72, .60), rf=(.0, .86, .66)), 1), (.62, pose(up, up=.60, flap=-20, lf=(.0, .70, .58), rf=(.0, .84, .62)), 1), (.88, pose(low, up=.24, spread=1, flap=30), .8), (1.2, low, .7)),
        "kick_low": _attack("kick_low", "rf", "knee", low, (.14, pose(low, hips=(0, -.06, -.12), rf=(.10, -.10, .40), spread=.7, flap=20), .2), (.32, pose(low, hips=(0, .06, -.06), lean=-14, rf=(.0, .90, .36), spread=.9, flap=30, jaw=.7), 1), (.42, pose(low, hips=(0, .06, -.06), lean=-14, rf=(.0, .86, .30), spread=.9, flap=20), 1), (.9, low, .8)),
        "kick_high": _attack("kick_high", "rf", "head", low, (.14, pose(low, hips=(0, -.04, -.34), lean=18, spread=.8, flap=46), 0), (.28, pose(up, up=.95, flap=-34, lf=(.04, .10, .50), rf=(.04, .16, .56)), .4), (.42, pose(up, up=1.30, lf=(.0, .74, .66), rf=(.0, .90, .74)), 1), (.54, pose(up, up=1.30, flap=-24, lf=(.0, .72, .60), rf=(.0, .86, .66)), 1), (.80, pose(up, up=.70, flap=30, lf=(.0, .10, .20), rf=(.0, .10, .20), lean=-10), .8), (1.1, low, .7)),
        "kick_spin": _attack("kick_spin", "wing", "chest", low, (.16, pose(low, hips=(0, 0, -.26), hip_yaw=36, spread=.5), 0), (.34, pose(low, turn=-150, up=.20, spread=1, flap=10), .3), (.56, pose(low, turn=-360, up=.30, hip_yaw=70, spread=1.05, flap=4, jaw=.8), 1), (.68, pose(low, turn=-360, up=.28, hip_yaw=84, spread=1.05, flap=-4, jaw=.6), 1), (.95, pose(low, turn=-360, up=.10, spread=.9, flap=26), 1), (1.3, pose(low, turn=-360), 1)),
        "final_blow": _attack("final_blow", "rf", "chest", low, (.18, pose(low, hips=(0, 0, -.36), lean=20, spread=.7, flap=48), 0), (.32, pose(up, up=1.30, flap=-34, lean=-6, lf=(0, -.1, .30), rf=(0, -.1, .30)), 0), (.46, pose(up, up=1.70, flap=40, lean=14, lf=(0, -.1, .30), rf=(0, -.1, .34)), .1), (.62, pose(up, up=.70, lean=-30, flap=44, lf=(.0, .80, .60), rf=(.0, .92, .66)), 1), (.84, pose(up, up=.60, flap=-26, lf=(.0, .76, .58), rf=(.0, .88, .62)), 1), (1.10, pose(up, up=.62, flap=34, lf=(.0, .3, .4), rf=(.0, .3, .4)), .9), (1.38, pose(low, up=.10, spread=1, flap=24), .8), (1.7, low, .8)),
        "hit_light": _like("hit_light", (0, low), (.08, hurt), (.22, pose(hurt, hips=(0, -.18, -.18), flap=-10)), (.7, low)),
        "hit_heavy": _like("hit_heavy", (0, low), (.08, hurt), (.26, pose(hurt, fwd=-.26, up=.20, flap=-26, spread=1, bend=20)), (.48, pose(hurt, fwd=-.44, hips=(0, -.1, -.36), flap=24, spread=.9, look=0)), (1.1, pose(low, fwd=-.5))),
        "thrown_back": _like("thrown_back", (0, low), (.08, hurt), (.30, pose(down, up=.80, fwd=-.8, hip_roll=40, spread=1, flap=36, lf=(.1, .3, .5), rf=(.1, .2, .5))), (.56, pose(down, up=.60, fwd=-1.45, hip_roll=60, spread=1, flap=-20, lf=(.1, .3, .5), rf=(.1, .2, .5))), (.82, pose(down, fwd=-1.85)), (1.0, pose(down, fwd=-1.95))),
        "knockdown": _like("knockdown", (0, low), (.10, hurt), (.5, pose(hurt, fwd=-.6, up=.25, spread=1, flap=-26, hip_roll=20)), (1.05, pose(down, fwd=-1.35)), (1.3, pose(down, fwd=-1.4))),
        "get_up": _like("get_up", (0, down), (1.0, pose(down, crane=-10, tilt=0, nod=0)), (1.8, pose(low, hips=(0, 0, -.40), spread=.9, flap=20)), (2.3, pose(low, spread=.8, flap=-20)), (3.2, low)),
        "power_up": _like("power_up", (0, low), (.34, pose(low, hips=(0, 0, -.34), lean=20, crane=-20, nod=20, spread=.1)), (.62, pose(lean=-22, crane=12, nod=-22, jaw=1, spread=1, flap=34, tail=-20, lf=(.06, .10, 0), rf=(.06, -.06, 0))), (1.1, pose(lean=-22, crane=14, nod=-24, jaw=1, spread=1, flap=38, tail=-20, lf=(.06, .10, 0), rf=(.06, -.06, 0)))),
        "wave": _like("wave", (0, REST), (.4, pose(spread=.85, flap=40, tilt=10)), (.7, pose(spread=.95, flap=16, tilt=10)), (1.0, pose(spread=.85, flap=42, tilt=10)), (1.3, pose(spread=.95, flap=16, tilt=10)), (1.95, REST)),
        "bow": _like("bow", (0, REST), (.8, pose(lean=36, crane=-20, nod=40, spread=.55, flap=20, hips=(0, -.06, -.10))), (1.4, pose(lean=38, crane=-24, nod=46, spread=.6, flap=24, hips=(0, -.06, -.12))), (2.1, REST)),
        "wonder": _like("wonder", (0, REST), (.7, pose(crane=16, nod=-28, look=24, tilt=16)), (1.9, pose(crane=16, nod=-24, look=-26, tilt=-14)), (2.4, REST)),
        "offer": _like("offer", (0, REST), (.7, pose(rf=(.0, .45, .40), lean=-12, tilt=10, spread=.3, flap=20)), (1.5, pose(rf=(.0, .48, .42), lean=-12, tilt=14, spread=.3, flap=20)), (2.05, REST)),
        "celebrate": _like("celebrate", (0, REST), (.25, pose(hips=(0, 0, -.25), spread=.6, flap=40)), (.45, pose(up=.45, spread=1, flap=-30, jaw=.7)), (.65, pose(up=.55, spread=1, flap=40, jaw=.7)), (.85, pose(up=.45, spread=1, flap=-30, jaw=.5)), (1.05, pose(up=.40, spread=1, flap=40, jaw=.7)), (1.35, pose(spread=.7, flap=20)), (1.95, REST)),
        "think": _like("think", (0, REST), (.4, pose(tilt=30, look=10)), (1.2, pose(tilt=32, look=12)), (1.32, pose(tilt=-28, look=-14)), (2.0, pose(tilt=-28, look=-14)), (2.4, REST)),
        "sway": _like("sway", (0, REST), (.6, pose(hips=(.10, 0, -.10), hip_roll=10, tilt=16, spread=.6, flap=26, nod=14)), (1.2, pose(hips=(0, 0, -.18), spread=.4)), (1.8, pose(hips=(-.10, 0, -.10), hip_roll=-10, tilt=-16, spread=.6, flap=26, nod=14)), (2.4, REST)),
        "recoil": _like("recoil", (0, REST), (.24, pose(hips=(0, -.20, -.12), lean=-22, crane=16, spread=.75, flap=36, jaw=.6)), (.9, pose(hips=(0, -.16, -.12), lean=-14, crane=8, spread=.5, flap=20, look=16)), (1.85, REST)),
        "walk": {**moves.MOVES["walk"], "stride": .34, "duty": .55, "phases": (0, 0, 0, .5), "lift": .26},
        "run": {**moves.MOVES["run"], "stride": .50, "duty": .34, "phases": (0, 0, 0, .5), "lift": .30, "fly": 1.05},
    }


def _legless():
    """Snakes strike with the head and wind their body. Swimmers and spirits do the same in the air."""
    low = pose(hips=(0, -.04, -.04), crane=10, nod=2, jaw=.3, wave=.8, spread=.6, ears=-.5)
    wind = pose(low, hips=(0, -.30, .02), lean=-10, crane=26, nod=-8, jaw=.9, wave=1.6)
    hit = pose(low, hips=(0, .42, -.04), lean=8, crane=-18, nod=2, jaw=.35, wave=.3)
    down = pose(hips=(0, 0, -.75), crane=-50, nod=16, tilt=30, jaw=.4, wave=.5, up=-.10)
    hurt = pose(low, hips=(0, -.22, -.06), lean=-10, look=40, tilt=26, nod=-16, jaw=.8, wave=1.3)
    whip = pose(low, turn=-360, hip_yaw=60, lean=-6, crane=10, wag=60, jaw=.6, wave=1.8)
    sharp = lambda name, target, ready, *more: _attack(name, "jaw", target, low, (moves.MOVES[name]["contact"] * .55, wind, ready), (moves.MOVES[name]["contact"], pose(hit, **dict(more)), 1), (moves.MOVES[name]["contact"] + .10, pose(hit, jaw=.1, **dict(more)), 1), (moves.MOVES[name]["seconds"], low, .6))
    return {
        "idle": {"seconds": 5.0, "loop": True, "keys": [(0, REST), (1.2, pose(look=-22, crane=6, tilt=6, jaw=.10, hips=(.03, 0, .02))), (1.35, pose(look=-22, crane=6, tilt=6, jaw=0, hips=(.03, 0, .02))), (2.8, pose(look=20, crane=-4, tilt=-6, hips=(-.03, 0, -.02))), (4.0, pose(look=6, nod=8, hips=(0, 0, .02))), (5.0, REST)]},
        "guard": _like("guard", (0, low), (.4, pose(low, hips=(.06, 0, 0), tilt=6)), (.8, pose(low, hips=(-.06, 0, -.06), tilt=-6)), (1.2, low)),
        "jump": _like("jump", (0, REST), (.24, pose(hips=(0, -.1, -.20), crane=-10, wave=1.4)), (.56, pose(up=.70, lean=-24, crane=10, wave=.6, spread=1, flap=20)), (.86, pose(up=.10, lean=16)), (1.1, REST)),
        "dodge": _like("dodge", (0, low), (.20, pose(low, side=.46, fwd=-.20, bend=30, hip_roll=-14, wave=1.6)), (.48, pose(low, side=.42, fwd=-.22, bend=14)), (.8, pose(low, fwd=-.10))),
        "block": _like("block", (0, low), (.13, pose(low, hips=(0, -.24, -.22), crane=-20, nod=30, wave=1.8, spread=1, flap=-30)), (.72, pose(low, hips=(0, -.26, -.24), crane=-20, nod=32, wave=1.8, spread=1, flap=-30)), (1.0, low)),
        "punch_jab": sharp("punch_jab", "head", .1), "punch_cross": sharp("punch_cross", "head", .1, ("tilt", 16)), "punch_heavy": sharp("punch_heavy", "chest", .1), "kick_low": sharp("kick_low", "knee", .1, ("crane", -34)), "kick_high": sharp("kick_high", "head", .1, ("tilt", -20)),
        "kick_spin": _attack("kick_spin", "tail", "chest", low, (.20, pose(low, hip_yaw=-40, bend=30, wag=-50, wave=1.6), 0), (.40, pose(low, turn=-190, bend=-20, wag=10), .4), (.56, whip, 1), (.68, pose(whip, wag=72), 1), (1.3, pose(low, turn=-360), 1)),
        "final_blow": _attack("final_blow", "jaw", "chest", low, (.24, pose(wind, hips=(0, -.40, -.10), wave=2), 0), (.44, pose(wind, hips=(0, -.46, .04), crane=34, jaw=1, wave=2), 0), (.62, pose(hit, hips=(0, .60, .10), up=.10), 1), (.90, pose(hit, hips=(0, .56, .06), up=.08, jaw=.1, tilt=14), 1), (1.30, pose(hit, hips=(0, .30, 0), jaw=.2, tilt=-10), .9), (1.7, low, .8)),
        "hit_light": _like("hit_light", (0, low), (.08, hurt), (.7, low)),
        "hit_heavy": _like("hit_heavy", (0, low), (.08, hurt), (.30, pose(hurt, fwd=-.30, bend=26, hip_roll=20)), (.56, pose(hurt, fwd=-.46, hips=(0, -.1, -.34), look=0, nod=16, crane=-20)), (1.1, pose(low, fwd=-.5))),
        "thrown_back": _like("thrown_back", (0, low), (.08, hurt), (.40, pose(down, up=.55, fwd=-1.1, hips=(0, 0, 0), hip_roll=80, lean=-20, wave=1.6)), (.82, pose(down, fwd=-1.85)), (1.0, pose(down, fwd=-1.95))),
        "knockdown": _like("knockdown", (0, low), (.10, hurt), (.55, pose(hurt, fwd=-.9, hips=(0, 0, -.20), hip_roll=40)), (1.05, pose(down, fwd=-1.35)), (1.3, pose(down, fwd=-1.4))),
        "get_up": _like("get_up", (0, down), (1.2, pose(down, crane=-20, tilt=0)), (2.2, pose(low, hips=(0, 0, -.24))), (3.2, low)),
        "power_up": _like("power_up", (0, low), (.34, pose(low, hips=(0, -.2, -.30), crane=-24, nod=26, wave=1.8)), (.62, pose(hips=(0, 0, .12), lean=-14, crane=24, nod=-20, jaw=1, wave=1.2, spread=1, flap=30)), (1.1, pose(hips=(0, 0, .14), lean=-14, crane=26, nod=-22, jaw=1, wave=1.3, spread=1, flap=34))),
        "wave": _like("wave", (0, REST), (.45, pose(bend=16, tilt=16, crane=10, spread=.9, flap=30, wag=40, wave=1.2)), (.9, pose(bend=-16, tilt=-16, crane=10, spread=.9, flap=0, wag=-40, wave=1.2)), (1.4, pose(bend=12, tilt=12, crane=8, spread=.9, flap=30, wag=40)), (1.95, REST)),
        "bow": _like("bow", (0, REST), (.8, pose(lean=16, crane=-36, nod=34)), (1.4, pose(lean=18, crane=-40, nod=40)), (2.1, REST)),
        "wonder": _like("wonder", (0, REST), (.7, pose(crane=20, nod=-24, look=20)), (1.9, pose(crane=20, nod=-20, look=-22)), (2.4, REST)),
        "offer": _like("offer", (0, REST), (.8, pose(hips=(0, .12, 0), crane=-14, nod=10, spread=.8, flap=10)), (1.6, pose(hips=(0, .14, 0), crane=-14, nod=14, spread=.8, flap=10)), (2.05, REST)),
        "celebrate": _like("celebrate", (0, REST), (.35, pose(up=.30, hip_roll=16, crane=14, jaw=.6, wave=1.6, spread=1, flap=36, wag=40)), (.75, pose(up=.05, hip_roll=-16, crane=4, jaw=.3, wave=1.6, spread=1, flap=-20, wag=-40)), (1.15, pose(up=.30, hip_roll=16, crane=14, jaw=.6, wave=1.6, spread=1, flap=36, wag=40)), (1.95, REST)),
        "think": _like("think", (0, REST), (.6, pose(tilt=22, look=12, crane=4)), (1.9, pose(tilt=-18, look=-12, crane=4)), (2.4, REST)),
        "sway": _like("sway", (0, REST), (.6, pose(hips=(.14, 0, 0), bend=20, tilt=14, wave=1.5)), (1.2, pose(wave=1.4)), (1.8, pose(hips=(-.14, 0, 0), bend=-20, tilt=-14, wave=1.5)), (2.4, REST)),
        "recoil": _like("recoil", (0, REST), (.24, pose(hips=(0, -.30, 0), crane=24, nod=4, wave=1.8, jaw=.5)), (.9, pose(hips=(0, -.26, 0), crane=16, look=14, wave=1.4)), (1.85, REST)),
        "walk": {**moves.MOVES["walk"], "stride": .30, "duty": .62, "phases": (0, 0, 0, 0), "lift": 0}, "run": {**moves.MOVES["run"], "stride": .50, "duty": .40, "phases": (0, 0, 0, 0), "lift": 0},
    }


# Temperament for creatures: tempo, stride, foot lift, and what stays of the posture.
MANNERS = {
    "steady": (1.0, 1.0, 1.0, {}), "proud": (.86, 1.05, 1.3, dict(crane=13, nod=-4, tail=12)), "fierce": (1.12, 1.05, .8, dict(crane=-12, nod=6, hips=-.06, ears=-.6, jaw=.10)),
    "playful": (1.18, .92, 1.7, dict(crane=6, tail=22, ears=.4, tilt=4)), "shy": (.90, .74, .7, dict(crane=-14, nod=10, hips=-.08, ears=-.7, tail=-16)), "heavy": (.76, .95, .8, dict(crane=-6, hips=-.02)),
    "sly": (.94, 1.0, .7, dict(crane=-10, nod=2, hips=-.05, tail=6, tilt=-4)), "graceful": (.92, 1.05, 1.2, dict(crane=9, tail=10)), "weary": (.78, .72, .5, dict(crane=-22, nod=14, hips=-.04, tail=-18, ears=-.6)),
    "mechanical": (1.0, .95, .9, {}),
}
SHARE = {"idle": 1, "walk": 1, "run": .5, "guard": .3}  # how much of the posture shows. Gestures: half


class Repertoire:
    """Looks like the module `moves` to whoever asks for a pose."""

    def __init__(self, table, body):
        self.MOVES, self.body = table, body

    @lru_cache(maxsize=None)
    def track(self, name):
        return line_up(self.MOVES[name]["keys"], self.MOVES[name].get("contact"))

    def sample(self, name, t, manner=None):
        move = self.MOVES[name]
        tempo, _, _, add = MANNERS[manner or "steady"]
        if "stride" in move:
            now = self.gait(name, t, manner)
        else:
            if name in ("idle", "guard"):
                t *= tempo
            if manner == "mechanical" and (name in ("idle", "guard") or move.get("gesture")):
                whole = math.floor(t * 4)
                t = (whole + ease(min(1, (t * 4 - whole) / .5))) / 4
            t = t % move["seconds"] if move.get("loop") else min(max(t, 0), move["seconds"])
            now = read(self.track(name), REST, t, move)
        if "contact" in move or move.get("face"):
            return now
        much = SHARE.get(name, .5 * math.sin(math.pi * min(1, t / move["seconds"])) if move.get("gesture") else 0)
        for part, value in add.items():
            if part == "hips":
                now[part] = (*now[part][:2], now[part][2] + value * much)
            else:
                now[part] += value * much
        return now

    def speed(self, name, leg, manner=None):
        move, (tempo, longer, _, _) = self.MOVES[name], MANNERS[manner or "steady"]
        return 2 * move["stride"] * longer * leg * tempo / (move["duty"] * move["seconds"])

    def gait(self, name, t, manner):
        """Each foot is on the ground for a share of the round and moves back exactly as fast as the body moves on."""
        move, (tempo, longer, higher, _) = self.MOVES[name], MANNERS[manner or "steady"]
        phase, duty, long, lift = t * tempo / move["seconds"], move["duty"], move["stride"] * longer, move["lift"] * higher
        run, whole = name == "run", 2 * math.pi

        def foot(offset):
            p = (phase + offset) % 1
            if p < duty:
                f = p / duty
                return (0, long * (1 - 2 * f), 0.0), 26 * ease((f - .7) / .3)
            q = (p - duty) / (1 - duty)
            return (0, long * (2 * ease(q) - 1), lift * math.sin(math.pi * q ** .85)), 40 * math.sin(math.pi * q) * (1 - q) + 20 * (1 - q)
        (lh, _), (rh, _), (lf, lt), (rf, rt) = (foot(offset) for offset in move["phases"])
        beat, wave = math.sin(whole * phase), math.cos(whole * phase)
        if self.body == "legless":
            return pose(hips=(0, 0, .02 * beat), wave=1.0 + .5 * run, crane=-6 * run, wag=0, look=4 * beat, lean=3 * run, spread=.8, flap=26 * math.sin(whole * phase))
        if self.body == "bird":
            if "fly" in move:  # nobody runs who can fly
                flap = math.sin(whole * phase * 1.5)
                return pose(up=move["fly"] * min(1, t / .5) + .06 * flap, lean=26, crane=-4, nod=4, spread=1, flap=10 + 42 * flap, lf=(-.02, -.60, .55), rf=(-.02, -.66, .55), lt=50, rt=50, tail=-6)
            return pose(hips=(.05 * beat, 0, -.04 - .02 * math.cos(2 * whole * phase)), hip_roll=5 * beat, crane=7 * math.cos(2 * whole * phase), lf=lf, rf=rf, lt=lt, rt=rt, tail=4 * beat)
        if run:
            return pose(up=.10 * max(0, math.sin(whole * (phase - .80))), hips=(0, 0, -.06), lean=7 * math.sin(whole * (phase - .10)), arch=20 * math.cos(whole * (phase - .84)), crane=-8 - 8 * math.sin(whole * (phase - .1)), nod=2,
                        lh=lh, rh=rh, lf=lf, rf=rf, lt=lt, rt=rt, ears=-.6, tail=18 + 8 * wave, jaw=.12, spread=.3)
        return pose(hips=(.022 * beat, 0, -.025 + .010 * math.cos(2 * whole * phase)), hip_roll=3 * beat, twist=-4 * wave, bend=4 * beat, crane=3 * math.cos(2 * whole * phase), nod=3, look=-2 * beat, lh=lh, rh=rh, lf=lf, rf=rf, lt=lt, rt=rt, wag=9 * beat, tail=4, ears=.3)

    @staticmethod
    def speak(now, body, strength, talking):
        """The voice direction in the neck, ears and tail."""
        amount, out = .4 + .6 * strength, dict(now)
        for name, value in {"lean_in": dict(crane=-10, nod=6, ears=.4), "forward_tense": dict(crane=-12, nod=4, ears=-.9, tail=8), "chest_out_arms_back": dict(crane=14, nod=-10, ears=-.6, spread=.5), "shoulders_drop": dict(crane=-20, nod=14, ears=-.8, tail=-16),
                            "lean_away": dict(crane=10, nod=4, ears=-1, tail=-14, lean=-4), "head_tilt": dict(tilt=17, ears=.8), "relaxed": dict(tail=14, tilt=4, ears=.5)}.get(body, {}).items():
            out[name] += value * amount
        out["nod"] -= 5 * talking
        return out


REPERTOIRES = {"four_legs": Repertoire(_walkers(), "four_legs"), "bird": Repertoire(_birds(), "bird"), **dict.fromkeys(("serpent", "swimmer", "floating"), Repertoire(_legless(), "legless"))}
