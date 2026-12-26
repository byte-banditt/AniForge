"""Paint for detailed characters: two clean tones, coloured shade, zones with crisp edges, outlines in the tone of the thing itself."""

import bpy

import look
from look import STYLE

SKIN_SHADE, WHITE_SHADE, DARK_SHADE, HAIR_SHADE = (.84, .62, .57, 1), (.66, .64, .80, 1), (.48, .50, .64, 1), (.56, .54, .72, 1)


def _paint():
    """Two flat tones with a clean edge. `Open` says how much light a spot gets: 0 is always in shade, 1 always lit."""
    name = "AniForge Detailed"
    if name in bpy.data.node_groups:
        return bpy.data.node_groups[name]
    nodes, start, end = look._group(name, [("Colour", "NodeSocketColor", (1, 1, 1, 1)), ("Shade", "NodeSocketColor", DARK_SHADE), ("Open", "NodeSocketFloat", .5),
                                           ("Rim", "NodeSocketFloat", .3), ("Shine", "NodeSocketFloat", 0)])
    light = nodes.add("RGBToBW", nodes.add("ShaderToRGB", nodes.add("BsdfDiffuse", (1, 1, 1, 1)).outputs[0]).outputs[0]).outputs[0]
    raised = nodes.math("ADD", light, nodes.math("MULTIPLY", nodes.math("SUBTRACT", start.outputs["Open"], .5), 2.4))
    lit = nodes.add("MapRange", raised, STYLE["lit"] - .02, STYLE["lit"] + .035, 0, 1, interpolation_type="SMOOTHSTEP").outputs[0]
    base = start.outputs["Colour"]
    colour = nodes.mix(lit, nodes.mix(STYLE["shade"], base, start.outputs["Shade"], "MULTIPLY"), base)
    facing_away = nodes.add("LayerWeight", .5).outputs["Facing"]
    normal = nodes.add("NewGeometry").outputs["Normal"]
    up = nodes.math("GREATER_THAN", nodes.add("SeparateXYZ", normal).outputs[2], .10)
    edge = nodes.math("MULTIPLY", nodes.math("GREATER_THAN", facing_away, .80), up)
    pale = nodes.mix(1.0, colour, (1.9, 1.9, 1.9, 1), "MULTIPLY")
    colour = nodes.mix(nodes.math("MULTIPLY", edge, start.outputs["Rim"]), colour, nodes.mix(.12, pale, STYLE.get("rim", STYLE.get("edge", (.62, .74, 1, 1)))))
    # One crisp band of light on leather and metal.
    glance = nodes.add("VectorMath", normal, (-.36, -.62, .70), operation="DOT_PRODUCT").outputs["Value"]
    band = nodes.math("MULTIPLY", nodes.math("GREATER_THAN", glance, .975), nodes.math("MULTIPLY", start.outputs["Shine"], lit))
    colour = nodes.mix(band, colour, (.80, .82, .90, 1))
    look._finish(nodes, end, colour, lit)
    return nodes.tree


def paint(name, colour, shade=DARK_SHADE, zones=(), rim=.3, shine=0, wash=None, open_to_light=False, lining=None):
    """zones: (attribute, colour, shade, width). Where the attribute is above 0, that colour covers the ones before it.
    With a width it is only a line, as wide as that. lining: the colour of the far side of a sheet."""
    material, nodes, end = look._material(name)
    shades = shade
    if wash:
        colour = nodes.mix(nodes.add("Attribute", attribute_name=wash[0]).outputs["Fac"], colour, wash[1])
    for attribute, over, over_shade, width in zones:
        distance = nodes.add("Attribute", attribute_name=attribute).outputs["Fac"]
        inside = nodes.math("GREATER_THAN", distance, 0.0)
        if width:
            inside = nodes.math("MULTIPLY", inside, nodes.math("LESS_THAN", distance, width))
        colour, shades = nodes.mix(inside, colour, over), nodes.mix(inside, shades, over_shade)
    if lining:
        far = nodes.add("NewGeometry").outputs["Backfacing"]
        colour, shades = nodes.mix(far, colour, lining), nodes.mix(far, shades, HAIR_SHADE)
    light = nodes.add("Attribute", attribute_name="open").outputs["Fac"] if open_to_light else .5
    look._use(nodes, _paint(), end, Colour=colour, Shade=shades, Open=light, Rim=rim, Shine=shine)
    return material


def line(name, colour, share=.16):
    """An outline in a dark tone of what it surrounds."""
    material, nodes, end = look._material(name)
    ink = STYLE["ink"]
    nodes.tree.links.new(nodes.add("Emission", (*(c * share + i * .7 for c, i in zip(colour[:3], ink)), 1)).outputs[0], end.inputs[0])
    material.use_backface_culling = material.use_backface_culling_shadow = True
    return material


def warm(colour, red, green, blue):
    return (min(1, colour[0] * red), min(1, colour[1] * green), min(1, colour[2] * blue), 1)
