"""Run with Blender in background mode. Only the pinned CC0 fixture is accepted."""
import hashlib
import json
from pathlib import Path
import statistics
import sys
from time import perf_counter

import addon_utils
import bpy
import numpy as np
import OpenImageIO as oiio
from mathutils import Vector

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from punch import DRIVE, pose
from courtyard import backdrop

OUT = ROOT / "output"
MODEL = ROOT.parent / "assets" / "pixiv" / "HairSample_Female.vrm"
SHA256 = "adfd242317aaabc773f31f7fff7b013979fbb5baa47e97427a78913d9cb4e979"


def load_body():
    if MODEL.stat().st_size != 17518216 or hashlib.sha256(MODEL.read_bytes()).hexdigest() != SHA256:
        raise ValueError("Expected the approved CC0 HairSample_Female VRM")
    module = addon_utils.enable("VRM_Addon_for_Blender-release", default_set=True)
    if not module or module.bl_info["version"] != (4, 10, 7):
        raise RuntimeError("Install VRM Add-on 4.10.7")
    for obj in list(bpy.context.scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    if bpy.ops.import_scene.vrm(filepath=str(MODEL), use_addon_preferences=False) != {"FINISHED"}:
        raise RuntimeError("VRM import failed")
    rig, = [o for o in bpy.context.scene.objects if o.type == "ARMATURE"]
    return rig, ".".join(map(str, module.bl_info["version"]))


def stage(scene):
    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = 8
    scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.use_persistent_data = True
    scene.view_settings.view_transform = "Standard"
    scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.07, 0.23, 0.31, 1)
    bpy.ops.object.light_add(type="SUN", location=(-2, -3, 5))
    light = bpy.context.object
    light.rotation_euler = Vector((2, 3, -4)).to_track_quat("-Z", "Y").to_euler()
    light.data.energy = 3.0
    bpy.ops.object.camera_add(location=(-1.46, -1.17, 1.34))
    scene.camera = camera = bpy.context.object
    camera.rotation_euler = (Vector((0, -0.25, 1.34)) - camera.location).to_track_quat("-Z", "Y").to_euler()
    backdrop(camera)


def contact_sheet():
    rows = []
    for row in ((1, 7, 9), (11, 15, 21)):
        images = []
        for n in row:
            src = oiio.ImageBuf(str(OUT / f"{n:04d}.png"))
            small = oiio.ImageBufAlgo.resize(src, roi=oiio.ROI(0, 480, 0, 270))
            images.append(small.get_pixels(oiio.UINT8))
        rows.append(np.hstack(images))
    if not oiio.ImageBuf(np.vstack(rows)).write(str(OUT / "contact.png")):
        raise RuntimeError("Cannot write contact sheet")


def main():
    if bpy.app.version != (5, 3, 1) or not bpy.app.background or bpy.context.preferences.filepaths.use_scripts_auto_execute:
        raise RuntimeError("Requires Blender 5.3.1 --background --disable-autoexec")
    OUT.mkdir(exist_ok=True)
    catalogue = json.loads((ROOT / "catalogue.json").read_text())
    scene = bpy.context.scene
    scene.render.fps = catalogue["fps"]
    rig, version = load_body()
    result = dict(blender=bpy.app.version_string, vrm_addon=version, background=bpy.app.background,
                  model=MODEL.name, fps=scene.render.fps, frames=[],
                  meshes=sum(o.type == "MESH" for o in scene.objects),
                  max_texture=max(max(image.size) for image in bpy.data.images))
    if result["max_texture"] > 2048:
        raise ValueError("Texture too large")
    stage(scene)
    result.update(engine=scene.render.engine, samples=scene.eevee.taa_render_samples)
    for frame in range(1, 2 * len(DRIVE) + 1):
        start = perf_counter()
        scene.frame_set(frame)
        scene.camera.data.lens = 44 + 3 * (frame - 1) / 23
        reach = pose(rig, frame)
        scene.render.filepath = str(OUT / f"{frame:04d}.png")
        if bpy.ops.render.render(write_still=True) != {"FINISHED"}:
            raise RuntimeError(f"Frame {frame} failed")
        elapsed = perf_counter() - start
        result["frames"].append(dict(seconds=elapsed, hand_m=reach))
        print(f"G0 {frame:02d} {reach:.4f} m {elapsed:.3f} s", flush=True)
    contact_sheet()
    times = [row["seconds"] for row in result["frames"]]
    result.update(mean_seconds=statistics.mean(times), warm_median_seconds=statistics.median(times[1:]))
    (OUT / "benchmark.json").write_text(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
