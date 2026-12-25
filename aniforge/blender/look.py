"""Colours and lines: two flat tones with a hard edge, a pale rim, and dark outlines."""

import bpy
import numpy as np

SKIN_SHADE, CLOTH_SHADE = (.78, .52, .52, 1), (.46, .45, .64, 1)
INK = (.012, .010, .022, 1)
FOG = (.105, .140, .235, 1)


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
    lit = nodes.math("GREATER_THAN", light, .30)
    shade = nodes.mix(1.0, start.outputs["Colour"], start.outputs["Shade"], "MULTIPLY")
    colour = nodes.mix(lit, shade, start.outputs["Colour"])
    edge = nodes.math("GREATER_THAN", nodes.add("LayerWeight", .5).outputs["Facing"], .80)
    up = nodes.math("GREATER_THAN", nodes.add("SeparateXYZ", nodes.add("NewGeometry").outputs["Normal"]).outputs[2], .15)
    rim = nodes.math("MULTIPLY", nodes.math("MULTIPLY", edge, up), start.outputs["Rim"])
    _finish(nodes, end, nodes.mix(rim, colour, (.62, .74, 1, 1)), lit)
    return nodes.tree


def _flat():
    if "AniForge Flat" in bpy.data.node_groups:
        return bpy.data.node_groups["AniForge Flat"]
    nodes, start, end = _group("AniForge Flat", [("Colour", "NodeSocketColor", (1, 1, 1, 1))])
    _finish(nodes, end, start.outputs[0], nodes.math("GREATER_THAN", nodes.add("RGBToBW", start.outputs[0]).outputs[0], .25))
    return nodes.tree


def set_impact(on, invert=False):
    for name in ("AniForge Toon", "AniForge Flat"):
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


def toon(name, colour, shade=CLOTH_SHADE, rim=.5, zones=(), texture=None, cutout=None):
    """`zones` are (attribute, colour, its shade, width): where the attribute is above 0, that colour covers the ones
    before it. With a width it is only a border, as wide as that."""
    material, nodes, end = _material(name)
    if texture:
        painting = nodes.add("TexImage", image=texture)
        colour = nodes.mix(1.0, painting.outputs[0], colour, "MULTIPLY")
    shades = shade
    for attribute, over, over_shade, width in zones:
        distance = nodes.add("Attribute", attribute_name=attribute).outputs["Fac"]
        inside = nodes.math("GREATER_THAN", distance, 0.0)
        if width:
            inside = nodes.math("MULTIPLY", inside, nodes.math("LESS_THAN", distance, width))
        colour, shades = nodes.mix(inside, colour, over), nodes.mix(inside, shades, over_shade)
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
    nodes.tree.links.new(nodes.add("Emission", INK).outputs[0], end.inputs[0])
    material.use_backface_culling = material.use_backface_culling_shadow = True
    return material


def painted(name, colour, second=None, scale=1.2, brick=None, glow=0.0, far=16.0, light=False):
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
    nodes.tree.links.new(nodes.add("Emission", fog).outputs[0], end.inputs[0])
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
