"""Colours and lines: two flat tones with a hard edge, a pale rim, dark outlines, and the anime styles."""

import math

import bpy
import numpy as np

SKIN_SHADE, CLOTH_SHADE = (.78, .52, .52, 1), (.46, .45, .64, 1)
INK = (.012, .010, .022, 1)
FOG = (.105, .140, .235, 1)

# What each style in catalogue.json changes. The values here are "cel", the look of the main film.
# line: width of the outlines, ink: their colour, lit: how much light a surface needs to be bright, shade: how dark it is
# without. Then the finished picture: colour, gain and lift (red, green, blue), bloom, and dots as in a printed manga.
CEL = {"line": 1, "ink": INK, "lit": .30, "shade": 1, "colour": 1, "gain": (1, 1, 1), "lift": (0, 0, 0), "bloom": 0, "dots": False}
STYLES = {
    "cel": {},
    "pastel": {"line": .7, "ink": (.16, .07, .14, 1), "lit": .20, "shade": .45, "colour": 1.55, "gain": (.66, .62, .62), "lift": (.38, .37, .40), "bloom": .08},
    "retro": {"line": 1.3, "lit": .42, "colour": .62, "gain": (1.22, 1.06, .84), "lift": (-.05, -.06, -.02)},
    "manga": {"line": 2.2, "ink": (0, 0, 0, 1), "colour": 0, "gain": (1.45, 1.45, 1.45), "lift": (-.06, -.06, -.06), "dots": True},
    "vivid": {"line": 1.9, "ink": (0, 0, 0, 1), "lit": .34, "colour": 1.4, "gain": (1.32, 1.32, 1.32), "lift": (-.07, -.07, -.07)},
    "neon": {"line": .9, "ink": (.05, .0, .09, 1), "lit": .38, "colour": 1.5, "gain": (1.25, .86, 1.45), "lift": (.02, -.06, .05), "bloom": .7},
}
# Opt-in animation looks. Existing jobs retain the original two-tone shader.
STYLES.update({
    "impact": dict(line=1.24, lit=.42, shade=1.16, colour=1.18, gain=(1.12, 1.07, 1.03),
                   lift=(-.04, -.045, -.04), bloom=.08, bounce=(.24, .19, .34, 1), edge=(1., .55, .28, 1)),
    "nocturne": dict(line=.72, lit=.47, shade=1.19, colour=.93, gain=(1.02, 1., 1.04),
                     lift=(-.019, -.016, .006), bloom=.16, bounce=(.24, .25, .49, 1), edge=(1.6, .63, .22, 1)),
    "waterlight": dict(line=.68, lit=.29, shade=.91, colour=1.08, gain=(.93, 1., 1.06),
                       lift=(.006, .014, .028), bloom=.30, bounce=(.32, .52, .76, 1), edge=(.61, 1.1, 1.6, 1)),
    "jewel": dict(line=.55, lit=.22, shade=.74, colour=1.06, gain=(1.07, 1., 1.02),
                  lift=(.014, .006, .017), bloom=.24, bounce=(.63, .40, .56, 1), edge=(1.6, 1.2, .76, 1)),
})
STYLE = dict(CEL)


def use_style(name, scene, art=None):
    """Call it once the size of the picture is set, and before anything is drawn, because the materials read STYLE."""
    if name not in STYLES:
        raise ValueError(f"The style {name!r} is not known. This job was made by another version of AniForge.")
    STYLE.clear()
    STYLE.update({**CEL, **STYLES[name]})
    STYLE["name"] = name
    if art:
        if STYLE["dots"]:
            # Leave space for midtones on pale sets before applying the halftone screen.
            STYLE.update(gain=(.89, .89, .89), lift=(.015, .015, .015))
        threshold = art["threshold"]
        if "bounce" in STYLE:
            threshold = min(.7, max(.12, threshold + STYLE["lit"] - CEL["lit"]))
        STYLE.update(ink=linear(art["outline"]), rim=linear(art["rim"]), lit=threshold,
                     colour=min(STYLE["colour"] * art["saturation"], max(1.4, STYLE["colour"])), bloom=0 if STYLE["dots"] else art["bloom"])
    else:
        STYLE.pop("rim", None)
    if any(STYLE[part] != CEL[part] for part in ("colour", "gain", "lift", "bloom", "dots")):
        scene.compositing_node_group = _finished_picture(scene.render.resolution_x)


def _finished_picture(wide):
    """Works on the picture after all shapes are drawn. The captions come later, so they stay as they are."""
    tree = bpy.data.node_groups.new("style", "CompositorNodeTree")
    tree.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    nodes = Nodes(tree)
    raw = tree.nodes.new("CompositorNodeRLayers")
    picture = raw.outputs["Image"]
    if STYLE["bloom"]:
        glare = tree.nodes.new("CompositorNodeGlare")
        glare.inputs["Type"].default_value = "Bloom"
        glare.inputs["Threshold"].default_value, glare.inputs["Strength"].default_value = .55, STYLE["bloom"]
        nodes.set(glare.inputs["Image"], picture)
        picture = glare.outputs["Image"]
    if not STYLE["colour"]:  # weighed for the eye: without this, a dark red would become white
        grey = tree.nodes.new("CompositorNodeRGBToBW")
        nodes.set(grey.inputs[0], picture)
        picture = grey.outputs[0]
    # Colours are changed as the eye sees them, not as light is added up.
    picture = nodes.add("Gamma", picture, 1 / 2.2).outputs[0]
    strong = tree.nodes.new("CompositorNodeHueSat")
    nodes.set(strong.inputs["Image"], picture)
    strong.inputs["Saturation"].default_value = STYLE["colour"]
    picture = nodes.add("VectorMath", strong.outputs[0], STYLE["gain"], STYLE["lift"], operation="MULTIPLY_ADD").outputs[0]
    picture = nodes.add("VectorMath", picture, (0, 0, 0), operation="MAXIMUM").outputs[0]
    picture = nodes.add("VectorMath", picture, (1, 1, 1), operation="MINIMUM").outputs[0]
    if "bounce" in STYLE:
        picture = _exposure(nodes, picture, raw.outputs["Image"])
    if STYLE["dots"]:
        picture = _dots(nodes, picture, raw.outputs["Image"], wide)
    end = tree.nodes.new("NodeGroupOutput")
    nodes.set(end.inputs[0], nodes.add("Gamma", picture, 2.2).outputs[0])
    return tree


def _exposure(nodes, picture, size):
    """Shade the frame edge and scatter light from the bright side of the composition."""
    coord = nodes.tree.nodes.new("CompositorNodeImageCoordinates")
    nodes.set(coord.inputs[0], size)
    uv = coord.outputs["Normalized"]
    metric = nodes.add("VectorMath", uv, (.5, .52, 0), operation="DISTANCE").outputs["Value"]
    falloff = nodes.math("MULTIPLY", metric, metric)
    amount = {"impact": .85, "nocturne": 1.08, "waterlight": .75, "jewel": .45}[STYLE["name"]]
    exposure = nodes.math("SUBTRACT", 1.04, nodes.math("MULTIPLY", amount, falloff))
    shade = nodes.add("VectorMath", picture, operation="SCALE")
    nodes.set(shade.inputs["Scale"], exposure)
    # Light spills diagonally from upper left. Keep ink dark on the shadow side.
    key = nodes.add("VectorMath", uv, (.03, 1.05, 0), operation="DISTANCE").outputs["Value"]
    veil = nodes.math("MAXIMUM", 0, nodes.math("SUBTRACT", 1., key))
    scattering = nodes.add("VectorMath", STYLE["edge"][:3], operation="SCALE")
    intensity = {"impact": .03, "nocturne": .11, "waterlight": .20, "jewel": .15}[STYLE["name"]]
    nodes.set(scattering.inputs["Scale"], nodes.math("MULTIPLY", intensity, nodes.math("MULTIPLY", veil, veil)))
    return nodes.add("VectorMath", shade.outputs[0], scattering.outputs[0], operation="ADD").outputs[0]


def _dots(nodes, picture, size, wide):
    """Black, white, and between them dots that grow as the picture gets darker. A dot is a whole number of pixels wide,
    otherwise dots and pixels drift against each other and draw a pattern of their own."""
    grey = nodes.add("SeparateXYZ", picture).outputs[0]
    place = nodes.tree.nodes.new("CompositorNodeImageCoordinates")
    nodes.set(place.inputs[0], size)
    across = nodes.add("SeparateXYZ", place.outputs["Pixel"])
    x, y = across.outputs[0], across.outputs[1]
    step = 2 * max(3, round(wide / 320))
    waves = [nodes.math("COSINE", nodes.math("MULTIPLY", nodes.math(way, x, y), math.tau / step)) for way in ("ADD", "SUBTRACT")]
    raster = nodes.math("MULTIPLY_ADD", nodes.math("ADD", *waves), .16)
    raster.node.inputs[2].default_value = .44  # from .12 to .76: what is darker is black, what is lighter is white
    edge = nodes.math("MULTIPLY_ADD", nodes.math("SUBTRACT", grey, raster), 6)
    edge.node.inputs[2].default_value = .5
    screen = nodes.math("MINIMUM", nodes.math("MAXIMUM", edge, 0), 1)
    if "rim" in STYLE:
        # Keep small facial features readable on directed sets at preview resolution.
        return nodes.math("ADD", nodes.math("MULTIPLY", screen, .42), nodes.math("MULTIPLY", grey, .58))
    return screen


def linear(colour):
    """#rrggbb as the linear colour Blender calculates with."""
    parts = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return (*(c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in parts), 1)


def tint(colour, factor):
    return (*(min(1, c * factor) for c in colour[:3]), 1)


class Nodes:
    """A small helper, so a shader reads like a formula."""

    def __init__(self, tree):
        self.tree = tree

    def add(self, kind, *inputs, **settings):
        node = self.tree.nodes.new("ShaderNode" + kind)
        for name, value in settings.items():
            setattr(node, name, value)
        for number, value in enumerate(inputs):
            self.set(node.inputs[number], value)
        return node

    def set(self, socket, value):
        if value is None:
            return
        if isinstance(value, bpy.types.NodeSocket):
            self.tree.links.new(value, socket)
        else:
            socket.default_value = value

    def math(self, operation, a, b=None):
        return self.add("Math", a, b, operation=operation).outputs[0]

    def mix(self, factor, a, b, blend="MIX"):
        node = self.add("Mix", data_type="RGBA", blend_type=blend)
        for index, value in ((0, factor), (6, a), (7, b)):
            self.set(node.inputs[index], value)
        return node.outputs[2]

    def value(self, name, start=0.0):
        node = self.add("Value", name=name)
        node.outputs[0].default_value = start
        return node.outputs[0]


def _group(name, inputs):
    tree = bpy.data.node_groups.new(name, "ShaderNodeTree")
    for label, kind, default in inputs:
        tree.interface.new_socket(label, in_out="INPUT", socket_type=kind).default_value = default
    tree.interface.new_socket("Shader", in_out="OUTPUT", socket_type="NodeSocketShader")
    nodes = Nodes(tree)
    return nodes, tree.nodes.new("NodeGroupInput"), tree.nodes.new("NodeGroupOutput")


def _finish(nodes, end, colour, light):
    """On an impact frame everything is pure black or white, by its light."""
    impact, invert = nodes.value("impact"), nodes.value("invert")
    hard = nodes.math("ABSOLUTE", nodes.math("SUBTRACT", invert, light))
    grey = nodes.add("CombineColor", hard, hard, hard).outputs[0]
    nodes.tree.links.new(nodes.add("Emission", nodes.mix(impact, colour, grey)).outputs[0], end.inputs[0])


def _toon():
    if "AniForge Toon" in bpy.data.node_groups:
        return bpy.data.node_groups["AniForge Toon"]
    nodes, start, end = _group("AniForge Toon", [("Colour", "NodeSocketColor", (1, 1, 1, 1)), ("Shade", "NodeSocketColor", CLOTH_SHADE), ("Rim", "NodeSocketFloat", .5)])
    light = nodes.add("RGBToBW", nodes.add("ShaderToRGB", nodes.add("BsdfDiffuse", (1, 1, 1, 1)).outputs[0]).outputs[0]).outputs[0]
    lit = nodes.math("GREATER_THAN", light, STYLE["lit"])
    shade = nodes.mix(STYLE["shade"], start.outputs["Colour"], start.outputs["Shade"], "MULTIPLY")
    base = start.outputs["Colour"]
    if "bounce" in STYLE:
        # Two cut shadow planes and a graded cap. ShaderToRGB includes cast shadows.
        occluded = nodes.math("LESS_THAN", light, STYLE["lit"] * .45)
        shade = nodes.mix(occluded, shade, STYLE["bounce"], "MULTIPLY")
        level = nodes.math("MINIMUM", 1., nodes.math("MULTIPLY", light, 1.15))
        base = nodes.mix(level, nodes.mix(1., base, (.74, .75, .87, 1), "MULTIPLY"), base)
    colour = nodes.mix(lit, shade, base)
    edge = nodes.math("GREATER_THAN", nodes.add("LayerWeight", .5).outputs["Facing"], .80)
    up = nodes.math("GREATER_THAN", nodes.add("SeparateXYZ", nodes.add("NewGeometry").outputs["Normal"]).outputs[2], .15)
    rim = nodes.math("MULTIPLY", nodes.math("MULTIPLY", edge, up), start.outputs["Rim"])
    if "bounce" in STYLE:
        # The key catches one side of the silhouette. Leave a narrow line on the other side.
        facing = nodes.add("LayerWeight", .5).outputs["Facing"]
        normal = nodes.add("NewGeometry").outputs["Normal"]
        incidence = nodes.add("VectorMath", normal, (-.78, .27, .56), operation="DOT_PRODUCT").outputs["Value"]
        edge = nodes.math("GREATER_THAN", facing, .67 if STYLE["name"] == "impact" else .58)
        light_side = nodes.math("GREATER_THAN", incidence, .15)
        strength = nodes.math("MULTIPLY", edge, nodes.math("MULTIPLY", light_side, start.outputs["Rim"]))
        rim = nodes.math("MAXIMUM", strength, nodes.math("MULTIPLY", rim, .32))
    _finish(nodes, end, nodes.mix(rim, colour, STYLE.get("rim", STYLE.get("edge", (.62, .74, 1, 1)))), lit)
    return nodes.tree


def _flat():
    if "AniForge Flat" in bpy.data.node_groups:
        return bpy.data.node_groups["AniForge Flat"]
    nodes, start, end = _group("AniForge Flat", [("Colour", "NodeSocketColor", (1, 1, 1, 1))])
    _finish(nodes, end, start.outputs[0], nodes.math("GREATER_THAN", nodes.add("RGBToBW", start.outputs[0]).outputs[0], .25))
    return nodes.tree


def set_impact(on, invert=False):
    for name in ("AniForge Toon", "AniForge Flat", "AniForge Detailed"):
        if name in bpy.data.node_groups:
            values = bpy.data.node_groups[name].nodes
            values["impact"].outputs[0].default_value, values["invert"].outputs[0].default_value = float(on), float(invert)


def _material(name):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    material.node_tree.nodes.clear()
    nodes = Nodes(material.node_tree)
    return material, nodes, nodes.add("OutputMaterial")


def _use(nodes, group, end, **inputs):
    node = nodes.add("Group", node_tree=group)
    for name, value in inputs.items():
        nodes.set(node.inputs[name], value)
    nodes.tree.links.new(node.outputs[0], end.inputs[0])


def toon(name, colour, shade=CLOTH_SHADE, rim=.5, zones=(), texture=None, cutout=None, wash=None):
    """`zones` are (attribute, colour, its shade, width): where the attribute is above 0, that colour covers the ones
    before it. With a width it is only a border, as wide as that."""
    material, nodes, end = _material(name)
    if texture:
        painting = nodes.add("TexImage", image=texture)
        colour = nodes.mix(1.0, painting.outputs[0], colour, "MULTIPLY")
    if wash:
        attribute, tone = wash
        strength = nodes.add("Attribute", attribute_name=attribute).outputs["Fac"]
        colour = nodes.mix(strength, colour, tone)
    shades = shade
    for attribute, over, over_shade, width in zones:
        distance = nodes.add("Attribute", attribute_name=attribute).outputs["Fac"]
        inside = nodes.math("GREATER_THAN", distance, 0.0)
        if width:
            inside = nodes.math("MULTIPLY", inside, nodes.math("LESS_THAN", distance, width))
        colour, shades = nodes.mix(inside, colour, over), nodes.mix(inside, shades, over_shade)
    if STYLE.get("directed") and name.endswith(" face"):
        # Keep the fringe wash. Cut a single warm shadow on the smoothed cheek normals.
        normal = nodes.add("NewGeometry").outputs["Normal"]
        key = nodes.add("VectorMath", normal, (-.71, -.66, .24), operation="DOT_PRODUCT").outputs["Value"]
        dark = nodes.mix(1., colour, (.74, .48, .55, 1.), "MULTIPLY")
        threshold = .21 if STYLE["name"] == "nocturne" else -.07
        colour = nodes.mix(nodes.math("GREATER_THAN", key, threshold), dark, colour)
        edge = nodes.math("GREATER_THAN", nodes.add("LayerWeight", .5).outputs["Facing"], .83)
        _use(nodes, _flat(), end, Colour=nodes.mix(nodes.math("MULTIPLY", edge, .29), colour, STYLE.get("edge", (1.,.8,.5,1.))))
    else:
        _use(nodes, _toon(), end, Colour=colour, Shade=shades, Rim=rim)
    if texture and cutout is not None:  # the picture is see-through where its alpha is not above `cutout`
        seen = nodes.math("GREATER_THAN", painting.outputs[1], cutout)
        nodes.set(end.inputs[0], nodes.add("MixShader", seen, nodes.add("BsdfTransparent").outputs[0], end.inputs[0].links[0].from_socket).outputs[0])
    return material


def nothing():
    if "nothing" in bpy.data.materials:
        return bpy.data.materials["nothing"]
    material, nodes, end = _material("nothing")
    nodes.set(end.inputs[0], nodes.add("BsdfTransparent").outputs[0])
    return material


def flat(name, colour):
    material, nodes, end = _material(name)
    _use(nodes, _flat(), end, Colour=colour)
    return material


def ink():
    """The outline is a slightly larger shell that only shows its far side."""
    if "ink" in bpy.data.materials:
        return bpy.data.materials["ink"]
    material, nodes, end = _material("ink")
    nodes.tree.links.new(nodes.add("Emission", STYLE["ink"]).outputs[0], end.inputs[0])
    material.use_backface_culling = material.use_backface_culling_shadow = True
    return material


def painted(name, colour, second=None, scale=1.2, brick=None, glow=0.0, far=16.0, light=False, wet=False):
    """Scenery: broad brush patches, and fog that grows with the distance."""
    material, nodes, end = _material(name)
    place = nodes.add("NewGeometry").outputs["Position"]
    patches = nodes.add("TexNoise", place)
    patches.inputs["Scale"].default_value, patches.inputs["Detail"].default_value = scale, 3
    paint = nodes.mix(nodes.math("GREATER_THAN", patches.outputs[0], .52), colour, second or tint(colour, .82))
    if brick:
        width, height, turned = brick
        spot = nodes.add("Mapping", place)
        spot.inputs["Rotation"].default_value = turned
        wall = nodes.add("TexBrick", spot.outputs[0])
        for label, value in (("Scale", 1.0), ("Brick Width", width), ("Row Height", height), ("Mortar Size", .018), ("Mortar Smooth", 0.0)):
            wall.inputs[label].default_value = value
        paint = nodes.mix(wall.outputs["Fac"], paint, tint(colour, .5))
    if light:  # the ground shows the shadows of the characters
        lit = nodes.add("RGBToBW", nodes.add("ShaderToRGB", nodes.add("BsdfDiffuse", (1, 1, 1, 1)).outputs[0]).outputs[0]).outputs[0]
        paint = nodes.mix(nodes.math("GREATER_THAN", lit, .25), nodes.mix(1.0, paint, (.40, .42, .58, 1), "MULTIPLY"), paint)
    away = nodes.math("MULTIPLY", nodes.math("DIVIDE", nodes.add("CameraData").outputs["View Distance"], far), 1 - glow)
    fog = nodes.mix(nodes.math("MINIMUM", away, .92), paint, FOG)
    surface = nodes.add("Emission", fog).outputs[0]
    if wet:
        # Broken puddles on hard surfaces catch the real moving silhouettes and platform lights.
        ripple = nodes.add("TexNoise", nodes.add("VectorMath", place, (3, 16, 1), operation="MULTIPLY").outputs[0])
        ripple.inputs["Scale"].default_value = 1.8
        bump = nodes.add("Bump")
        for key, value in (("Strength", .26), ("Distance", .009), ("Height", ripple.outputs[0])):
            nodes.set(bump.inputs[key], value)
        reflected = nodes.add("BsdfAnisotropic")
        nodes.set(reflected.inputs["Normal"], bump.outputs[0])
        reflected.inputs["Roughness"].default_value = .12
        pools = nodes.math("GREATER_THAN", patches.outputs[0], .45)
        gloss = nodes.math("ADD", .08, nodes.math("MULTIPLY", pools, .49))
        surface = nodes.add("MixShader", gloss, surface, reflected.outputs[0]).outputs[0]
    nodes.tree.links.new(surface, end.inputs[0])
    return material


def glow(name, colour, strength=1.0):
    material, nodes, end = _material(name)
    nodes.tree.links.new(nodes.add("Emission", colour, strength).outputs[0], end.inputs[0])
    return material


def behind(camera, factor):
    """Geometry nodes that move a shape away from the camera and enlarge it equally. In the picture it stays exactly
    where it was, but now everything else is in front of it."""
    tree = bpy.data.node_groups.new("behind", "GeometryNodeTree")
    tree.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    tree.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    make, link = tree.nodes.new, tree.links.new
    start, end, eye, place = make("NodeGroupInput"), make("NodeGroupOutput"), make("GeometryNodeObjectInfo"), make("GeometryNodeInputPosition")
    eye.transform_space, eye.inputs["Object"].default_value = "RELATIVE", camera
    grown, shifted, total, move = make("ShaderNodeVectorMath"), make("ShaderNodeVectorMath"), make("ShaderNodeVectorMath"), make("GeometryNodeSetPosition")
    grown.operation = shifted.operation = "SCALE"
    grown.inputs["Scale"].default_value, shifted.inputs["Scale"].default_value = factor, 1 - factor
    link(place.outputs[0], grown.inputs[0])
    link(eye.outputs["Location"], shifted.inputs[0])
    link(grown.outputs[0], total.inputs[0])
    link(shifted.outputs[0], total.inputs[1])
    link(start.outputs[0], move.inputs["Geometry"])
    link(total.outputs[0], move.inputs["Position"])
    link(move.outputs[0], end.inputs[0])
    return tree


def render_path(path):
    """Blender treats braces in render destinations as template expressions."""
    return str(path).replace("{", "{{").replace("}", "}}")


def no_notes(scene):
    """Blender hides the date, the render time and file names inside pictures and videos. Without them the same
    picture is the same file, and nothing private ends up in a published film."""
    for name in dir(scene.render):
        if name.startswith("use_stamp"):
            setattr(scene.render, name, False)


def mesh_object(name, points, faces, material, outline=False, open_edge=False, smooth=True, attributes=None, where=None):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(np.asarray(points, float).tolist(), [], [tuple(map(int, f)) for f in faces])
    if smooth:
        mesh.shade_smooth()
    for label, values in (attributes or {}).items():
        mesh.attributes.new(label, "FLOAT", "POINT").data.foreach_set("value", np.asarray(values, np.float32))
    thing = bpy.data.objects.new(name, mesh)
    (where or bpy.context.scene.collection).objects.link(thing)
    for one in material if isinstance(material, (list, tuple)) else [material]:
        mesh.materials.append(one)
    if outline:
        add_outline(thing, open_edge)
    return thing


def add_outline(thing, open_edge=False):
    """`open_edge` is for sheets of cloth, where the shell would otherwise float beside the edge.
    A see-through material gets no line, because the line would follow its invisible border."""
    mesh = thing.data
    slots = len(mesh.materials)
    for one in list(mesh.materials):
        mesh.materials.append(nothing() if one.get("see_through") else ink())
    shell = thing.modifiers.new("outline", "SOLIDIFY")
    shell.offset, shell.use_flip_normals, shell.use_rim, shell.material_offset, shell.material_offset_rim, shell.thickness = 1, True, open_edge, slots, slots, .004


def move_points(thing, points):
    thing.data.vertices.foreach_set("co", np.asarray(points, np.float32).ravel())
    thing.data.update()
