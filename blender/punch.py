"""One original straight punch for the pixiv HairSample_Female rig. Units are metres."""
from math import radians

import bpy
from mathutils import Matrix, Vector

# One value per pair of frames. Positive drive turns the right shoulder forward.
DRIVE = (0, 0.04, -0.19, -0.30, 0.42, 1, 1, 0.59, 0.19, -0.06, -0.03, 0)


def pose(rig, frame):
    bones = rig.pose.bones
    drive = DRIVE[(frame - 1) // 2]
    extension = max(0, drive)

    def rotate(name, rotation):
        # Local rest transforms keep the shoulders attached and the legs planted.
        bone = bones["J_Bip_" + name]
        axes = bone.bone.matrix_local.to_3x3()
        bone.rotation_quaternion = (axes.inverted() @ rotation @ axes).to_quaternion()

    def turn(axis, degrees):
        return Matrix.Rotation(radians(degrees), 3, axis)

    lean = turn("X", 4 + 12 * drive)
    twist = turn("Z", -12 + 39 * drive)
    rotate("C_Spine", lean)
    rotate("C_Chest", twist)
    rotate("C_Neck", twist.inverted() @ lean.inverted() @ turn("X", 6))
    bpy.context.view_layer.update()

    for side, sign in (("R", -1), ("L", 1)):
        def aim(part, direction):
            bone = bones[f"J_Bip_{side}_{part}"]
            rest = bone.bone.matrix_local
            aimed = rest.to_3x3() @ Vector((0, 1, 0))
            rotation = aimed.rotation_difference(direction).to_matrix()
            # Use the posed parent for position, the rest basis for roll.
            matrix = (rotation @ rest.to_3x3()).to_4x4()
            matrix.translation = bone.head
            bone.matrix = matrix
            bpy.context.view_layer.update()

        if side == "R":
            upper = Vector((-0.36, -0.57 - drive, -0.86)).lerp(Vector((-0.11, -1, 0.05)), extension)
            lower = Vector((0.32, -0.50, 0.91)).lerp(Vector((0.16, -1, 0.21)), extension)
        else:
            upper = Vector((0.43, -0.65, -0.78))
            lower = Vector((-0.33, -0.42, 0.94))
        aim("UpperArm", upper)
        aim("LowerArm", lower)
        aim("Hand", lower)
        for finger in ("Index", "Middle", "Ring", "Little"):
            for joint, angle in enumerate((76, 94, 64), 1):
                rotate(f"{side}_{finger}{joint}", turn("Y", sign * angle))
        rotate(f"{side}_Thumb1", turn("Y", sign * 38) @ turn("Z", sign * 42))
        rotate(f"{side}_Thumb2", turn("Z", sign * 64))
        rotate(f"{side}_Thumb3", turn("Z", sign * 25))

    face = bpy.data.objects["Face"].data.shape_keys.key_blocks
    face["Face.M_F00_000_00_Fcl_ALL_Angry"].value = 0.72 + 0.27 * extension
    face["Face.M_F00_000_00_Fcl_MTH_A"].value = 0.36 * extension
    bpy.context.view_layer.update()
    return bones["J_Bip_C_Hips"].head.y - bones["J_Bip_R_Middle1"].head.y
