"""Shot-local drawings, animated stage business and editable performance takes."""
import json
import math
import random

import bpy
import gpu
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

from look import flat, glow, linear, mesh_object, move_points, painted, toon
from people import ball, join, tube, reach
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


def raincoat(person, ease_m):
    """Cut matching front/back edges from the same cross sections, in rig space."""
    s, build = person.shape, person.build
    waist, neck = s["spine"], s["neck"]
    hip = s["thigh"] + s["upper_leg"][0]*build + person.outfit["legs"]
    rows = [(waist-.34, hip+.045, .153*build, .006),
            (waist-.20, hip+.022, .133*build, .006)]
    rows += [(z, max(w*build, hip if z < waist-.05 else 0), d*build, y)
             for z,w,d,y in s["torso"] if waist-.19 < z < neck]
    rows.append((neck, .078*build, .071*build, .008))
    z, w, d, y = np.array(rows).T
    w, d = w+ease_m, d+ease_m
    def attach(name, shape, material, outline=True):
        vertices, faces = shape
        blend = np.clip((vertices[:,2]-waist+.10)/.21,0,1)
        obj = mesh_object(name, vertices, faces, material, where=person.where)
        person.dress(obj, {"chest": blend, "hips": 1-blend}, outline=outline, open_edge=True)
        person.coat_parts[obj] = (vertices, np.clip((waist-vertices[:,2])/.34,0,1)**2)
        return obj

    for name, angle in (("Front", -math.pi/2), ("Back", math.pi/2)):
        arc = np.linspace(angle-math.pi/2, angle+math.pi/2, 25)
        panel = np.stack([np.outer(w,np.cos(arc)), y[:,None]+np.outer(d,np.sin(arc)),
                          np.repeat(z[:,None],len(arc),axis=1)],axis=2)
        faces = [(i,i+1,i+26,i+25) for i in range((len(rows)-1)*25) if i%25 != 24]
        obj = attach("Storm coat "+name, (panel.reshape(-1,3),faces), person.cloth)
        obj["ease_mm"] = ease_m*1000
        for edge in (0,24):
            side = "Left" if panel[0,edge,0] > 0 else "Right"
            obj.vertex_groups.new(name=side+" seam").add(list(range(edge,len(rows)*25,25)),1.,'REPLACE')
    trim = flat("Storm piping", linear("#995233"))
    seams = [tube(list(zip(x, depth, z)), [.003]*len(z), 6)
             for x, depth in ((np.zeros_like(w), y-d-.002), (w,y), (-w,y))]
    attach("Storm seams", join(seams), trim, False)
    for side in ("left","right"):
        a,b,c = (np.array(person.rest[side+bone]) for bone in ("UpperArm","LowerArm","Hand"))
        t = np.linspace(0, min(.98, .92*person.parts.get("sleeves",1)), 15)
        path = a + np.outer(np.minimum(2*t,1), b-a) + np.outer(np.maximum(2*t-1,0),c-b)
        radius = np.interp(2*t,(0,.5,1,1.35,2),(*s["upper_arm"],*s["lower_arm"][1:]))*build
        radius += ease_m*.65 + .007 + person.outfit["wide"]*np.minimum(1,t/max(.01,person.outfit["sleeve"]))**1.6
        cap = ball(a, (radius[0]*1.01,)*3, 20, 12)
        person.dress(mesh_object(side+" sleeve cap", *cap, person.cloth, where=person.where),
                     {side+"UpperArm":.5, "chest":.5})
        sleeve = tube(path,radius,20,close=False)
        obj = mesh_object(side+" storm sleeve", *sleeve, person.cloth, where=person.where)
        lower = np.repeat(np.clip((t-.40)*5,0,1),20)
        person.dress(obj, {side+"UpperArm":1-lower,side+"LowerArm":lower},open_edge=True)
        obj.vertex_groups.new(name="Cuff").add(list(range(len(t)*20-20,len(t)*20)),1.,'REPLACE')
    return np.interp(neck-.126, z, y-d)


def wardrobe(person, spec):
    if not hasattr(person, "face"):
        return []
    where, neck = person.where, person.rest["neck"].z
    person.coat_parts = {}
    z, _, d, y = np.array(person.shape["torso"]).T
    surface = np.interp(neck-.126,z,y-d*person.build)
    if spec["coat"]:
        surface = raincoat(person, spec["coat_ease_mm"]*.001)
        hood = tube([(0,.06,neck-.1),(0,.03,neck-.02),(0,.025,neck+.03)],[(.163,.145),(.13,.151),(.09,.1)],24)
        person.dress(mesh_object("Folded hood",*hood,person.cloth,where=where),{"chest":1.})
    anchor = Vector((0, surface-.008, neck-.126))
    person.clasp = anchor-person.rest["chest"]
    trim = []
    for sign in (-1,1):
        trim.append(tube([(sign*.077,-.058,neck), (sign*.052,surface,neck-.08), anchor], [.004,.003,.002], 7))
    clasp = ball(anchor, (.021,.006,.021), 12)
    person.dress(draw("Gilt collar", [clasp,*trim], "#efae5b", where, .92), {"chest":1.}, outline=False)
    if spec["jewel"]:
        gem = ball(anchor+Vector((0,-.007,0)), (.013,.009,.017), 7, 5)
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


def hand_surface(person, side):
    hand = person.hands[side].evaluated_get(bpy.context.evaluated_depsgraph_get())
    verts = [hand.matrix_world @ v.co for v in hand.data.vertices]
    faces = [tuple(p.vertices) for p in hand.data.polygons if p.material_index == 0]
    return verts, faces


def prop_surface(prop):
    """Rigid prop and its mesh children, transformed into world space."""
    points, faces = [], []
    for obj in (prop, *prop.children):
        if obj.type != "MESH":
            continue
        matrix = prop.matrix_basis if obj == prop else prop.matrix_basis @ obj.matrix_basis
        base = len(points)
        faces.extend(tuple(base+i for i in p.vertices) for p in obj.data.polygons)
        points.extend(matrix @ v.co for v in obj.data.vertices)
    return points, faces


def clearance(fixed, moving, direction, lower, upper):
    """Approach from the outside until the first contact, then refine to sub-mm."""
    tree = BVHTree.FromPolygons(*fixed)
    vertices, faces = moving
    def intersects(distance):
        shift = direction*distance
        return tree.overlap(BVHTree.FromPolygons([v+shift for v in vertices],faces))
    # Start at a separating plane so a thin handle cannot pass through a finger.
    limit = max(p.dot(direction) for p in fixed[0])-min(p.dot(direction) for p in vertices)
    hi = min(upper, max(lower,limit+.001))
    while hi > lower:
        lo = max(lower,hi-.005)
        if intersects(lo):
            for _ in range(5):
                gap = (lo+hi)*.5
                if intersects(gap):
                    lo = gap
                else:
                    hi = gap
            return hi+.0004
        hi = lo
    return lower


def contact(hand, other):
    tree = BVHTree.FromPolygons(*other)
    return dict(overlap_faces=len(tree.overlap(BVHTree.FromPolygons(*hand))),
                nearest_mm=round(1000*min(tree.find_nearest(v)[3] for v in hand[0]),3))


def iris_widths(scene, person, rot, points):
    """Projected mesh spans in output pixels, before occlusion."""
    cam = scene.camera
    w, h = scene.render.resolution_x, scene.render.resolution_y
    projection = cam.calc_matrix_camera(bpy.context.evaluated_depsgraph_get(), x=w, y=h)
    model = Matrix.LocRotScale(person.head_point(), rot, Vector((person.scale,)*3))
    transform = np.asarray(projection @ cam.matrix_world.inverted() @ model)
    result = []
    for indices in person.iris_indices.values():
        clip = points[indices] @ transform[:,:3].T + transform[:,3]
        result.append(round(float(np.ptp(clip[:,0]/clip[:,3]))*w/2,2) if np.all(clip[:,3] > 0) else None)
    return result


def steer(person, side, goal, direction, normal, weight):
    """Solve the two arm links, then set the wrist independently of the elbow."""
    upper, lower, hand = (side+part for part in ("UpperArm","LowerArm","Hand"))
    rest, pos, turn = person.rest, person.places, person.turns
    a, b = rest[lower]-rest[upper], rest[hand]-rest[lower]
    inverse = person.world.inverted()
    target = pos[hand].lerp(inverse @ goal, weight)
    joint, tip = reach(pos[upper], target, a.length, b.length, pos[lower]-pos[upper])
    for bone, link, delta in ((upper,a,joint-pos[upper]),(lower,b,tip-joint)):
        turn[bone] = (turn[bone] @ link).rotation_difference(delta) @ turn[bone]
    pos[lower], pos[hand] = joint, tip
    out = b.normalized()
    palm = Vector((0,1,0)).cross(out).normalized() * (1 if side=="left" else -1)
    def axes(x,y):
        return Matrix((x, y, x.cross(y))).transposed()
    orient = (axes(direction,normal) @ axes(out,palm).transposed()).to_quaternion()
    turn[hand] = turn[hand].slerp(inverse.to_quaternion() @ orient, weight)
    person.apply()


def grip(person, side):
    size = person.shape["hand"]
    forward = (person.rest[side+"Hand"]-person.rest[side+"LowerArm"]).normalized()
    palm = Vector((0,1,0)).cross(forward).normalized() * (1 if side=="left" else -1)
    return person.point(side+"Hand", (.058*forward + .023*palm)*size)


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
        self.eyes = []
        self.door = self.notes["world"]["kind"] == "gate" and any(a["move"]=="walk" for a in shot.shot["actions"])
        if self.door:
            draw("Door jambs", [box((x,1.52,1.05),(.15,.1,2.1)) for x in (-.555,.555)] +
                 [box((0,1.52,2.1),(1.3,.12,.12))], "#ab3e35",studio.scenery)
        for name, person in studio.people.items():
            self.panels += wardrobe(person, self.notes["wardrobe"][name])
            if hasattr(person, "face"):
                for obj in person.coat_parts:
                    self.bakes[obj] = []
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
        if self.lantern and name == self.lead:
            face["left_curl"] = self.curls(f, .04, .94)
        if self.cue in ("pin", "catch"):
            first = name == self.shot.shot["visible"][0]
            if first or self.cue == "catch":
                pose["lean"] += 12*a
                pose["nod"] += 8*a
                pose["hips"] = (0,0,-.045*a)
                if self.cue == "catch":
                    # The falling partner dips first. The catcher braces after the hands meet.
                    sink = ease((f-(.63 if first else .08))/.22)
                    lift = ease((f-.76)/.24)
                    load = sink - .68*lift
                    pose["hips"] = (0, .035*load, -.045*a - (.095 if first else .225)*load)
                    pose["lean"] += (7 if first else 17)*load
                    pose["nod"] += (10 if first else -15)*load
                    pose["bend"] += (-7 if first else 12)*load
                    pose["lh" if first else "rh"] = (.74, -.32, .28 if first else .68)
                    face["right_curl" if first else "left_curl"] = self.curls(f,.47,.72)
                else:
                    pose["fwd"] += .098*ease((f-.05)/.46)*(1-ease((f-.84)/.16))
                    face["right_curl"] = self.curls(f,-.24,.87*(1-ease((f-.66)/.14)))

    @staticmethod
    def curls(f, touch, strength):
        # Wrap the index first and oppose the thumb last.
        return [[.06 + strength*ease((f-touch-delay-j*.016)/.094) for j in range(3)]
                for delay in (0,.012,.025,.038,.052)]

    def hands(self, n):
        for person in self.cast:
            for finger in getattr(person, "fingers", ()):
                finger.keyframe_insert("value", frame=n+1)
        if self.cue not in ("catch","pin"):
            return
        f = n/(self.length-1)
        a,b = self.cast
        start = a.point("rightUpperArm")
        if self.pin:
            rotation = b.world.to_quaternion() @ b.turns["chest"]
            normal = rotation @ Vector((0,1,0))
            goal = b.point("chest", b.clasp)-normal*.014
            axis = (goal-start)
            axis = (axis-normal*axis.dot(normal)).normalized()
            if axis.length < .01:
                axis = normal.orthogonal().normalized()
            weight = ease((f-.08)/.48)*(1-ease((f-.78)/.22))
            wrist = goal-(axis*.058+normal*.023)*a.scale*a.shape["hand"]
            steer(a,"right",wrist,axis,normal,weight)
            self.pin.rotation_mode = "QUATERNION"
            self.pin.rotation_quaternion = rotation
            self.pin.location = grip(a,"right")
            gap = clearance(prop_surface(self.pin), hand_surface(a,"right"), -normal, 0, .16)
            pull = .075*ease((f-.65)/.13)
            corrected = a.point("rightHand")-normal*(gap+pull)
            steer(a,"right",corrected,axis,normal,weight)
            self.pin.location = grip(a,"right")+normal*gap if f < .56 else goal
            key_transform(self.pin,n+1)
            return

        end = b.point("leftUpperArm")
        axis = (end-start).normalized()
        if axis.length < .01:
            axis = Vector((1,0,0))
        normal = Vector((0,0,1)).cross(axis).normalized()
        if normal.length < .01:
            normal = Vector((0,1,0))
        lengths = [p.scale*(p.arm+.055*p.shape["hand"]) for p in (a,b)]
        mid = start.lerp(end,lengths[0]/sum(lengths))
        slack = math.sqrt(max(0,min(lengths)**2 - max((mid-start).length,(mid-end).length)**2))
        mid += Vector((0,-.105,-.13-.09*math.sin(f*math.pi)))*min(1,slack/.27)
        weight = ease((f-.04)/.43)
        def place(gap):
            for p,side,sign in ((a,"right",1),(b,"left",-1)):
                delta = axis*(.055*p.scale*p.shape["hand"]) + normal*gap*.5
                steer(p,side,mid-sign*delta,axis*sign,normal*sign,weight)
        place(.106)
        if weight < 1:
            return
        # Sweep opposing surfaces together. Use the current finger pose rather
        # than treating wrist coincidence as contact. Recheck after solving IK.
        offset = clearance(hand_surface(a,"right"),hand_surface(b,"left"),normal,-.106,.05)
        place(.106+offset)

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
                target = target.lerp(self.cast[1].point("chest",self.cast[1].clasp),t)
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
            person = studio.people[self.lead]
            self.lantern.location = grip(person,"left")
            self.lantern.rotation_euler.y = .15*math.sin(u*6)
            hand = hand_surface(person,"left")
            self.lantern.location.z -= clearance(prop_surface(self.lantern),hand,Vector((0,0,1)),0,.16)
            key_transform(self.lantern,n+1)
            self.metrics.append(dict(frame=n+1, target="lantern", **contact(hand,prop_surface(self.lantern))))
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
            if p.coat_parts:
                local = p.world.to_quaternion().inverted() @ p.speed
                push = np.clip(np.array([.012*math.sin(n/6)-.025*local.x, .017-.035*local.y,0]),-.04,.04)
                lag = p.spring("hem",push,n/24,15)
                for obj,(points,flex) in p.coat_parts.items():
                    move_points(obj,points+flex[:,None]*lag)
            rot = p.world.to_quaternion() @ p.turns["head"]
            eye = rot.inverted() @ (cam.location - p.head_point()).normalized()
            # Ease the drawing toward the visible cheek as the nose crosses the far eye.
            raw = points_of(p.face.data)
            self.bakes[p.face].append(raw.astype("f"))
            offset = raw-p.head_centre
            if self.notes["correction"]:
                amount = ease((abs(eye.x)-.13)/.82)
                k = p.shape["skull"]
                for sign in (-1,1):
                    indices = p.eye_side == sign
                    near = sign*eye.x > 0
                    centre = raw[p.iris_indices[sign],0].mean()-p.head_centre[0]
                    widen = .045 if near else .14
                    shift = .006 if near else .009 + .011*ease((abs(eye.x)-.70)/.22)
                    offset[indices,0] += amount*(eye.x*k*shift+widen*(offset[indices,0]-centre))
                offset[p.eye_side == 0,0] += amount*eye.x*k*.006
                projected = p._lay(offset[:,[0,2]],0)
                origin = p._lay((raw-p.head_centre)[:,[0,2]],0)
                offset[:,1] += projected[:,1]-origin[:,1]
                # At grazing angles, thick drawing layers can project beyond the
                # silhouette. Seat the far layers closer to the cheek in order.
                far = p.eye_side*eye.x < 0
                lift = projected[far,1]+.0012-offset[far,1]
                offset[far,1] += .71*ease((abs(eye.x)-.65)/.30)*lift
                move_points(p.face, offset+p.head_centre)
            self.eyes.append(dict(actor=p.id,frame=n+1,iris_px=iris_widths(studio.scene,p,rot,offset)))
            for sign in (-1,1):
                for i in range(5):
                    x, z = sign*(.043+i*.0036), -.041 + i*.0008
                    path = p._lay(np.array([[x+.003*t,z+.006*t] for t in (-.5,0,.5)]), 1)
                    layer.append([p.head_point()+rot@Vector(co)*p.scale for co in path])
        if self.cue in ("catch","pin"):
            a,b = self.cast
            wrist = a.point("rightHand")
            goal = b.point("leftHand") if self.cue=="catch" else b.point("chest",b.clasp)
            metric = dict(frame=n+1, wrist_distance=round((goal-wrist).length,4))
            if self.pin:
                metric.update(target="pin", **contact(hand_surface(a,"right"),prop_surface(self.pin)))
            else:
                metric.update(target="hand", **contact(hand_surface(a,"right"),hand_surface(b,"left")))
            self.metrics.append(metric)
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
                      wings=len(self.panels), contact=self.metrics, projected=self.eyes, drawings=len(self.lines.frames))
        (folder/"checks.json").write_text(json.dumps(report,indent=2))
