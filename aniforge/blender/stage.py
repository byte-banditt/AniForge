"""The courtyard, the light, the twelve cameras and the ten effects."""

import math
import random

import bpy
import numpy as np
from mathutils import Matrix, Vector

from look import STYLE, Nodes, linear, tint, behind, glow, mesh_object, move_points, painted, set_impact, toon
from moves import FPS

STONE, STONE_LOW, WOOD = (.118, .135, .200, 1), (.095, .108, .168, 1), (.135, .058, .036, 1)


def box(centre, size, slope=0.0):
    x, y, z = np.array(size) / 2
    s = 1 - slope
    points = np.array([(-x, -y, -z), (x, -y, -z), (x, y, -z), (-x, y, -z), (-x * s, -y * s, z), (x * s, -y * s, z), (x * s, y * s, z), (-x * s, y * s, z)]) + centre
    return points, [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]


def boxes(items):
    points, faces = [], []
    for number, item in enumerate(items):
        p, f = box(*item)
        points.append(p)
        faces += [tuple(i + number * 8 for i in face) for face in f]
    return np.concatenate(points), faces


def courtyard(where):
    """A walled yard, 15 by 12 metres. The gate is in the middle of the back wall, behind the fighters."""
    def add(name, items, material):
        return mesh_object(name, *boxes(items), material, smooth=False, where=where)
    mesh_object("ground", [(-12, -11, 0), (12, -11, 0), (12, 9, 0), (-12, 9, 0)], [(0, 1, 2, 3)],
                       painted("paving", (.120, .142, .215, 1), (.100, .120, .188, 1), .55, (1.25, .85, (0, 0, .0)), light=True), smooth=False, where=where)
    wall = painted("wall", STONE, STONE_LOW, .8, (.95, .42, (math.pi / 2, 0, 0)))
    side = painted("side wall", STONE_LOW, None, .8, (.95, .42, (math.pi / 2, 0, math.pi / 2)))
    trim, wood, iron = painted("coping", (.155, .175, .250, 1)), painted("wood", WOOD, None, 2.5, (4.0, .30, (0, math.pi / 2, 0))), painted("iron", (.030, .032, .050, 1))
    lamp = glow("lamp", (1.0, .50, .16, 1), 1.7)
    add("back wall", [((-5.1, 5.2, 1.6), (7.2, .6, 3.2)), ((5.1, 5.2, 1.6), (7.2, .6, 3.2)), ((0, 5.2, 4.3), (3.2, .6, 1.2))], wall)
    add("side walls", [((-8.4, -1, 1.6), (.6, 13, 3.2)), ((8.4, -1, 1.6), (.6, 13, 3.2)), ((0, -8.6, 1.6), (17, .6, 3.2))], side)
    copings = [((-5.1, 5.15, 3.28), (7.2, .9, .20)), ((5.1, 5.15, 3.28), (7.2, .9, .20)), ((-8.35, -1, 3.28), (.9, 13, .20)), ((8.35, -1, 3.28), (.9, 13, .20))]
    copings += [((x, 5.0, 3.62), (.55, .7, .48)) for x in (-8, -6.9, -5.8, -4.7, -3.6, 3.6, 4.7, 5.8, 6.9, 8)]
    copings += [((sign * 8.35, y, 3.62), (.7, .55, .48)) for sign in (-1, 1) for y in (3.4, 2.2, 1.0, -.2, -1.4, -2.6, -3.8, -5.0)]
    add("copings", copings, trim)
    add("gate posts", [((sign * 1.95, 4.95, 2.35), (.70, 1.0, 4.7), .06) for sign in (-1, 1)] + [((0, 4.95, 4.95), (5.6, 1.3, .30)), ((0, 4.95, 5.35), (4.5, 1.0, .5), .25)], trim)
    add("gate", [((sign * .80, 5.05, 1.85), (1.60, .16, 3.7)) for sign in (-1, 1)], wood)
    add("gate iron", [((sign * .80, 4.95, z), (1.60, .06, .16)) for sign in (-1, 1) for z in (.6, 1.85, 3.1)] + [((0, 4.96, 1.85), (.05, .05, 3.7))] + [((sign * .14, 4.92, 1.7), (.07, .10, .55)) for sign in (-1, 1)], iron)
    posts = [(-3.2, 4.3), (3.2, 4.3), (-7.5, 1.6), (7.5, 1.6), (-7.5, -3.0), (7.5, -3.0)]
    add("lamp posts", [((x, y, 1.0), (.26, .26, 2.0), .25) for x, y in posts] + [((x, y, 2.52), (.52, .52, .10), .5) for x, y in posts], iron)
    add("lamps", [((x, y, 2.25), (.30, .30, .44), .1) for x, y in posts], lamp)
    far = glow("towers", (.070, .092, .165, 1))
    add("towers", [((-10, 17, 5), (3.4, 3, 10), .12), ((-10, 17, 10.8), (4.4, 4, 1.6), .7), ((8, 20, 6), (4, 3, 12), .10), ((8, 20, 13), (5.2, 4, 2.2), .75), ((15, 14, 4), (5, 3, 8), .1), ((-18, 12, 4), (5, 3, 9), .1),
                   ((-16, -4, 4), (3, 5, 9), .1), ((17, -3, 5), (3, 5, 10), .1)], far)
    sky_gradient(where)


def sky_gradient(where, horizon=(.115, .155, .255, 1), zenith=(.022, .030, .070, 1), haze=(.135, .165, .250, 1), scale=26):
    sky = bpy.data.materials.new("sky")
    sky.use_nodes = True
    sky.node_tree.nodes.clear()
    n = Nodes(sky.node_tree)
    height = n.math("DIVIDE", n.add("SeparateXYZ", n.add("NewGeometry").outputs["Position"]).outputs[2], scale)
    cloud = n.add("TexNoise", n.add("NewGeometry").outputs["Position"])
    cloud.inputs["Scale"].default_value = .085
    tone = n.mix(n.math("MINIMUM", n.math("MAXIMUM", height, 0), 1), horizon, zenith)
    tone = n.mix(n.math("MULTIPLY", n.math("GREATER_THAN", cloud.outputs[0], .53), .45), tone, haze)
    if "bounce" in STYLE:
        # Break the sky into long banks of clouds with a fine, sunlit lower edge.
        p = n.add("VectorMath", n.add("NewGeometry").outputs["Position"], (.38, .38, 1.5), operation="MULTIPLY")
        noise = n.add("TexNoise", p.outputs[0])
        noise.inputs["Scale"].default_value = .43
        noise.inputs["Detail"].default_value = 6
        band = n.math("ADD", noise.outputs[0], n.math("MULTIPLY", height, .09))
        # Nested shadow shapes and a soft penumbra on the undersides.
        shade = n.mix(n.math("GREATER_THAN", band, .586), tint(zenith, 2.2), tint(zenith, 1.2))
        cloud_base = n.mix(.32, shade, tone)
        shade = n.mix(n.math("GREATER_THAN", band, .563), cloud_base, shade)
        edge = n.math("MULTIPLY", n.math("SUBTRACT", band, .49), 20)
        tone = n.mix(edge, tone, n.mix(.42, tone, tint(horizon, 1.28)))
        bank = n.math("MULTIPLY", n.math("SUBTRACT", band, .532), 75)
        tone = n.mix(bank, tone, shade)
    n.tree.links.new(n.add("Emission", tone).outputs[0], n.add("OutputMaterial").inputs[0])
    angle = np.linspace(0, 2 * np.pi, 33)[:-1]
    ring = [(math.cos(a) * 34, math.sin(a) * 34, z) for z in (-2, 26) for a in angle] + [(0, 0, 34)]
    sky_dome = mesh_object("sky", ring, [(i, (i + 1) % 32, (i + 1) % 32 + 32, i + 32) for i in range(32)] + [(i + 32, (i + 1) % 32 + 32, 64) for i in range(32)], sky, where=where)
    sky_dome.visible_shadow = False


def viaduct(where, x, y, z, width, height, colour):
    """Railings and suspended utility lines on the near side of a city view."""
    from people import ball, join, tube
    metal, trim, lamps, signals = [], [], [], []
    length = max(4, width)
    start = x - length / 2
    h = max(3.5, height)
    for level, thick in ((.06, .12), (.26, .035), (.87, .024), (1.02, .06)):
        metal.append(box((x, y, z + level), (length, .07, thick)))
    trim.append(box((x, y - .032, z + 1.05), (length, .014, .011)))
    for i in range(round(length / .16) + 1):
        xx = start + i * .16
        metal.append(box((xx, y, z + .52), (.046 if i % 9 == 0 else .014, .04, .98)))
    # Place the camera between poles. Each conductor hangs lower than its supports.
    poles = [x + d * length for d in (-.6, -.179, .154, .6)]
    for index, xx in enumerate(poles):
        depth = y + .38
        top = z + h * (.9 if index % 2 else 1)
        metal.append(tube([(xx, depth, z), (xx, depth, top)], [.102, .065], 12))
        for dz in (.18, .65, 1.22):
            metal.append(box((xx, depth, top - dz), (1.65, .065, .06)))
            for side in (-1, 1):
                for offset in (.36, .71):
                    metal.append(box((xx + side * offset, depth, top - dz + .08), (.044, .06, .16)))
                metal.append(tube([(xx, depth, top - dz - .4), (xx + .65 * side, depth, top - dz)], [.018]*2, 5))
        for side in (-1, 1):
            metal.append(box((xx + side * .165, depth, top - 1.71), (.22, .24, .51)))
            for j in range(5):
                trim.append(box((xx + side*.165, depth-.123, top-1.55-.045*j), (.18, .02, .013)))
        metal.append(box((xx, depth, z+1.4), (.25, .25, .55)))
        signals.append(ball((xx, depth-.133, z+1.58), (.061, .02, .061)))
        direction = 1 if index % 2 else -1
        lamp = xx + direction * .72
        metal.append(tube([(xx, depth, z+2), (lamp, depth, z+2.58)], [.036, .023], 6))
        metal.append(box((lamp, depth, z+2.59), (.47, .18, .078)))
        lamps.append(box((lamp, depth, z+2.54), (.39, .125, .036)))
        if index:
            previous = poles[index-1]
            for j, offset in enumerate((.13, .26, .68, .72, 1.10, 1.24, 1.33, 1.63)):
                path = []
                for t in np.linspace(0, 1, 24):
                    sag = (1 - (2*t - 1)**2) * (.26 + .09 * (j % 4))
                    path.append((previous + t * (xx-previous), depth + .035*j,
                                 old_top * (1-t) + top*t - offset - sag))
                metal.append(tube(path, [.009 if j % 3 else .017]*24, 5))
        old_top = top
    for group, material in ((metal, toon("Viaduct steel", colour)), (trim, toon("Rail edge", tint(colour, 3))),
                            (lamps, glow("Streetlights", linear("#ffd094"), 6)),
                            (signals, glow("Signal", linear("#ff3e36"), 4))):
        mesh_object("Viaduct", *join(group), material, smooth=False, where=where)


def platform(where, x, y, width, colour):
    """A commuter train, glazed waiting area and overhead catenary in separate depth planes."""
    from people import join, tube
    steel, glass = linear("#263347"), linear("#50748a")
    cream, warm = linear("#e1d9b8"), linear("#ffce77")
    detailed = "bounce" in STYLE
    if detailed:
        steel, glass, cream = linear("#10182d"), linear("#234363"), linear("#73859a")
    groups = {tone: [] for tone in (steel, glass, cream, warm, colour)}
    if detailed:
        blue, amber, red = linear("#7bc8eb"), linear("#e48b46"), linear("#ed4247")
        groups.update({blue: [], amber: [], red: []})
    def beam(tone, centre, size):
        groups[tone].append(box(centre, size))
    width = max(4, width)
    beam(steel, (x, y, 1.26), (width, 1.5, 2.46))
    for z, h, tone in ((.40, .50, colour), (.73, .12, warm), (.93, .27, cream), (2.19, .22, cream), (2.39, .16, colour)):
        beam(tone, (x, y - .77, z), (width, .09, h))
    for i in range(int(width / 1.22)):
        centre = x - width / 2 + i * 1.22 + .61
        if detailed:
            for z in (.24, .32, .39, .47, 2.09, 2.36):
                beam(steel, (centre, y-.838, z), (1.22, .015, .012))
            beam(steel, (centre-.59, y-.848, 1.36), (.018, .033, 2.15))
            beam(cream, (centre, y, 2.51), (.92, 1.25, .12))
            for sign in (-1, 1):
                beam(steel, (centre + sign*.34, y-.64, 2.50), (.029, .03, .17))
            if i % 4 != 1:
                # Interior mullions, straps and reflected streaks on the exterior pane.
                beam(steel, (centre, y-.84, 1.48), (.025, .02, .72))
                beam(steel, (centre, y-.85, 1.30), (1.04, .02, .14))
                for j in range(5):
                    xx = centre + (j-2)*.196
                    beam(amber if (i+j)%4 else blue, (xx, y-.86, 1.25), (.145, .02, .018))
                    beam(cream, (xx, y-.86, 1.737), (.012, .012, .136))
                    beam(cream, (xx, y-.86, 1.68), (.078, .012, .014))
                for offset in (-.32, .22):
                    for dx in (0, .054):
                        groups[cream].append(tube([(centre+offset+dx, y-.87, 1.41),
                                                  (centre+offset+dx+.13, y-.87, 1.75)], [.006, .012], 4))
            else:
                beam(warm, (centre, y-.93, 2.25), (.37, .023, .055))
                beam(red, (centre+.28, y-.93, 2.25), (.052, .023, .055))
        if i % 4 == 1:
            for sign in (-1, 1):
                door = centre + sign * .264
                beam(steel, (door, y - .83, 1.33), (.52, .07, 2.12))
                beam(cream, (door, y - .88, 1.33), (.475, .04, 2.07))
                beam(glass, (door, y - .91, 1.57), (.37, .04, .77))
                beam(colour, (door, y - .91, .72), (.48, .03, .15))
        else:
            beam(glass, (centre, y - .80, 1.57), (1.08, .04, .86))
            beam(steel, (centre, y - .83, 1.8), (1.1, .03, .038))
            beam(cream, (centre, y - .82, 1.95), (1.04, .03, .022))
            for sign in (-1, 1):
                beam(warm, (centre + .29 * sign, y - .84, 1.9), (.38, .02, .023))
    for z in (3.2, 3.5, 4.2):
        path = [(x + t * width / 2, y - 1.1, z + .34 * t * t) for t in np.linspace(-1, 1, 30)]
        groups[steel].append(tube(path, [.012] * len(path), 5))
    for x0 in np.arange(x - width / 2, x + width / 2, 4.3):
        beam(steel, (x0, y - 1.25, 2.4), (.09, .10, 4.8))
        beam(steel, (x0, y - 1.25, 3.86), (1.4, .10, .07))
        for sign in (-1, 1):
            beam(steel, (x0 + .63 * sign, y - 1.25, 3.6), (.032, .05, .57))
    for offset, width_mark in ((1.65, .07), (1.98, .22)):
        beam(warm, (x, y - offset, .005), (width, width_mark, .007))
    for n in range(int(width / .25)):
        beam(steel, (x - width / 2 + .25 * n, y - 1.98, .011), (.016, .22, .006))
    for tone, shapes in groups.items():
        if shapes:
            if detailed and tone in (blue, amber, red, warm):
                material = glow("Platform lights", tone, 3.4 if tone == warm else 1.9)
            elif detailed:
                material = painted("Platform", tone, scale=2.2, far=68, light=True)
            else:
                material = glow("Platform lights", tone, 1.6) if tone == warm else toon("Platform", tone)
            mesh_object("Platform", *join(shapes), material, smooth=False, where=where)


def location(where, plan, wet=False):
    """Build a set from rows in world space. Batch meshes by layer so detail costs few draw calls."""
    from people import ball, join, tube

    sky, horizon, ground = (linear(plan[k]) for k in ("sky", "horizon", "ground"))
    sky_gradient(where, horizon, sky, tint(horizon, .88), 8)
    surface = plan["surface"]
    tile = {"wood": (3, .19), "metal": (1.75, 1.2), "stone": (1.12, .68)}.get(surface)
    floor = painted(surface, ground, scale={"grass": 4, "water": 1.6, "sand": .45, "snow": .25}.get(surface, 1),
                    brick=(*tile, (0, 0, 0)) if tile else None, light=True, far=55, wet=wet)
    mesh_object("ground", [(-32, -25, 0), (32, -25, 0), (32, 32, 0), (-32, 32, 0)], [(0, 1, 2, 3)], floor, where=where)
    rng = random.Random(plan["name"])
    skyline = any(layer["kind"] in ("sun", "moon") for layer in plan["layers"])
    for layer in plan["layers"]:
        kind, colour = layer["kind"], linear(layer["colour"])
        main, dark, lights = [], [], []
        count = layer["count"]
        for i in range(count):
            x = layer["x"] + (i / (count - 1) - .5) * layer["span"] if count > 1 else layer["x"]
            y, z, w, h = (layer[k] for k in ("depth", "base", "width", "height"))
            # Keep the centre of elevated details inside the camera frustum. Root trees and buildings.
            if kind == "viaduct":
                viaduct(where, x, y, z, w, h, colour)
                continue
            if kind == "platform":
                platform(where, x, y, w, colour)
                continue
            if kind == "sailboat" and abs(x) < .6 * w:
                x = -.11 * (y + 4) if x < 0 else .11 * (y + 4)
            if kind in ("sun", "moon", "cloud", "stars", "sign", "lantern"):
                z = max(.1, min(z, 1.1 + .15 * (y + 4) - h / 2))
            elif kind not in ("beam", "wall", "profile"):
                z = min(0, z)
            if kind in ("peak", "tower", "tree", "pine", "bamboo", "crystal", "rock") and count > 1:
                h *= rng.uniform(.68, 1.18)
                y += rng.uniform(-.35, .35)
            d = min(w * .55, 2, (y - 3) * 1.5)
            if kind in ("sun", "moon"):
                if abs(x) < .5 * w:
                    x = -.135 * (y + 4)
                z = min(z, .95 + (y + 4) * .091 - h / 2)
                lights.append(ball((x, y, z + h / 2), (w / 2, .04, h / 2), 48, 32))
            elif kind == "stars":
                for _ in range(18):
                    lights.append(ball((x + rng.uniform(-w, w) / 2, y, z + rng.random() * h), (.025, .02, .025), 5, 4))
            elif kind in ("rock", "cloud", "tree", "pine", "bamboo"):
                if kind in ("tree", "pine", "bamboo"):
                    radius = min(.085, w * .06)
                    dark.append(tube([(x, y, z), (x, y, z + h)], [radius, .52 * radius], 7))
                if kind == "bamboo":
                    for j in range(1, 10):
                        level = z + h * j / 10
                        main.append(box((x, y, level), (radius * 2, radius * 2, .036)))
                        if j < 2:
                            continue
                        side = rng.choice((-1, 1))
                        end = (x + side * w * .32, y, level + .21)
                        dark.append(tube([(x, y, level), end], [.014, .005], 5))
                        for k in range(5):
                            dx = side * w * rng.uniform(.08, .32)
                            main.append(tube([end, (end[0] + dx / 2, y, end[2] + .16 - k * .05),
                                              (end[0] + dx, y, end[2] + .18 - k * .12)], [.008, .046, .002], 4))
                elif kind == "pine":
                    for j in range(4):
                        main.append(tube([(x, y, z + h * (.18 + j * .14)), (x, y, z + h * (.58 + j * .14))],
                                         [w * (.5 - j * .08), .005], 9))
                else:
                    ratio = .45 if kind == "tree" else 1
                    for j in range(7):
                        offset = (j - 3) / 8
                        main.append(ball((x + w * offset, y + rng.uniform(-.15, .15), z + h * (1 - ratio * (.42 + abs(offset)))),
                                         (w * .21, d / 2, h * ratio * rng.uniform(.24, .46)), 9, 6))
            elif kind == "profile" or (kind == "peak" and len(layer.get("profile", [])) >= 2):
                widths = layer["profile"]
                points = [(x, y, z + h * t) for t in np.linspace(0, 1, len(widths))]
                main.append(tube(points, [(w * .5 * v, d * v) for v in widths], 12))
            elif kind == "sailboat":
                h = min(h, 1.1 + (y + 4) * .12)
                dark.append(box((x, y, h * .09), (w * .65, d * .42, h * .18), -.5))
                dark.append(box((x, y, h * .55), (.035, .035, h * .9)))
                for side in (-1, 1):
                    peak = h * (.95 if side < 0 else .78)
                    sail = np.array([(x + side * w * .035, y, peak), (x + side * w * .045, y, h * .23),
                                     (x + side * w * .43, y, h * .23)])
                    (main if side < 0 else lights).append((sail, [(0, 1, 2)]))
            elif kind == "lighthouse":
                h = min(h, 1 + (y + 4) * .14)
                for j in range(5):
                    levels = (j, j + 1)
                    (dark if j % 2 else main).append(tube([(x, y, h * .16 * k) for k in levels],
                                                          [w * (.4 - .037 * k) for k in levels], 12))
                dark.append(tube([(x, y, h * .78), (x, y, h * .82)], [w * .34] * 2, 12))
                lights.append(tube([(x, y, h * .82), (x, y, h * .92)], [w * .2] * 2, 12))
                dark.append(tube([(x, y, h * .92), (x, y, h)], [w * .32, .01], 12))
            elif kind == "crystal":
                # Show the tips and split each cluster into slanting facets even on a pale set.
                h = min(h, (1.05 + (y + 4) * .14) * rng.uniform(.75, 1.12))
                for side in (0, -1, 1):
                    width = w * (.36 if not side else .19)
                    height = h if not side else h * rng.uniform(.32, .71)
                    lean = w * (side * .38 + rng.uniform(-.17, .17))
                    cx, cy = x + side * w * .22, y - abs(side) * d * .54
                    profile = layer.get("profile", [])
                    if side or len(profile) < 2:
                        profile = [1, .92, .79, .01]
                    points, faces = tube([(cx + lean * t, cy, z + height * t) for t in np.linspace(0, 1, len(profile))],
                                         [width * v for v in profile], 6)
                    for index, face in enumerate(faces):
                        group = (dark, main, main, dark, main, lights)[index % 6]
                        group.append((points[list(face)], [tuple(range(len(face)))]))
            elif kind == "peak":
                shift = rng.uniform(-.22, .22) * w
                main.append(tube([(x, y, z), (x, y, z + h * .23),
                                  (x + shift, y, z + h)], [(w * .6, d), (w * .44, d * .75), .018], 7))
            elif kind in ("house", "pagoda", "tower"):
                if skyline and kind == "tower":
                    h = min(h, .85 + (y + 4) * rng.uniform(.045, .115))
                if kind != "tower":
                    h = min(h, 1.3 + (y + 4) * .115)
                if kind == "tower" and count > 1:
                    for side in (-1, 1):
                        hh = h * rng.uniform(.45, .92)
                        xx = x + side * .6 * w
                        dark.append(box((xx, y + .7, hh / 2), (w * .64, d, hh)))
                        for floor_no in range(1, 13):
                            if rng.random() > .4:
                                lights.append(box((xx, y + .68 - d / 2, floor_no * hh / 13), (.42 * w, .03, .025)))
                if kind == "tower" and "bounce" in STYLE:
                    main.append(box((x + .11*w, y, z+h+.12), (.39*w, d*.52, .24)))
                    dark.append(box((x-.20*w, y, z+h+.21), (.024, .024, .53)))
                    lights.append(box((x-.20*w, y, z+h+.46), (.052, .052, .045)))
                    for level in np.arange(z + .35, z + h, .54):
                        dark.append(box((x, y-d/2-.018, level), (w*.81, .045, .044)))
                tiers = 4 if kind == "pagoda" else 1
                for j in range(tiers):
                    level, step, width = z + j * h / tiers, h / tiers, w * (1 - j * .14)
                    main.append(box((x, y, level + step / 2), (width * .78, d, step)))
                    if kind != "tower":
                        dark.append(box((x, y, level + step * .88), (width * 1.17, d * 1.3, step * .34), .72))
                    rows = 1 if kind != "tower" else min(24, max(3, int(h * 3)))
                    if kind == "tower" and "bounce" in STYLE:
                        # Some buildings have narrow offices and others have horizontal ribbon windows.
                        bays = rng.choice((4, 7, 10))
                        density = rng.uniform(.24, .69)
                        for r in range(rows):
                            at = level + (r + .48) * step / rows
                            for col in range(bays):
                                if rng.random() < density:
                                    xx = x + (col + .5 - bays/2) * width * .72 / bays
                                    lights.append(box((xx, y-d/2-.012, at),
                                                      (width * .49 / bays, .028, step * rng.uniform(.18, .42) / rows)))
                        for col in range(1, bays):
                            dark.append(box((x + (col/bays - .5)*width*.72, y-d/2-.016, level + step/2),
                                            (.016, .04, step)))
                        continue
                    for r in range(rows):
                        for col in range(5):
                            if kind != "tower" or rng.random() > .38:
                                lights.append(box((x + (col - 2) * width * .14, y - d / 2 - .01, level + (r + .48) * step / rows),
                                                  (width * .072, .025, step * .34 / rows)))
            elif kind == "arch":
                for side in (-1, 1):
                    main.append(box((x + side * w * .4, y, z + h / 2), (w * .1, d * .4, h)))
                dark.append(box((x, y, z + h), (w * 1.12, d * .7, h * .1), .14))
                main.append(box((x, y, z + h * .81), (w, d * .35, h * .055)))
            elif kind == "water":
                # A broad water layer stretches from the back of the acting area to the horizon.
                near, far = (3.5, 32) if w >= 12 else (y - min(h, y) / 2, y + min(h, y) / 2)
                main.append(box((x, (near + far) / 2, .004), (w, far - near, .006)))
                for _ in range(64):
                    lights.append(box((x + rng.uniform(-.46, .46) * w, rng.uniform(near, far), .01),
                                      (w * rng.uniform(.01, .07), .062, .004)))
            elif kind == "beam" and count > 1 and z == 0 and h <= 1:
                main.append(box((x, y, h / 2), (w, d, h)))
                if i == 0 and layer["span"] > 0:
                    main.append(box((layer["x"], y, h), (layer["span"] + w, d, .06)))
            elif kind == "lantern":
                lights.append(ball((x, y, z + h / 2), (w / 2, d / 2, h / 2)))
                for level in (z, z + h):
                    dark.append(box((x, y, level), (.86 * w, d, .12 * h)))
            elif kind == "sign":
                dark.append(box((x, y, z + h / 2), (w, .1, h)))
                for k in range(7):
                    lights.append(box((x + (k - 3) * .128 * w, y - .06, z + h / 2), (.07 * w, .04, h * rng.uniform(.2, .8))))
            else:  # beam, wall or column
                main.append(box((x, y, z + h / 2), (w, d, h)))
        # Fog inherits the actual horizon. Faceted highlights give depth without extra lamps.
        fog = min(.54, layer["depth"] / 45)
        base = tuple(c * (1 - fog) + b * fog for c, b in zip(colour, horizon))
        if kind in ("house", "tower"):
            base = tint(base, .16)
        lit = (1, .72, .26, 1) if kind == "house" else colour
        if kind == "tower" and "bounce" in STYLE:
            lit = (.88, .60, .30, 1) if layer["depth"] < 14 else (.31, .69, .93, 1)
            base = tuple(c * .68 + tint(horizon, .35)[i] * fog for i,c in enumerate(base[:3])) + (1.,)
        if kind == "lighthouse":
            base = tuple(.72 + .28 * c for c in colour)
            lit = (1, .8, .24, 1)
        if kind == "water":
            base, lit = colour, (.7, .9, 1, 1)
        if kind == "crystal":
            base = tint(base, .3)
        if kind in ("sun", "moon"):
            lit = tuple(.58 * v + .42 for v in colour)
        shadow = (.55, .032, .024, 1) if kind == "lighthouse" else tint(base, .38)
        for group, tone in ((main, base), (dark, shadow), (lights, lit)):
            if group:
                if "bounce" in STYLE and kind in ("tower", "peak", "tree", "rock") and group is not lights:
                    mat = painted(kind, tone, scale=1.5, far=46, light=True)
                elif kind == "water" and group is main:
                    mat = painted(kind, tone, scale=.85, glow=.92)
                else:
                    mat = glow(kind, tone, 1.35) if group is lights else toon(kind, tone)
                obj = mesh_object(kind, *join(group), mat, smooth=False, where=where)
                obj.visible_shadow = False


# --- cameras ---

def camera_plan(kind, people, focus, length, moment, directed=False):
    """Returns look(t) -> (camera position, point it looks at, field of view in degrees). t is 0 to `length`.

    people: {id: object with place, ahead, size, and the smooth tracks still(t), head(t) and root(t)}.
    The camera stays on one side of the fight, so left stays left.
    moment: when something happens (the line starts, a hit lands), for the snap zoom.
    """
    who = people[focus[0]]
    other = people[focus[1]] if len(focus) > 1 else next((p for name, p in people.items() if name != focus[0]), None)
    beside, size = Vector((0, -1, 0)), who.size
    room = max(getattr(p, "room", 0) for p in people.values())  # above 0 for everything larger than a person

    def front(t, far, turn, height, fov, drop, follow=False):
        """Three quarters from the front, `far` metres from the face."""
        at = who.head(t) if follow else who.still(t)
        way = who.ahead * math.cos(math.radians(turn)) + beside * math.sin(math.radians(turn))
        if directed and abs(who.ahead.y) > .01:
            way = (who.ahead * .52 + beside * .48).normalized()
        return at + way * far * size + Vector((0, 0, height)), at - Vector((0, 0, drop)), fov

    more = room

    def wide(t, height, aim, room):
        """Everybody from head to foot, also when somebody walks in or flies away."""
        across = [p.root(t).x for p in people.values()]
        middle, broad = (min(across) + max(across)) / 2, max(across) - min(across)
        if directed:
            height, aim = 1.65, 1.05
        if len(people) > 2 or any(p.place.y for p in people.values()):
            near = min(p.root(t).y for p in people.values())
            far = max(6.6, (broad + 1.6) * 1.45)
            return Vector((middle, near - far, 1.75)), Vector((middle, near, 1.02)), 40
        away = min(7.6, max(6.45 if directed else 3.6, (broad + room) * 1.42))
        return Vector((middle, -min(9.5, away + 1.5 * more), height + .25 * more)), Vector((middle, 0, aim + .30 * more)), 40 + min(14, 5 * more)

    f = lambda t: t / length
    if kind == "wide_two":
        return lambda t: wide(t, 1.30, .98, 1.75 - .15 * f(t))
    if kind == "close_up":
        return lambda t: front(t, 1.28 if directed else 1.05, 30, .02, 32, .03)
    if kind == "over_shoulder" and other:
        def shoulder(t):
            a, b = who.still(t), other.still(t)
            return b + (b - a).normalized() * .95 + beside * .52 + Vector((0, 0, .10)), a - Vector((0, 0, .18)) + beside * .10, 36
        return shoulder
    if kind == "low_angle":
        def low(t):
            at, target, fov = front(t, 1.75, 36, 0, 46, .16)
            return Vector((at.x, at.y, .55 + .05 * f(t))), target, fov
        return low
    if kind == "low_side_track":
        def track(t):
            gap = min(3.2, max(.9, abs(who.root(t).x - other.root(t).x))) if other else .6
            x = who.root(t).x + who.ahead.x * gap / 2
            return Vector((x - .40 * who.ahead.x, -min(9.0, 2.25 + gap * .88 + 1.35 * more), .48 + .12 * more)), Vector((x, 0, 1.02 + .26 * more)), 44 + min(12, 4 * more)
        return track
    if kind == "push_in_slow":
        return lambda t: front(t, 1.55 - .55 * f(t), 32, .02, 36, .09 - .04 * f(t))
    if kind == "push_in_gentle":
        return lambda t: front(t, 1.55 - .16 * f(t), 32, .02, 36, .09 - .02 * f(t))
    if kind == "pull_back_slow" and directed and len(people) > 1 and len(focus) > 1:
        def retreat(t):
            at, target, angle = wide(t, 1.5, 1.12, 1.45)
            ease = f(t) ** 2 * (3 - 2 * f(t))
            return target.lerp(at, .56 + .49 * ease), target + Vector((0, 0, .28 * (1 - ease))), angle
        return retreat
    if kind == "pull_back_slow":
        return lambda t: front(t, 1.35 + .75 * f(t), 34, .06 + .10 * f(t), 38, .06 + .16 * f(t), follow=True)
    if kind == "snap_zoom":
        def snap(t):
            go = min(1, max(0, (t - moment) * FPS / 4))
            go = go * go * (3 - 2 * go) + .08 * math.sin(math.pi * min(1, max(0, (t - moment) * FPS / 5 - .8)))
            return front(t, 2.3, 32, -.10, 50 - 27 * go - .6 * max(0, t - moment), .16 - .13 * go)
        return snap
    if kind == "drift_slight":
        return lambda t: front(t, 1.6, 28 + 7 * f(t), .02, 36, .08)
    if kind == "orbit":
        def around(t):
            both = other and len(focus) > 1
            at = (who.still(t) + other.still(t)) / 2 if both else who.still(t)
            a, far = math.radians(-115 + 50 * f(t)), (4.4 if both else 2.4) + 1.4 * more
            return Vector((at.x + math.cos(a) * far, at.y + math.sin(a) * far, at.z * .9)), Vector((at.x, at.y, at.z * .72)), 40
        return around
    if len(focus) > 1:  # "fixed" on both
        return lambda t: wide(t, 1.4, 1.05, 1.1)
    return lambda t: front(t, 1.6, 32, .02, 36, .10)


def shake(t, starts, strength, seed):
    """A jolt that fades. Slow noise, so it reads as a shaken camera and not as flicker."""
    x = y = 0.0
    for start in starts:
        age = t - start
        if age >= 0:
            power = strength * math.exp(-age * 4.5)
            x += power * math.sin(age * 61 + seed % 7)
            y += power * math.sin(age * 73 + seed % 5 + 1.3)
    return x, y


# --- effects ---

class Effects:
    """All effects of one shot. `hits` are (film time, world point), in order. Without a hit, effects start at `spot` at once.
    `glowing` is the character that gets the aura."""

    def __init__(self, shot, where, hits, spot, glowing, camera):
        self.names, self.hits, self.length, self.seed = set(shot["effects"]), hits or [(0.0, spot)], shot["frames"] / FPS, shot["seed"]
        self.struck, self.random = bool(hits), random.Random(self.seed)
        white = glow("white", (.86, .92, 1, 1))
        if self.names & {"rain", "rain_slow"}:
            r = self.random
            self.drops = np.array([(r.uniform(-8, 8), r.uniform(-7.5, 5), r.uniform(0, 7), r.uniform(.22, .42), r.uniform(8.5, 11)) for _ in range(1500)])
            n = len(self.drops)
            self.rain = mesh_object("rain", np.zeros((n * 3, 3)), [(i * 3, i * 3 + 1, i * 3 + 2) for i in range(n)], glow("rain", (.42, .52, .74, 1)), smooth=False, where=where)
            self.splashes = np.array([(r.uniform(-7, 7), r.uniform(-6.5, 4.6), r.uniform(0, 1)) for _ in range(170)])
            m, k = len(self.splashes), 10
            self.rings = mesh_object("splashes", np.zeros((m * k * 2, 3)), [(b + i, b + (i + 1) % k, b + k + (i + 1) % k, b + k + i) for b in range(0, m * k * 2, k * 2) for i in range(k)],
                                     glow("splash", (.30, .38, .56, 1)), smooth=False, where=where)
        if "speed_lines" in self.names or STYLE.get("name") == "impact" and self.struck:
            self.streaks = mesh_object("speed lines", np.zeros((60 * 3, 3)), [(i * 3, i * 3 + 1, i * 3 + 2) for i in range(60)], white, smooth=False, where=where)
        if STYLE.get("name") == "impact" and self.struck:
            self.burst = mesh_object("contact sparks", np.zeros((96, 3)),
                                     [(i, i+1, i+2) for i in range(0, 96, 3)],
                                     glow("hot edge", (1., .53, .17, 1), 4), smooth=False, where=where)
        if "impact_frame" in self.names:
            self.dome = mesh_object("impact", [(-1, -1, -30), (1, -1, -30), (1, 1, -30), (-1, 1, -30)], [(0, 1, 2, 3)], glow("impact", (1, 1, 1, 1)), smooth=False, where=where)
            self.rays = mesh_object("impact rays", np.zeros((40 * 3, 3)), [(i * 3, i * 3 + 1, i * 3 + 2) for i in range(40)], glow("impact ray", (0, 0, 0, 1)), smooth=False, where=where)
        if "shock_ring" in self.names:
            k = 48
            self.ring = mesh_object("shock ring", np.zeros((k * 2, 3)), [(i, (i + 1) % k, k + (i + 1) % k, k + i) for i in range(k)], white, smooth=False, where=where)
        if "dust" in self.names:
            r = self.random
            self.puffs = [(r.uniform(0, 2 * math.pi), r.uniform(.20, 1.0), r.uniform(.18, .42), r.uniform(0, .10)) for _ in range(16)]
            unit = [(math.cos(a) * math.cos(b), math.sin(a) * math.cos(b), math.sin(b)) for b in np.linspace(-1.5, 1.5, 7) for a in np.linspace(0, 2 * np.pi, 12, endpoint=False)]
            self.unit = np.array(unit)
            faces = [(o + j * 12 + i, o + j * 12 + (i + 1) % 12, o + (j + 1) * 12 + (i + 1) % 12, o + (j + 1) * 12 + i) for o in range(0, 16 * 84, 84) for j in range(6) for i in range(12)]
            self.dust = mesh_object("dust", np.zeros((16 * 84, 3)), faces, toon("dust", (.20, .225, .32, 1), (.70, .72, .84, 1), rim=0), where=where)
        if "energy_glow" in self.names:
            self.rising = bpy.data.objects.new("rising", None)
            where.objects.link(self.rising)
            flames = bpy.data.textures.get("flames") or bpy.data.textures.new("flames", "CLOUDS")
            flames.noise_scale = .16
            self.shells = [shell for name, colour, strength, thick, back in (("aura far", (.95, .26, .04, 1), 1.0, .080, 1.42), ("aura near", (1, .74, .26, 1), 1.2, .038, 1.30))
                           for shell in glowing.aura(glow(name, colour, strength), thick, flames, self.rising, behind(camera, back), where)]
            self.sparks = mesh_object("sparks", np.zeros((36 * 4, 3)), [(i * 4, i * 4 + 1, i * 4 + 2, i * 4 + 3) for i in range(36)], glow("spark", (1, .82, .42, 1), 1.4), smooth=False, where=where)
            self.lamp = bpy.data.objects.new("aura light", bpy.data.lights.new("aura light", "POINT"))
            self.lamp.data.energy, self.lamp.data.use_shadow = 60, False
            where.objects.link(self.lamp)
        for thing in where.objects:
            thing.visible_shadow = thing.name.startswith("dust")

    def fall(self, t):
        """How far the rain has fallen. In `rain_slow` it slows almost to a stop."""
        if "rain_slow" not in self.names:
            return t
        return t - .86 * t * t / (2 * self.length)

    def show(self, t, camera, glowing=None, blow=0.0):
        """camera: its world matrix and field of view. glowing: (world middle, height) of the character with the aura."""
        view, fov, wide = camera
        right, up, back = (view.to_3x3().col[i].normalized() for i in range(3))
        eye = view.translation
        step = int(t * FPS) // 2
        flick = random.Random(self.seed * 1000 + step)
        half = math.tan(math.radians(fov) / 2)
        start, spot = next((hit for hit in reversed(self.hits) if hit[0] <= t + 1e-6), self.hits[0])
        since = t - start  # seconds since the latest hit, negative before the first one
        impact = "impact_frame" in self.names and self.struck and -1e-6 <= since < 1.5 / FPS

        def on_glass(points, far=.5):
            """Points on the camera's picture: x and y from -1 to 1."""
            return [eye - back * far + right * (x * half * far) + up * (y * half * far / wide) for x, y in points]

        if hasattr(self, "rain"):
            d, down = self.drops, self.fall(t)
            z = 7 - (7 - d[:, 2] + d[:, 4] * down) % 7
            slow = 1 if "rain_slow" not in self.names else max(.18, 1 - .86 * t / self.length)
            way = np.array((.10, .03, 1.0))
            low = np.stack([d[:, 0], d[:, 1], z], 1)
            low[:, 0] += .10 * z
            near = np.linalg.norm(low - np.array(eye), axis=1)
            thin = .0022 + near[:, None] * half * .0009
            if "bounce" in STYLE:
                thin *= (.22 + .29 * (d[:, 3:4] - .22) / .20)
            thin[near < 1.1] = 0
            across = np.array(right) * thin
            high = low + way * (d[:, 3] * slow)[:, None]
            move_points(self.rain, np.stack([low - across, low + across, high], 1))
            age = (self.splashes[:, 2] + down * 2.6) % 1
            turn = np.linspace(0, 2 * np.pi, 10, endpoint=False)
            unit = np.stack([np.cos(turn), np.sin(turn), np.zeros(10)], 1)
            cycle = np.floor(self.splashes[:, 2] + down * 2.6)
            place = np.stack([(self.splashes[:, 0] + cycle * 3.7 + 7) % 14 - 7, (self.splashes[:, 1] + cycle * 2.3 + 6.5) % 11 - 6.5, np.full(len(age), .006)], 1)
            outer, inner = .02 + .10 * age, np.maximum(0, .02 + .10 * age - .012 * (1 - age))
            move_points(self.rings, np.concatenate([place[:, None] + unit * outer[:, None, None], place[:, None] + unit * inner[:, None, None]], 1))
        if hasattr(self, "streaks"):
            points = []
            far = .5
            if STYLE.get("name") == "impact":
                centre = view.inverted() @ spot
                cx, cy = centre.x / max(.01, -centre.z) / half, centre.y / max(.01, -centre.z) / half * wide
                far = max(.5, -.68 * centre.z)
                for i in range(60):
                    a = math.tau * (i + flick.random()) / 60
                    w, r = flick.uniform(.001, .008), flick.uniform(.38, 1.04)
                    points.extend([(cx + math.cos(a + j) * d, cy + math.sin(a + j) * d * wide)
                                   for j, d in ((-w, 2), (w, 2), (0, r))])
            else:
                for _ in range(60):
                    y = flick.choice((-1, 1)) * (1 - flick.random() ** 1.8 * .62)
                    x, size, thick = flick.uniform(-1.4, .9), flick.uniform(.35, 1.1), flick.uniform(.002, .008)
                    points += [(x, y - thick), (x, y + thick), (x + size * (1 if step % 2 else -1) * blow, y)]
            move_points(self.streaks, on_glass(points, far) if blow else np.zeros((180, 3)))
        if hasattr(self, "burst"):
            # Narrow, foreshortened fragments spread from the hand or foot in world space.
            age = since * FPS / 7
            self.burst.hide_render = impact or not 0 <= age < 1
            if not self.burst.hide_render:
                points = []
                rng = random.Random(self.seed)
                for i in range(32):
                    angle = (i + rng.random()) * math.tau / 32
                    axis = right * math.cos(angle) + up * math.sin(angle) * .71
                    normal = back.cross(axis).normalized()
                    start = spot + back * .12 + axis * (.015 + age * rng.uniform(.31, .92))
                    radius = rng.uniform(.004, .023) * (1 - age)
                    tip = start + axis * rng.uniform(.085, .54) * (1 - age)
                    points.extend((start - normal * radius, start + normal * radius, tip))
                move_points(self.burst, points)
        if hasattr(self, "dome"):
            dark = impact and since > .5 / FPS  # the second frame is the first one with black and white swapped
            set_impact(impact, invert=dark)
            for thing, shade in ((self.dome, 0 if dark else 1), (self.rays, 1 if dark else 0)):
                thing.hide_render = not impact
                node = next(n for n in thing.data.materials[0].node_tree.nodes if n.type == "EMISSION")
                node.inputs[0].default_value = (shade, shade, shade, 1)
            if impact:
                far = 26
                move_points(self.dome, on_glass([(-2, -2), (2, -2), (2, 2), (-2, 2)], far))
                centre = view.inverted() @ spot
                cx, cy = centre.x / -centre.z / half, centre.y / -centre.z / half * wide
                points = []
                for i in range(40):
                    a, w = 2 * math.pi * (i + flick.random() * .8) / 40, flick.uniform(.008, .035)
                    inner = flick.uniform(.55, 1.1)
                    points += [(cx + math.cos(a) * inner, cy + math.sin(a) * inner * wide), (cx + math.cos(a - w) * 4, cy + math.sin(a - w) * 4 * wide), (cx + math.cos(a + w) * 4, cy + math.sin(a + w) * 4 * wide)]
                move_points(self.rays, on_glass(points, 24))
        if hasattr(self, "ring"):
            age = since * FPS / 11
            alive = 0 <= age < 1
            grow = 1 - (1 - max(0, min(1, age))) ** 3
            turn = np.linspace(0, 2 * np.pi, 48, endpoint=False)
            centre = np.array(spot)
            unit = np.stack([np.cos(turn) * .66, np.cos(turn) * -.25, np.sin(turn)], 1)
            outer = .15 + 1.75 * grow
            move_points(self.ring, np.concatenate([centre + unit * outer, centre + unit * max(0, outer - .08 * (1 - max(0, min(1, age))))]) if alive else np.zeros((96, 3)))
        if hasattr(self, "dust"):
            points = []
            for a, far, size, late in self.puffs:
                life = (since - late) / .75
                s = size * min(1, life * 7) * (1 - life ** 3) if 0 < life < 1 else 0
                go = far * (1 - (1 - min(1, max(0, life))) ** 2)
                points.append(self.unit * (s * 1.25, s, s * .72) + (spot.x + math.cos(a) * go, spot.y + math.sin(a) * go * .7, s * .40 + .10 * max(0, life)))
            move_points(self.dust, np.concatenate(points))
        if hasattr(self, "sparks"):
            shown = glowing is not None
            middle, tall = glowing or (Vector((0, 0, -50)), 1)
            self.rising.location, self.rising.scale = (0, 0, t * 1.9), (1, 1, 2.2)
            points, r = [], random.Random(self.seed)
            for i in range(36):
                x, y, speed, size = r.uniform(-.75, .75), r.random(), r.uniform(.6, 1.6), r.uniform(.003, .008)
                at = middle + right * (x * tall * .7) + up * ((((y + t * speed) % 1) - .5) * tall * 1.5) - back * .1
                points += [at - right * size, at - up * size * 2.4, at + right * size, at + up * size * 2.4]
            move_points(self.sparks, points)
            self.lamp.location = middle + back * .5 - Vector((0, 0, tall * .45))
            for thing in (*self.shells, self.sparks, self.lamp):
                thing.hide_render = not shown or bool(impact)
        for name in ("rain", "rings", "streaks", "ring", "dust"):
            if hasattr(self, name):
                getattr(self, name).hide_render = bool(impact)
        if hasattr(self, "dust") and not -1e-6 <= since < 1.0:
            self.dust.hide_render = True
        return impact


def look_from(at, target, roll=0.0):
    turn = (target - at).to_track_quat("-Z", "Y").to_matrix().to_4x4()
    return Matrix.Translation(at) @ turn @ Matrix.Rotation(roll, 4, "Z")
