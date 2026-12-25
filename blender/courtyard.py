"""Painted dusk backdrop for the G0 three-quarter camera."""
import math
import random

import bpy


def backdrop(camera):
    # Local +Y points away from the camera. Build the scenery in depth.
    bpy.ops.object.empty_add(location=camera.location)
    origin = bpy.context.object
    origin.rotation_euler.z = camera.rotation_euler.z
    palette = {}

    def material(rgb):
        if rgb not in palette:
            mat = bpy.data.materials.new(rgb)
            mat.use_nodes = True
            nodes = mat.node_tree.nodes
            color = [((c / 255 + 0.055) / 1.055) ** 2.4 for c in bytes.fromhex(rgb)]
            emission = nodes.new("ShaderNodeEmission")
            emission.inputs[0].default_value = (*color, 1)
            mat.node_tree.links.new(emission.outputs[0], nodes.get("Material Output").inputs[0])
            palette[rgb] = mat
        return palette[rgb]

    def box(x, depth, z, w, d, h, color):
        bpy.ops.mesh.primitive_cube_add(size=1)
        obj = bpy.context.object
        obj.parent = origin
        obj.location = (x, depth, z)
        obj.scale = (w, d, h)
        obj.data.materials.append(material(color))
        return obj

    rng = random.Random(35)
    box(0, 9, 0, 10, 0.1, 6, "27506A")
    bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=0.86, depth=0.05)
    moon = bpy.context.object
    moon.parent = origin
    moon.location = (1.68, 8.5, 0.59)
    moon.rotation_euler.x = math.pi / 2
    moon.data.materials.append(material("91D6D8"))
    for i in range(20):
        box(rng.uniform(-3, 3), 8, rng.uniform(-0.34, 1.45),
            rng.uniform(0.4, 2.3), 0.01, rng.uniform(0.004, 0.036), "407A90")
    for i in range(18):
        box(rng.uniform(-3, 3), 7, -1, 1.6, 0.15, 1.4, "34647A").rotation_euler.y = rng.uniform(-0.65, 0.65)

    # Tiled wall, carved rail and posts.
    box(0, 5, -0.83, 5, 0.2, 0.83, "183047")
    for i in range(-14, 15):
        box(i * 0.17, 4.87, -0.73, 0.155, 0.1, 0.64, "203C54")
    for z, width, color in [(-0.51, 0.08, "101D33"), (-0.43, 0.08, "285069"),
                            (-0.38, 0.05, "11243B"), (-0.35, 0.012, "5195A1")]:
        box(0, 4.73, z, 5, 0.12, width, color)
    for x in (-1.33, 1.33):
        box(x, 3.8, 0, 0.19, 0.22, 2.3, "131B30")
        box(x - 0.055, 3.68, 0, 0.05, 0.02, 2.3, "472338")
        for z in (0.53, 0.60, -0.46):
            box(x, 3.8, z, 0.24, 0.27, 0.04, "89514D")
        lamp = x * 0.79
        box(lamp, 3.8, 0.5, 0.014, 0.02, 0.5, "151927")
        box(lamp, 3.8, 0.17, 0.128, 0.12, 0.25, "F56843")
        box(lamp, 3.73, 0.17, 0.087, 0.01, 0.25, "FFD78C")
        for z in (0.04, 0.30):
            box(lamp, 3.8, z, 0.15, 0.17, 0.029, "231C2E")
        box(lamp, 3.8, -0.025, 0.018, 0.02, 0.12, "DA3A32")
    box(0, 3.82, 0.71, 3.8, 0.24, 0.1, "161E33")
    box(0, 3.82, 0.66, 3.8, 0.25, 0.012, "8B4441")
