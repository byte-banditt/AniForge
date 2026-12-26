"""Shot-local drawings, animated stage business and editable performance takes."""
import json
import math
import random

import bpy
import gpu
import numpy as np
from mathutils import Vector, Matrix

from look import flat, glow, linear, mesh_object, move_points, painted, toon
from people import ball, join, tube
from stage import box


def ease(x):
    x = max(0, min(1, x))
    return x*x*(3-2*x)


def draw(name, shapes, colour, where, light=0):
    material = glow(name, linear(colour), light) if light else painted(name, linear(colour), scale=.42)
    return mesh_object(name, *join(shapes), material, where=where)


def disc(x, y, z, radius, thickness):
    return tube([(x, y, z), (x, y+thickness, z)], [radius]*2, 64)


def details(where, world):
    """Foreground silhouettes and depth-separated landmarks."""
    kind = world["kind"]
    rng = random.Random(54)
    for key, xyz in world["objects"].items():
        draw(key, [box(xyz, (.26, .22, .25))], "#bf6746", where)
    if kind == "clock":
        for x, y, z, r in [(-1.28, 1.9, 1.58, .79), (1.3, 2.6, 1.6, 1.02), (0, 4, 1.4, 1.13)]:
            gold, ink = [], []
            for j in range(60):
                a = math.tau*j/60
                dx, dz = math.sin(a)*r, math.cos(a)*r
                q = .73 if j % 5 == 0 else .84
                ink.append(tube([(x+q*dx, y-.03, z+q*dz), (x+.9*dx, y-.03, z+.9*dz)], [.016 if j%5 == 0 else .006]*2, 6))
                gold.append(ball((x+dx, y, z+dz), (.018,)*3, 6, 4))
            for a in (1.1, 5.9):
                ink.append(tube([(x, y-.05, z), (x+r*.67*math.sin(a), y-.05, z+r*.67*math.cos(a))], [.035, .006]))
            draw("Brass bezel", [disc(x, y+.04, z, r*1.07, .11), *gold], "#c17835", where)
            draw("Translucent dial", [disc(x, y, z, r*.95, .03)], "#e08447", where, .48)
            for j in range(6):
                a = math.tau*j/6
                cx, cz = x+.55*r*math.cos(a), z+.55*r*math.sin(a)
                radius = r*(.16 if j % 2 else .24)
                for q in (1,.8,.19):
                    ring = [(cx+q*radius*math.cos(t),y-.015,cz+q*radius*math.sin(t)) for t in np.linspace(0,math.tau,36)]
                    ink.append(tube(ring,[.008]*len(ring),5))
                for n in range(24):
                    angle = n*math.tau/24
                    dx, dz = radius*math.cos(angle),radius*math.sin(angle)
                    ink.append(tube([(cx+u*dx,y-.018,cz+u*dz) for u in (.16 if n%4==0 else .84,1.13)],[.012,.01],5))
            draw("Axle", [disc(x,y-.07,z,.046,.012)], "#ffd79e", where, 2.)
            draw("Enamel hands", ink, "#231731", where)
    if kind == "ridge":
        for x, y, z in [(-6, 9, 3.65), (3.6, 8, 3.45), (-2, 13, 2.8), (8, 15, 3.4)]:
            blades = [tube([(x,y,0),(x,y,z)], [.11,.05]), ball((x,y,z),(.16,)*3)]
            for k in range(3):
                a = math.tau*k/3 + x
                blades.append(tube([(x+t*math.sin(a), y-.1, z+t*math.cos(a)) for t in (0,.5,2.36)], [.035, .125, .012], 5))
            draw("Porcelain turbine", blades, "#fff1db", where)
    if kind == "stage":
        folds, gold = [], []
        for j in range(-35, 36):
            x = j*.19
            folds.append(tube([(x+math.sin(z*1.3+x)*.12, 3+math.cos(j)*.12, z) for z in range(7)], [.184]*7))
            gold.append(ball((x, 2.55, 2.5-.46*abs(math.sin(x*1.6))), (.034,)*3))
        for index, tone in enumerate(("#471630","#962e4b","#541735","#761632")):
            draw("Velvet drape", folds[index::4],tone,where)
        for i in range(3):
            gold.extend(ball((x,2.47,1.24+.22*i+.42*abs(math.sin(x*1.3))),(.014,)*3,6,4) for x in np.arange(-4,4,.062))
        draw("Curtain pearls", gold, "#ffa463", where, 1.8)
    if kind == "canal":
        draw("Ferry", [tube([(x,0,.05+.18*(abs(x)/1.9)**5) for x in np.linspace(-1.9,1.9,19)],
                            [(.145,.58*(1.04-(abs(x)/1.9)**3)) for x in np.linspace(-1.9,1.9,19)], 9)], "#533443", where)
        ribs, lanterns, cyan, stalls = [], [], [], []
        for i in range(-6,7):
            x, y, z = i*1.85, rng.uniform(3.8,5.2), rng.uniform(1.7,2.55)
            for dx in (-.88,.88):
                ribs.append(box((x+dx,y, z/2),(.066,.075,z)))
            ribs.append(box((x,y,z),(1.9,.12,.14)))
            ribs.append(box((x,y,.44),(1.86,.69,.11)))
            for dx in np.linspace(-.8,.8,6):
                stalls.append(box((x+dx,y,z-.29),(.292,.035,rng.uniform(.32,.53))))
            for j in (-.56,0,.56):
                h = z-.73+.12*abs(j)+rng.uniform(-.09,.09)
                r = rng.uniform(.078,.14)
                ribs.append(tube([(x+j,y-.12,z),(x+j,y-.12,h)],[.008]*2,5))
                for end in (-1,1):
                    ribs.append(box((x+j,y-.12,h+r*1.15*end),(r*1.2,r,.046)))
                (lanterns if i%3 else cyan).append(ball((x+j,y-.12,h),(r,r,r*1.34),12,8))
        draw("Pier and cords", ribs, "#11122e",where)
        draw("Indigo half curtains",stalls[::2],"#322349",where)
        draw("Wine half curtains",stalls[1::2],"#712539",where)
        draw("Market lamps",lanterns,"#ff6f39",where,2.4)
        draw("Blue lamps",cyan,"#2de5fa",where,1.65)
        draw("Moorings",[tube([(x,-1.34,-.1),(x,-1.34,1.03)],[.11,.075],9) for x in (-2.25,2.25)],"#18172d",where)
        reflections = []
        for i in range(25):
            x = (i-12)*.87
            for j in range(24):
                y = rng.uniform(.64, 5.8)
                reflections.append(box((x+rng.uniform(-.16,.16), y, .006), (rng.uniform(.02,.28),.018,.002)))
        draw("Broken reflections", reflections, "#ff9a67", where, .78)
    if kind in ("bridge", "ridge"):
        rails = []
        for j in range(-14, 15):
            if world["damage"] and abs(j)<2:
                continue
            rails.append(box((j*.92, 1.45, .5), (.045, .045, 1)))
            for z in (.21, .68, .98):
                rails.append(box((j*.92, 1.45, z), (.92, .045, .03)))
        draw("Parapet", rails, "#2e304b", where)
    sparks = []
    for _ in range(185):
        r = rng.uniform(.003,.023)
        sparks.append(ball((rng.uniform(-6,6),rng.uniform(.6,5),rng.uniform(.04,3.45)), (r,)*3, 5, 3))
    draw("Haze lights", sparks, "#ffd592" if kind != "canal" else "#89e9ff", where, 2.1)


def wardrobe(person, spec):
    if not hasattr(person, "face"):
        return []
    where, neck = person.where, person.rest["neck"].z
    if spec["coat"]:
        coat = tube([(0,.009,z) for z in (.66,.77,1.,neck-.1,neck)], [(.235,.18),(.23,.17),(.15,.124),(.195,.16),(.105,.11)], 32)
        obj = mesh_object("Storm coat", *coat, person.cloth, where=where)
        blend = np.clip((coat[0][:,2]-.84)/.28,0.,1.)
        person.dress(obj, {"chest": blend, "hips": 1-blend})
        folds = [tube([(0,-.168,.66),(0,-.161,.77),(0,-.117,1),(0,-.154,neck-.1),(0,-.103,neck)],[.003]*5,6)]
        folds += [tube([(s*.05,-.162,.76),(s*.097,-.154,.81),(s*.142,-.13,.85)],[.009]*3,6) for s in (-1,1)]
        person.dress(draw("Storm seams",folds,"#995233",where,.8),{"chest":1.},outline=False)
        hood = tube([(0,.06,neck-.1),(0,.03,neck-.02),(0,.025,neck+.03)],[(.163,.145),(.13,.151),(.09,.1)],24)
        person.dress(mesh_object("Folded hood",*hood,person.cloth,where=where),{"chest":1.})
    trim = []
    for sign in (-1,1):
        trim.append(tube([(sign*.077,-.058,neck), (sign*.052,-.115,neck-.08), (0,-.127,neck-.125)], [.004,.003,.002], 7))
    clasp = ball((0,-.13,neck-.126), (.021,.006,.021), 12)
    person.dress(draw("Gilt collar", [clasp,*trim], "#efae5b", where, .92), {"chest":1.}, outline=False)
    if spec["jewel"]:
        gem = ball((0,-.137,neck-.126), (.013,.009,.017), 7, 5)
        person.dress(draw("Opal", [gem], "#41dace", where, 1.24), {"chest":1.}, outline=False)
    panels = []
    if "tests" in spec:
        angle = spec["tests"][-1]["fold"]
        for sign in (-1,1):
            for row in range(3):
                feathers = []
                for j in range(7):
                    end = sign*(.72-row*.06-.038*j)
                    feathers.append(tube([(0,0,0), (.46*end,0,.08-.02*j), (end,0,.19-.045*j)], [.016,.055,.002], 7))
                obj = draw("Wing", feathers, "#f2e1bd", where)
                obj.parent, obj.parent_type, obj.parent_bone = person.armature, "BONE", "chest"
                bone = person.armature.data.bones["chest"]
                obj.matrix_parent_inverse = (bone.matrix_local @ Matrix.Translation((0,bone.length,0))).inverted()
                obj.location = (sign*.16,.16+row*.055,1.32-row*.19)
                panels.append((obj, math.radians(sign*(angle+2*row))))
    return panels


def ink(where, name, colour):
    data = bpy.data.grease_pencils.new(name)
    obj = bpy.data.objects.new(name, data)
    where.objects.link(obj)
    mat = bpy.data.materials.new(name)
    bpy.data.materials.create_gpencil_data(mat)
    mat.grease_pencil.color = linear(colour)
    data.materials.append(mat)
    layer = data.layers.new(name, set_active=True)
    layer.use_lights = False
    return layer


def strokes(layer, frame, paths, width):
    drawing = layer.frames.new(frame).drawing
    if paths:
        drawing.add_strokes([len(path) for path in paths])
        for stroke, path in zip(drawing.strokes, paths):
            for i, (point, pos) in enumerate(zip(stroke.points, path)):
                point.position = pos
                point.radius = width*(.25+.75*math.sin(math.pi*i/(len(path)-1)))
                point.opacity = 1
        drawing.tag_positions_changed()


def key_transform(obj, frame):
    obj.keyframe_insert("location", frame=frame)
    obj.keyframe_insert("rotation_quaternion" if obj.rotation_mode == "QUATERNION" else "rotation_euler", frame=frame)


class Performance:
    def __init__(self, shot):
        shot.performance = self
        self.shot = shot
        self.notes = shot.shot["direction_notes"]
        self.studio = studio = shot.studio
        self.lead = shot.shot["focus"][0]
        self.cast = list(studio.people.values())
        self.cue = self.notes["performance"]
        self.length = shot.shot["frames"]
        self.board = shot.shot["board"]
        studio.scene.frame_end = self.length
        studio.hold = 1
        if self.board:
            studio.scene.eevee.taa_render_samples = 3
        details(studio.scenery, self.notes["world"])
        self.panels, self.bakes, self.metrics = [], {}, []
        self.door = self.notes["world"]["kind"] == "gate" and any(a["move"]=="walk" for a in shot.shot["actions"])
        if self.door:
            draw("Door jambs", [box((x,1.52,1.05),(.15,.1,2.1)) for x in (-.555,.555)] +
                 [box((0,1.52,2.1),(1.3,.12,.12))], "#ab3e35",studio.scenery)
        for name, person in studio.people.items():
            self.panels += wardrobe(person, self.notes["wardrobe"][name])
            if hasattr(person, "face"):
                for obj in [person.face,person.hair_object,*[c["thing"] for c in person.tails+([person.cape] if person.cape else [])]]:
                    self.bakes[obj] = []
        self.lines = ink(studio.scene.collection, "Cheek hatching", "#bb574d")
        self.accents = ink(studio.scene.collection, "Light trails", "#ffdb90")
        key = bpy.data.lights.new("Portrait fill", "AREA")
        self.fill = bpy.data.objects.new("Portrait fill", key)
        studio.scene.collection.objects.link(self.fill)
        self.fill.location = (1.4,-1.2,2.3)
        self.fill.rotation_euler = (Vector((0,0,1.4))-self.fill.location).to_track_quat("-Z", "Y").to_euler()
        key.energy, key.size, key.color = 34, 2.1, (1,.64,.45)
        self.stage = self.notes["world"]["kind"]
        self.river = None
        if self.stage == "canal" and self.cue == "cross":
            self.river = bpy.data.objects.new("Drift past market",None)
            studio.scene.collection.objects.link(self.river)
            for obj in studio.scenery.objects:
                if obj.name != "Ferry" and obj.parent is None:
                    obj.parent = self.river
        self.lantern = None
        if self.notes.get("prop") == "lantern":
            self.lantern = draw("Paper lantern", [ball((0,0,-.174),(.109,.109,.136),24)], "#ff942a", studio.scene.collection, 2.8)
            hoops = [tube([(.11*math.cos(a),.11*math.sin(a),z) for a in np.linspace(0,math.tau,33)],[.003]*33,5)
                     for z in (-.145,-.174,-.203)]
            hoops += [tube([(-.06,0,-.06),(0,0,0),(.06,0,-.06)],[.005]*3,7)]
            draw("Bamboo", hoops, "#713440", studio.scene.collection).parent = self.lantern
            lamp = bpy.data.lights.new("Warm spill", "POINT")
            light = bpy.data.objects.new("Warm spill",lamp)
            studio.scene.collection.objects.link(light)
            light.parent, light.location = self.lantern, (0,-.14,-.14)
            lamp.energy, lamp.color = 8, (1,.36,.08)
        self.pin = None
        if self.cue == "pin":
            self.pin = draw("Setting", [disc(0,0,0,.039,.012)], "#ffb34c", studio.scene.collection, 1.2)
            stone = draw("Sea glass", [ball((0,-.008,0),(.027,.018,.031),8,5)], "#1ab9bd", studio.scene.collection, 1.15)
            rim = draw("Filigree", [ball((.039*math.cos(a),-.008,.039*math.sin(a)),(.005,)*3,6,4)
                                    for a in np.linspace(0,math.tau,18)], "#ffdc9a",studio.scene.collection,1.6)
            rim.parent = self.pin
            stone.parent = self.pin

    def act(self, name, pose, face, t):
        f = t*24/(self.length-1)
        a = ease((f-.12)/.53)
        if name == self.lead:
            pose["look"] += self.notes["turn"]*a
            pose["tilt"] += 4*math.sin(a*math.pi)
            face["look"] = self.notes["gaze"]*(ease(f*7)-.75*a)
            face["strength"] = .08+.92*ease((f-.22)/.64)
            face["blink"] = max(face["blink"], max(0,1-abs(f-.32)*12))
        if self.cue in ("pin", "catch"):
            first = name == self.shot.shot["visible"][0]
            if first or self.cue == "catch":
                hand = "rh" if first else "lh"
                pose["lean"] += 12*a
                pose["nod"] += 8*a
                pose["hips"] = (0,0,-.045*a)
                actor = self.shot.actors[name]
                person = actor.person
                if self.cue == "catch":
                    # The falling partner dips first. The catcher braces after the hands meet.
                    sink = ease((f-(.48 if first else .08))/.26)
                    lift = ease((f-.76)/.24)
                    load = sink - .68*lift
                    pose["hips"] = (0, .035*load, -.045*a - (.095 if first else .225)*load)
                    pose["lean"] += (7 if first else 17)*load
                    pose["nod"] += (10 if first else -15)*load
                    pose["bend"] += (-7 if first else 12)*load
                    pose["lh" if first else "rh"] = (.74, -.32, .28 if first else .68)
                actor.stand(t,pose)
                joint = "rightUpperArm" if first else "leftUpperArm"
                shoulder = person.point(joint)
                center = sum((self.shot.actors[k].place for k in self.shot.shot["visible"]), Vector())*.5
                goal = center + Vector((0,-.24,1.14-.14*math.sin(math.pi*f)))
                if self.cue == "pin":
                    other = self.shot.actors[self.shot.shot["visible"][1]]
                    goal = other.place + Vector((-.072,-.16,1.2))
                reach = person.world.to_quaternion().inverted() @ (goal-shoulder)/person.arm/person.scale
                target = ((-1 if first else 1)*reach.x,-reach.y,reach.z)
                pose[hand] = tuple((1-a)*v+a*w for v,w in zip(pose[hand],target))
                face["open_hand"] = .9-.64*ease((f-.64)*6)

    def frame_camera(self, t, at, target, fov):
        f = t*24/(self.length-1)
        roll = 0
        if not self.door and any(action["move"] in ("walk","recoil") for action in self.shot.shot["actions"]):
            face = self.studio.people[self.lead].head_point()
            at, target, fov = face+Vector((.14,-1.66,.035)), face-Vector((0,0,.07)), 36
        if self.cue in ("pin","catch"):
            target = (self.cast[0].point("chest")+self.cast[1].point("chest"))*.5+Vector((0,0,.17))
            at = target+Vector((.04,-2.65+.87*ease(f),.06))
            fov, roll = 39, math.radians((1-ease(f))*5)
            if self.cue == "catch":
                impact = ease((f-.32)/.33)
                target.z -= .23*(1-impact)
                at = target + Vector((.36-.56*impact, -3.95+2.08*impact, -.34+.45*impact))
                roll = math.radians(11-14*impact)
            if self.pin:
                t = ease((f-.26)/.44)
                target = target.lerp(self.cast[1].point("chest",(0,-.15,.10)),t)
                at = target + Vector((-.12,-2.42+1.66*t,.055))
                fov -= 12*t
        elif self.cue == "cross":
            at = Vector((-1.4+2.8*f,-5.4,.54))
            target, fov = Vector((0,0,1)), 44
        elif self.shot.shot["camera"] == "low_side_track":
            target = sum((p.world.translation for p in self.cast), Vector())/len(self.cast)+Vector((0,0,.84))
            at = target+Vector((.65,-4.6,-.39))
            fov, roll = 44, -.09
        elif self.shot.shot["camera"] in ("close_up","push_in_slow","drift_slight"):
            target += Vector((.045*(1-2*f),0,.008))
            fov *= .87
            if self.stage == "stage":
                fov *= .74
            if self.stage == "clock":
                fov *= .91
                target.x += .055
        return at, target, fov, roll

    def frame(self, n):
        from people import points_of
        studio = self.studio
        u = n/(self.length-1)
        if self.river:
            self.river.location.x = 1.6-3.2*u
            key_transform(self.river,n+1)
        cam = studio.camera
        if self.stage == "clock":
            studio.sun.rotation_euler.z = math.radians(-74+45*ease(u))
            self.fill.data.energy = 12+26*ease(u)
            self.fill.data.keyframe_insert("energy", frame=n+1)
            key_transform(studio.sun,n+1)
        layer, trails = [], []
        if self.lantern:
            self.lantern.location = studio.people[self.lead].point("leftHand")
            self.lantern.rotation_euler.y = .15*math.sin(u*6)
            key_transform(self.lantern,n+1)
        for obj, angle in self.panels:
            obj.rotation_euler.z = angle*min(1,u/.25,(1-u)/.15) if self.door else 0
            key_transform(obj,n+1)
        if self.panels and self.door:
            bpy.context.view_layer.update()
            margin = 1.
            for obj,angle in self.panels:
                matrix = obj.matrix_world
                for vertex in obj.data.vertices:
                    pt = matrix @ vertex.co
                    if abs(pt.y-1.52)<.11:
                        margin = min(margin,.48-abs(pt.x))
            self.metrics.append(dict(frame=n+1, door_clearance=round(margin,4)))
        for p in self.cast:
            if not hasattr(p,"face"):
                continue
            rot = p.world.to_quaternion() @ p.turns["head"]
            eye = rot.inverted() @ (cam.location - p.head_point()).normalized()
            # Ease the drawing toward the visible cheek as the nose crosses the far eye.
            raw = points_of(p.face.data)
            self.bakes[p.face].append(raw.astype("f"))
            offset = raw-p.head_centre
            if self.notes["correction"]:
                amount = ease((abs(eye.x)-.13)/.82)
                offset[:,0] += amount*eye.x*np.where(offset[:,2]<-.055,.019,.010)
                near = np.sign(offset[:,0]) == np.sign(eye.x)
                offset[:,0] += np.where(near, amount*.14*(offset[:,0]-.036*np.sign(eye.x)),0)
                projected = p._lay(offset[:,[0,2]],0)
                origin = p._lay((raw-p.head_centre)[:,[0,2]],0)
                offset[:,1] += projected[:,1]-origin[:,1]
                move_points(p.face, offset+p.head_centre)
            for sign in (-1,1):
                for i in range(5):
                    x, z = sign*(.043+i*.0036), -.041 + i*.0008
                    path = p._lay(np.array([[x+.003*t,z+.006*t] for t in (-.5,0,.5)]), 1)
                    layer.append([p.head_point()+rot@Vector(co)*p.scale for co in path])
            for finger in p.fingers:
                finger.keyframe_insert("value", frame=n+1)
        if self.cue in ("catch","pin"):
            a,b = self.cast
            wrist = a.point("rightHand")
            goal = b.point("leftHand") if self.cue=="catch" else b.point("chest",(0,-.15,.09))
            if self.pin:
                self.pin.location = wrist.lerp(goal,ease((u-.44)*5))
                key_transform(self.pin,n+1)
            self.metrics.append(dict(frame=n+1, wrist_distance=round((goal-wrist).length,4)))
            if .55<u<.83:
                for i in range(9):
                    d = math.tau*i/9
                    size = math.sin(math.pi*(u-.55)/.28)
                    trails.append([goal+Vector((math.sin(d)*t,-.12,math.cos(d)*t)) for t in (.06,.07+.06*size,.08+.12*size)])
        if self.shot.shot["camera"] == "low_side_track":
            for j in range(17):
                rng = random.Random(117+j+n//3)
                start = cam.location.x+rng.uniform(-2,2)
                z = rng.choice([rng.uniform(.02,.46),rng.uniform(1.53,1.85)])
                trails.append([(start-i,-.81,z+.012*math.sin(i*4)) for i in np.linspace(0,rng.uniform(.4,1.2),6)])
            for p in self.cast:
                for j in range(3):
                    pos = p.point("chest")
                    trails.append([pos+Vector((-x,.23,.18*j-.12+math.sin(x*3+u*9)*.09)) for x in np.linspace(.17,1.4,16)])
        strokes(self.lines,n+1,layer,.00057)
        strokes(self.accents,n+1,trails,.006)
        for p in self.cast:
            key_transform(p.armature,n+1)
            for bone in p.armature.pose.bones:
                key_transform(bone,n+1)
        key_transform(cam,n+1)
        cam.data.keyframe_insert("lens",frame=n+1)
        cam.data.dof.keyframe_insert("focus_distance",frame=n+1)
        for obj, samples in self.bakes.items():
            samples.append(points_of(obj.data).astype("f"))

    def save(self, folder):
        scene = self.studio.scene
        for obj, samples in self.bakes.items():
            corrected = len(samples)==2*self.length
            if corrected:
                plain, samples = samples[::2], samples[1::2]
            move_points(obj, plain[0] if corrected else samples[0])
            obj.shape_key_add(name="Basis")
            for n, pts in enumerate(samples):
                key = obj.shape_key_add(name=f"Pose {n+1}",from_mix=False)
                key.data.foreach_set("co",(plain[n] if corrected else pts).ravel())
                keys = [key]
                if corrected and self.notes["correction"]:
                    delta = obj.shape_key_add(name=f"Camera correction {n+1}",from_mix=False)
                    delta.relative_key = key
                    delta.data.foreach_set("co",pts.ravel())
                    keys.append(delta)
                for target in keys:
                    for frame, value in [(n,0.),(n+1,1.),(n+2,0.)]:
                        target.value = value
                        target.keyframe_insert("value", frame=frame)
        scene.frame_set(1)
        scene.render.filepath = "//renders/"
        scene.camera.select_set(True)
        bpy.context.view_layer.objects.active = scene.camera
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=str(folder/"take.blend"), compress=True, copy=True)
        gpu.init()
        report = dict(gpu=gpu.platform.renderer_get(), engine=scene.render.engine,
                      wings=len(self.panels), contact=self.metrics, drawings=len(self.lines.frames))
        (folder/"checks.json").write_text(json.dumps(report,indent=2))
