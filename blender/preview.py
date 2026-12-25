"""Assemble the saved G0 frames into a silent 24 fps H.264 proof in a fresh Blender."""
import json
from pathlib import Path

import bpy


out = Path(__file__).resolve().parent / "output"
report = json.loads((out / "benchmark.json").read_text())
scene = bpy.context.scene
render = scene.render
scene.frame_start = 1
scene.frame_end = len(report["frames"])
render.fps = report["fps"]
render.resolution_x, render.resolution_y = 1920, 1080
render.resolution_percentage = 100
scene.view_settings.view_transform = "Standard"
strips = scene.sequence_editor_create().strips
for frame in range(1, scene.frame_end + 1):
    path = out / f"{frame:04d}.png"
    if not path.is_file():
        raise FileNotFoundError(path)
    strips.new_image(path.stem, str(path), 1, frame)
render.image_settings.media_type = "VIDEO"
render.image_settings.file_format = "FFMPEG"
render.ffmpeg.format = "MPEG4"
render.ffmpeg.codec = "H264"
render.ffmpeg.audio_codec = "NONE"
render.ffmpeg.constant_rate_factor = "HIGH"
render.filepath = str(out / "punch.mp4")
render.use_file_extension = False
if bpy.ops.render.render(animation=True) != {"FINISHED"}:
    raise RuntimeError("Encoder failed")
movie = strips.new_movie("Playback check", render.filepath, 2, 1)
if movie.content_duration != scene.frame_end or movie.fps != render.fps:
    raise RuntimeError("Encoded duration or frame rate mismatch")
if (movie.elements[0].orig_width, movie.elements[0].orig_height) != (1920, 1080):
    raise RuntimeError("Encoded resolution mismatch")
print(f"Verified {movie.content_duration} frames at {movie.fps} fps")
