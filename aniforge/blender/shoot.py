"""One shot: who stands where, when a hit lands, and what every single frame looks like."""

import json
import math
import random

import bpy
import numpy as np
from mathutils import Matrix, Vector

from look import flat, glow, linear, mesh_object, move_points, STYLE, no_notes, render_path, set_impact, use_style
from moves import ATTACKS, MANNERS, MOVES, Part, fight, freeze
from people import Person
from stage import box, FPS, Effects, camera_plan, courtyard, location, look_from, shake

GAP = 1.7  # metres between the two characters
# How far in front of the bone the surface is: of what gets hit, and of the fist or foot that hits it.
DEPTH = {"head": .09, "chest": .12, "knee": .05, "guard": .02}
TIP = {"lh": .07, "rh": .07, "rf": .06}
LINE_WIDTH = .0019  # of the picture's width


def smooth(track, seconds):
    """Averages a path over time, so the camera never copies a jerk of the body."""
    n, wide = len(track), seconds * FPS
    away = np.arange(n)[:, None] - np.arange(n)[None]
    weight = np.exp(-(away / wide) ** 2)
    return weight @ track / weight.sum(1, keepdims=True)


class Actor:
    """One character during one shot."""

    def __init__(self, person, side, base, length):
        self.person, self.size = person, getattr(person, "face_size", person.scale)  # cameras measure with the face
        self.room = getattr(person, "room", 0)  # how much more space than a person it needs
        reach = max(0, getattr(person, "front", 0) - .15)  # a long body stands farther back, so the faces are as far apart as ever
        self.place, self.ahead, self.facing = Vector((side * (GAP / 2 + reach), 0, 0)), Vector((-side, 0, 0)), -90 * side
        self.part = Part(base, person.leg * person.scale, length, person.moves, person.manner)
        self.aims = []  # (from, to, limb, height) in body time

    def stand(self, body, pose=None):
        aim = next(((limb, height) for start, end, limb, height in self.aims if start <= body <= end), None)
        self.person.clock = body
        self.person.stand(pose or self.part.at(body), self.place, self.facing, aim)

    def target(self, name):
        """What a blow goes for, and how far in front of that point the surface is."""
        if hasattr(self.person, "mark"):
            return self.person.mark(name)
        deep = DEPTH[name] * self.person.scale
        if name == "head":
            return self.person.head_point(), deep
        if name == "guard":
            hands = [self.person.point(hand) for hand in ("leftHand", "rightHand")]
            return max(hands, key=lambda hand: hand.dot(self.ahead)), deep
        return self.person.point({"chest": "chest", "knee": "leftLowerLeg"}[name]), deep

    def follow(self, times):
        heads, roots = [], []
        for body in times:
            self.stand(body)
            heads.append(self.person.head_point())
            roots.append(self.person.world.translation.copy())
        self.tracks = {"still": smooth(np.array(heads), 1.6), "head": smooth(np.array(heads), .35), "root": smooth(np.array(roots), .22)}

    def _track(self, name, t):
        return Vector(self.tracks[name][min(len(self.tracks[name]) - 1, max(0, round(t * FPS)))])

    def still(self, t):
        return self._track("still", t)

    def head(self, t):
        return self._track("head", t)

    def root(self, t):
        return self._track("root", t)


def featured(shot):
    important = set(shot.get("focus", [])) | set((shot.get("exchange") or {}).values())
    if shot.get("speaker"):
        important.add(shot["speaker"])
    for action in shot.get("actions", []):
        important.add(action["who"])
        if action.get("target"):
            important.add(action["target"])
    return important


class Studio:
    """The scene that all shots share. It is built once."""

    def __init__(self, job, folder):
        self.folder = folder
        for thing in list(bpy.data.objects):
            bpy.data.objects.remove(thing)
        self.scene = scene = bpy.context.scene
        no_notes(scene)
        scene.render.engine = "BLENDER_EEVEE"
        scene.eevee.taa_render_samples = 32 if job["mode"] == "final" else 8
        scene.view_settings.view_transform = "Standard"
        scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0, 0, 0, 1)
        scene.render.resolution_x, scene.render.resolution_y = job["resolution"]
        art = (job.get("setting") or {}).get("art")
        use_style(job.get("style", "cel"), scene, art)
        STYLE["directed"] = bool(job.get("shots") and job["shots"][0].get("direction_notes"))
        self.hold = art["hold"] if art else 1 if STYLE["name"] == "jewel" else 2
        scene.render.resolution_percentage, scene.render.fps = 100, job["fps"]
        scene.render.image_settings.file_format, scene.render.image_settings.color_mode = "PNG", "RGB"
        self.sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
        scene.collection.objects.link(self.sun)
        self.sun.data.energy, self.sun.data.angle, self.sun.data.shadow_maximum_resolution = math.pi, 0, .0004
        self.camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
        self.camera.data.clip_start = .05
        scene.collection.objects.link(self.camera)
        scene.camera = self.camera
        shot = next(iter(job.get("shots", [])), {})
        self.cinematic = shot.get("cinematic", "bounce" in STYLE)
        self.setting = job.get("setting")
        self.scenery = bpy.data.collections.new(self.setting["name"] if self.setting else "courtyard")
        scene.collection.children.link(self.scenery)
        if job.get("turntable"):
            world = scene.world.node_tree
            background = world.nodes["Background"]
            background.inputs[0].default_value = (.58, .62, .71, 1)
            world.links.new(world.nodes.new("ShaderNodeLightPath").outputs["Is Camera Ray"], background.inputs[1])
        elif self.setting:
            STYLE["line"] *= self.setting["ink"]
            STYLE["shade"] *= self.setting["shade"]
            wet = (self.cinematic and self.setting["surface"] in ("stone", "metal", "wood")
                   and bool({"rain", "rain_slow"}.intersection(shot.get("effects", [])))
                   and not shot.get("detail"))
            if wet:
                scene.eevee.use_raytracing = True
            location(self.scenery, self.setting, wet=wet)
        else:
            courtyard(self.scenery)
        articulated = STYLE["directed"] or bool(self.setting) or any(MOVES[a["move"]].get("gesture")
                                                 for shot in job.get("shots", []) for a in shot["actions"])
        light = shot.get("detail") in ("light", "storyboard") and job["mode"] != "final"
        if light:
            scene.eevee.taa_render_samples = 2
        elif self.cinematic and job["mode"] == "preview":
            scene.eevee.taa_render_samples = 12
        important = featured(shot)
        self.people = {}
        for character in job["characters"]:
            key = character["id"]
            design = dict(character, cinematic=self.cinematic, eye_patch=shot.get("eye_patches", {}).get(key),
                          simplify=light and key not in important)
            if STYLE["directed"]:
                design["fitting"] = shot["direction_notes"]["wardrobe"][key]
            self.people[key] = person(design, scene.collection, folder, articulated)

    def portrait(self, name, angle=22):
        """One character on its own, from head to foot, turned a little."""
        person, view = self.people[name], Vector((0, -3.75, 1.15))
        if getattr(person, "fit", None) and not self.scene.render.resolution_x == self.scene.render.resolution_y:
            return self.close_portrait(name, angle, 1)
        pose = person.moves.sample("idle", 0, person.manner)
        if STYLE["directed"]:
            pose.update(lh=(.66, .02, -.75), rh=(.66, .02, -.75), look=0, tilt=0, nod=0)
        person.stand(pose, (0, 0, 0), angle)
        person.show({"face": "calm", "strength": 1, "mouth": {}, "blink": 0, "look": 0, "gap": 0}, 0)
        person.lines(.0035 * STYLE["line"])
        self.sun.rotation_euler = (math.radians(50), 0, math.radians(18))
        if hasattr(person, "span"):
            self.camera.data.type = "ORTHO"
            ratio = max(1, self.scene.render.resolution_y / self.scene.render.resolution_x)
            self.camera.data.ortho_scale = max(person.height, person.span * ratio) * 1.16
            middle = Vector((0, 0, person.height / 2))
            self.camera.matrix_world = look_from(middle + Vector((0, -4, .16)), middle)
        else:
            self.camera.matrix_world, self.camera.data.angle = look_from(view, Vector((0, 0, .93 * person.scale))), math.radians(34)

    def close_portrait(self, name, yaw=0, smile=0, blink=0, mouth=None, tilt=0):
        person = self.people[name]
        pose = person.moves.sample("idle", 0, person.manner)
        pose["look"] = yaw
        person.stand(pose, (0, 0, 0), 0)
        person.show(dict(face="smile_soft_eyes" if smile else "calm", strength=smile or 1,
                         mouth=mouth or {}, blink=blink, look=0, gap=0), 0)
        person.lines(.00085 * STYLE["line"])
        self.sun.rotation_euler = (math.radians(45), 0, math.radians(-56))
        target = person.head_point() - Vector((0, 0, .058))
        self.camera.matrix_world = look_from(target + Vector((0, -1.15, .045)), target, tilt)
        self.camera.data.angle = math.radians(28)

    def picture(self, path):
        self.scene.render.filepath = render_path(path)
        bpy.ops.render.render(write_still=True)


def person(character, collection, folder, articulated=False):
    if character["source"]["type"] == "maker":
        return Person(character, collection, articulated)
    if character["source"]["type"] == "build":
        from constructed import Constructed
        return Constructed(character, collection)
    if character["source"]["type"] == "design":
        if character["source"]["design"]["stance"] == "person":
            from detailed import Detailed
            return Detailed(character, collection)
        from creature import Creature
        return Creature(character, collection)
    from imported import Imported
    return Imported(character, collection, folder)


STREAKS, STEPS = 3, 12


def swing_arc(where):
    faces = [(o + i * 2, o + i * 2 + 1, o + i * 2 + 3, o + i * 2 + 2) for o in range(0, STREAKS * STEPS * 2, STEPS * 2) for i in range(STEPS - 1)]
    trail = mesh_object("swing", np.zeros((STREAKS * STEPS * 2, 3)), faces, glow("swing", (.90, .95, 1, 1), 1.1), smooth=False, where=where)
    trail.visible_shadow = False
    return trail


class Shot:
    def __init__(self, studio, shot, catalogue):
        self.studio, self.shot, self.length = studio, shot, shot["frames"] / FPS
        self.where = bpy.data.collections.new(shot["id"])
        studio.scene.collection.children.link(self.where)
        fight = any(action["move"] in ATTACKS for action in shot["actions"])
        self.performance = None
        self.actors = {}
        for number, (name, who) in enumerate(studio.people.items()):
            who.restart()
            self.actors[name] = Actor(who, 1 if number % 2 else -1, "guard" if fight else "idle", self.length)
        if (studio.setting or any(hasattr(p, "span") for p in studio.people.values())) and len(self.actors) == 1:
            solo = next(iter(self.actors.values()))
            solo.place, solo.ahead, solo.facing = Vector((0, 0, 0)), Vector((.342, -.94, 0)), 20
        for index, (name, actor) in enumerate(self.actors.items()):
            mark = shot.get("marks", {}).get(name)
            if mark:
                actor.place = Vector((mark["x"], mark["y"], 0))
                actor.facing = mark["yaw"]
            elif len(self.actors) > 2:
                actor.place = Vector(((index - (len(self.actors) - 1) / 2) * .92, 0, 0))
                actor.facing = -22 if actor.place.x > 0 else 22
            actor.ahead = Vector((math.sin(math.radians(actor.facing)), -math.cos(math.radians(actor.facing)), 0))
        for action in shot["actions"]:
            if action["move"] in ATTACKS and len(self.actors) > 2:
                attacker = self.actors[action["who"]]
                delta = self.actors[action["target"]].place - attacker.place
                if delta.length > .001:
                    attacker.ahead = delta.normalized()
                    attacker.facing = math.degrees(math.atan2(delta.x, -delta.y))
        for action in shot["actions"]:
            self.actors[action["who"]].part.add(action["move"], action["start"])
        for actor in self.actors.values():
            actor.part.settle()
        self._land(catalogue)
        for actor in self.actors.values():
            actor.follow([freeze(n / FPS, self.stops) for n in range(shot["frames"])])
        self.speaker = self.actors[shot.get("speaker", shot["focus"][0])] if shot["line"] else None
        self.acting = catalogue["directions"].get(shot["direction"])
        self.expressions = {i: catalogue["directions"][d]["face"] for i, d in shot.get("expressions", {}).items()}
        self.mouth = json.loads((studio.folder / shot["mouth"]).read_text(encoding="utf-8"))["shapes"] if shot["mouth"] else {}
        self.fight = fight
        self.exchange = shot.get("exchange")
        self.cinematic = studio.cinematic
        self.trail = swing_arc(self.where) if self.arcs else None
        self.letters = []
        if self.exchange:
            for number, colour in enumerate(("#fff4ce", "#86d9f9")):
                paper = mesh_object(f"Letter {number}", *box((0, 0, 0), (.19, .009, .125)), flat("Paper", linear(colour)), where=self.where)
                if self.cinematic:
                    self._envelope(paper, number)
                else:
                    seal = mesh_object(f"Seal {number}", *box((0, -.006, 0), (.035, .004, .035)), flat("Seal", linear("#a72b34")), where=self.where)
                    seal.parent = paper
                self.letters.append(paper)
        moment = self.hits[0][0] if self.hits else shot["line_start"]
        self.jolts = [hit[0] for hit in self.hits] or [moment]
        self.look = camera_plan(shot["camera"], self.actors, shot["focus"], self.length, moment, bool(studio.setting) or hasattr(self.actors[shot["focus"][0]].person, "span"))
        lead = self.actors[shot["focus"][0]]
        powered = next((a for a in shot["actions"] if a["move"] == "power_up"), None)
        # The light comes over the camera's shoulder, and in a talking shot from the side the speaker looks at.
        studio.sun.rotation_euler = (math.radians(50), 0, math.radians(studio.setting["sun"] if studio.setting else (34 * lead.ahead.x if shot["line"] else -10)))
        self.glow = (self.actors[powered["who"]], powered["start"] + .35) if powered else (lead, shot["line_start"] if shot["line"] else 0)
        self.effects = Effects(shot, self.where, self.hits, lead.root(0) + Vector((0, 0, .9)), self.glow[0].person, studio.camera)
        chance = random.Random(shot["seed"])
        self.blinks = {name: [t for t in np.cumsum([chance.uniform(1.2, 3.8) for _ in range(12)])] for name in self.actors}

    def _envelope(self, paper, number):
        from people import ball, join, tube

        def detail(name, mesh, shade):
            obj = mesh_object(name, *mesh, flat(name, linear(shade)), where=self.where)
            obj.parent = paper

        def flap(y, bottom):
            return [(-.095, y, .0625), (0, y, bottom), (.095, y, .0625)], [(0, 1, 2)]

        detail("Envelope seams", join([tube([(s * .095, -.005, -.062), (0, -.005, .018)], [.00085] * 2, 6)
                                        for s in (-1, 1)]), "#c19d78" if not number else "#457aa6")
        detail("Fold shadow", flap(-.006, -.025), "#d7ad82" if not number else "#467999")
        detail("Fold", flap(-.0065, -.019), "#fffbea" if not number else "#b7eafa")
        detail("Wax", ball((0, -.009, -.01), (.018, .005, .018), 28), "#812536")
        detail("Seal rim", ball((0, -.010, -.009), (.016, .005, .016), 28), "#cc4350")
        detail("Impression", ball((0, -.012, -.009), (.012, .004, .012), 28), "#972539")
        detail("Embossed star", ([(0, -.017, .0005), (-.005, -.017, -.009),
                                  (0, -.017, -.0185), (.005, -.017, -.009)], [(0, 1, 2, 3)]), "#ffbf76")

    def _direct(self, name, actor, pose, face, t):
        mark = self.shot.get("marks", {}).get(name, {})
        look = mark.get("look")
        if ("bounce" in STYLE and not look and not self.exchange and not self.fight
                and name in self.expressions and actor is not self.speaker and not actor.part.acts):
            # A silent reaction starts in the eyes, then settles into the head and shoulders.
            # Leave authored actions, sightlines and contact poses alone.
            timing = min(.85, self.length * .70)
            def ease(delay, span):
                u = min(1, max(0, (t / timing - delay) / span))
                return u * u * (3 - 2 * u)
            goal = {"smile_soft_eyes": (-4, 6, 7), "low_brows_eyes_down": (10, -5, -9),
                    "hard_brows_tight_mouth": (5, -3, 11), "wide_eyes": (-6, 2, -8)}.get(face["face"])
            if goal:
                pitch, tilt, yaw = goal
                lead, follow = ease(.06, .24), ease(.21, .68)
                pose["nod"] += pitch * follow + 3 * math.sin(follow * math.pi)
                pose["tilt"] += tilt * ease(.26, .74)
                pose["look"] += yaw * follow
                pose["twist"] += yaw * .36 * ease(.4, .85)
                face["look"] = (lead - .78 * follow) * math.copysign(.79, yaw)
                face["strength"] = .12 + .88 * ease(.15, .80)
        if look:
            delta = self.actors[look].place - actor.place
            yaw = math.degrees(math.atan2(delta.x, -delta.y))
            turn = (yaw - actor.facing + 180) % 360 - 180
            pose["look"] = max(-58, min(58, turn))
            face["look"] = max(-1, min(1, turn / 45))
        if not self.exchange:
            return
        pair = (self.exchange["giver"], self.exchange["receiver"])
        if name not in pair:
            return
        # Reach with the near hand. The envelopes trade sides at the centre of the gesture.
        amount = math.sin(math.pi * t / self.length) ** 2
        for hand in ("lh", "rh"):
            high = (hand == "rh") == (name == pair[0])
            reach = (.02, .87 if high else .78, -.18 if high else -.48)
            pose[hand] = tuple(a + (b - a) * amount for a, b in zip(pose[hand], reach))
        face["open_hand"] = amount

    def _letters(self, t):
        giver, receiver = (self.actors[self.exchange[key]].person for key in ("giver", "receiver"))
        f = max(0, min(1, (t / self.length - .42) / .16))
        f = f * f * (3 - 2 * f)
        for i, paper in enumerate(self.letters):
            start, end = (receiver, giver) if i else (giver, receiver)
            first = start.point("rightHand")
            last = end.point("leftHand")
            paper.location = first.lerp(last, f) + Vector((0, -.048, .018))
            paper.rotation_euler.y = (.22 - .44 * f) * (1 - 2 * i)

    def _land(self, catalogue):
        """Moves each attacker forward so far that the blow really touches, and lets the other one react at that moment."""
        self.stops, self.hits, self.arcs = [], [], []
        blows, _ = fight(self.shot, {name: move.get("reaction") for name, move in catalogue["moves"].items()})
        for blow in blows:
            action, moment, answer = blow["action"], blow["moment"], blow["answer"]
            attacker, defender = self.actors[action["who"]], self.actors[action["target"]]
            move, tip = attacker.person.moves.MOVES[action["move"]], attacker.person.tip
            aimed = "guard" if answer == "block" and move["target"] != "knee" else move["target"]
            defender.stand(moment, {**defender.part.at(moment), "side": 0} if answer != "dodge" else {**defender.part.sample("guard", 0), "fwd": 0})
            spot, deep = defender.target(aimed)
            limb = move["limb"]
            blunt = TIP.get(limb, 0) * attacker.person.scale
            attacker.aims.append((action["start"], action["start"] + move["seconds"], limb, spot.z))
            attacker.stand(moment)
            act = next(a for a in attacker.part.acts if a["move"] == action["move"] and a["start"] == action["start"])
            short = spot.z - tip(limb).z
            above = 0.0  # how far a creature in the air can come down to its target
            if hasattr(attacker.person, "mark"):
                above = max(0.0, attacker.part.at(moment)["up"]) + (.6 if attacker.person.stance in ("floating", "swimmer") else 0)
            if short > .005 or above and short < -.005:  # too small to reach that high, so the blow becomes a leap
                act["rise"] = max(short / attacker.part.leg, -above)
                attacker.stand(moment)
            gap = (spot - tip(limb)).dot(attacker.ahead) - deep - blunt
            act["lunge"] = max(-.4, gap)
            if hasattr(attacker.person, "mark") or hasattr(defender.person, "mark"):
                attacker.stand(moment)
                bodies = sum(getattr(one.person, "front", 0) for one in (attacker, defender)) + .5
                act["back"] = max(0.0, bodies - (defender.person.world.translation - attacker.person.world.translation).dot(attacker.ahead))
            if limb != "jaw":  # teeth leave no trace in the air
                self.arcs.append((moment, blow["time"], attacker, limb))
            if not blow["hit"]:
                continue
            self.stops.append((moment, move["stop"] / FPS))
            attacker.stand(moment)
            self.hits.append((blow["time"], tip(limb) + attacker.ahead * blunt))
            if blow["reaction"]:
                defender.part.add(blow["reaction"], moment)

    def _arc(self, t, body):
        """Behind a fast hand or foot the air shows its path for a few frames, as in drawn fights."""
        points = np.zeros((STREAKS * STEPS * 2, 3))
        for moment, seen, actor, limb in self.arcs:
            if not (moment - .13 < body and t < seen + 3.5 / FPS):
                continue
            end, now = min(body, moment), (actor.person.turns, actor.person.places, actor.person.world)
            path = []
            for age in np.linspace(.15, 0, STEPS):
                actor.stand(end - age)
                path.append((actor.person.elbow(limb), actor.person.tip(limb)))
            actor.person.turns, actor.person.places, actor.person.world = now
            a, b = (np.array(side) for side in zip(*path))
            fast = np.linalg.norm(b[-1] - b[0])
            size_ = max(.5, np.linalg.norm(b[-1] - a[-1]) / .4)
            fade = size_ * min(1, max(0, (fast - .25) / .35)) * max(0, 1 - max(0, t - seen) * FPS / 4)
            grow = np.linspace(0, 1, STEPS)
            rows = []
            for reach, wide, late in ((1.10, .055, 0), (.92, .030, .15), (.74, .018, .35)):
                middle = a + (b - a) * reach
                size = wide * fade * np.clip((grow - late) / (1 - late), 0, 1) ** 1.6 * np.minimum(1, (1.02 - grow) * 9)
                way = (b - a) / np.maximum(np.linalg.norm(b - a, axis=1, keepdims=True), 1e-6)
                rows.append(np.stack([middle - way * size[:, None], middle + way * size[:, None]], 1))
            points = np.concatenate(rows).reshape(-1, 3)
        move_points(self.trail, points)

    def _face(self, name, actor, t, body):
        doing = actor.part.doing(body)
        voice = int(round((t - self.shot["line_start"]) * FPS))
        talking = actor is self.speaker and self.acting
        mouth = {shape: values[voice] for shape, values in self.mouth.items() if 0 <= voice < len(values)} if talking else {}
        blink = max([0.0] + [1.0 if 0 <= t - at < .09 else .5 if 0 <= t - at < .17 else 0.0 for at in self.blinks[name]])
        face, strength = ("fight" if self.fight or doing and doing["move"] in ("guard", "power_up", *ATTACKS) else "calm"), .8
        if talking:
            face, strength = self.acting["face"], self.shot["strength"]
        elif doing and MOVES[doing["move"]].get("face"):
            face, strength, blink = "hurt", 1.0, 0
        if doing and not talking:
            face = {"wave": "smile_soft_eyes", "celebrate": "smile_soft_eyes", "sway": "smile_soft_eyes",
                    "bow": "low_brows_eyes_down", "wonder": "wide_eyes", "recoil": "wide_eyes",
                    "think": "narrow_eyes_small_mouth"}.get(doing["move"], face)
        own = MANNERS[actor.person.manner or "steady"].get("face")
        if own and face == "calm":  # nothing happens, so the temperament shows
            face, strength = own
        face = self.expressions.get(name, face)
        gap = .5 if doing and doing["move"] in ATTACKS and not talking else .35 if face == "hurt" else 0
        return {"face": face, "strength": strength, "mouth": mouth, "blink": blink, "look": 0, "gap": gap}

    def frame(self, number):
        """Sets up one frame, counted from 0. The body follows the chosen cadence, the camera moves every frame."""
        # Keep attack contact on its original two-frame cadence.
        hold = 2 if self.fight else self.studio.hold
        t, held = number / FPS, number // hold * hold / FPS
        body = freeze(held, self.stops)
        fast = self.effects.names & {"speed_lines"} and not self.shot["actions"]
        performances = []
        for name, actor in self.actors.items():
            pose, face, doing = actor.part.at(body), self._face(name, actor, held, body), actor.part.doing(body)
            move = doing["move"] if doing else actor.part.base
            if actor is self.speaker and self.acting and move not in ATTACKS and "gait" not in MOVES[move] and not MOVES[move].get("gesture"):
                pose = actor.person.moves.speak(pose, self.acting["body"], self.shot["strength"], min(1, sum(face["mouth"].values())))
            if MOVES[move].get("tremble") and body - doing["start"] > .35:
                pose["side"] += MOVES[move]["tremble"] * (1 if number // 2 % 2 else -1)
            fast = fast or move == "run" or move in ATTACKS and body - doing["start"] < MOVES[move]["contact"] + .2
            if move == "think":
                face["thinking"] = min(1, (body - doing["start"]) * 5)
            elif MOVES[move].get("gesture"):
                elapsed = body - doing["start"]
                remaining = MOVES[move]["seconds"] - elapsed
                face["open_hand"] = min(1, elapsed * 5, 1 if MOVES[move]["loop"] else max(0, remaining * 5))
            self._direct(name, actor, pose, face, held)
            if self.performance:
                self.performance.act(name, pose, face, t)
            actor.stand(body, pose)
            strong = self.glow[0] is actor and "energy_glow" in self.effects.names and t >= self.glow[1]
            wind = .35
            if "bounce" in STYLE and self.effects.names & {"rain", "rain_slow"}:
                wind += .52 * (.5 + .5 * math.sin(4 * held - 1))
            performances.append((actor.person, face, 1.1 if strong else wind))
        for person, face, wind in performances:
            person.show(face, held, wind)
        if self.performance:
            self.performance.hands(number)
        if self.trail:
            self._arc(t, body)
        at, target, fov = self.look(t)
        roll = 0.
        if self.performance:
            at, target, fov, roll = self.performance.frame_camera(t, at, target, fov)
        if STYLE["name"] == "impact" and self.hits and self.shot["camera"] == "low_side_track":
            # Anticipate the nearest hit, hold through contact, ease back on recovery.
            moment, hit = min(self.hits, key=lambda item: abs(item[0] - t))
            age = (t - moment) * FPS
            push = math.exp(-(age / (4 if age < 0 else 7)) ** 2)
            target = target.lerp(hit, .37 * push)
            fov *= 1 - .23 * push
            roll = math.radians(-3 - 6 * push)
        if self.exchange:
            self._letters(held)
            if self.shot.get("focus_on") == "@letter":
                target = self.letters[0].location.copy()
                at, fov = target + Vector((0, -1.6, .17)), 42
        power = .013 if "shake_strong" in self.effects.names else .005 if "shake_light" in self.effects.names else 0
        x, y = shake(t, self.jolts, power, self.shot["seed"]) if power else (0, 0)
        view = look_from(at, target) @ Matrix.Rotation(x, 4, "Y") @ Matrix.Rotation(y, 4, "X")
        if roll:
            view @= Matrix.Rotation(roll, 4, "Z")
        camera, scene = self.studio.camera, self.studio.scene
        camera.matrix_world, camera.data.angle = view, math.radians(fov)
        if self.cinematic:
            camera.data.dof.use_dof = True
            camera.data.dof.focus_distance = (at - target).length
            camera.data.dof.aperture_fstop = 3.2 if self.shot["camera"] != "wide_two" else 7.1
            if "bounce" in STYLE and self.shot["camera"] not in ("wide_two", "low_side_track", "orbit"):
                camera.data.dof.aperture_fstop = 2.0 if STYLE["name"] in ("waterlight", "jewel") else 2.8
            camera.data.dof.aperture_blades = 7
        else:
            camera.data.dof.use_dof = False
        wide = scene.render.resolution_x / scene.render.resolution_y
        for actor in self.actors.values():
            away = (actor.person.point("chest") - at).length
            weight = .68 if self.cinematic else 1
            actor.person.lines(min(.012, max(.0006, weight * LINE_WIDTH * 2 * math.tan(math.radians(fov) / 2) * away)) * STYLE["line"])
        who, since = self.glow
        self.studio.scenery.hide_render = self.effects.show(t, (view, fov, wide), (who.person.point("spine"), getattr(who.person, "height", 1.75 * who.size)) if t >= since else None, 1.0 if fast else 0.0)

    def remove(self):
        set_impact(False)
        self.studio.scenery.hide_render = False
        for thing in list(self.where.objects):
            data = thing.data
            bpy.data.objects.remove(thing)
            if data and not data.users:  # the aura shares its shapes with the character
                (bpy.data.meshes if isinstance(data, bpy.types.Mesh) else bpy.data.lights).remove(data)
        bpy.data.collections.remove(self.where)
        for group in [g for g in bpy.data.node_groups if g.name.startswith("behind")]:
            bpy.data.node_groups.remove(group)
