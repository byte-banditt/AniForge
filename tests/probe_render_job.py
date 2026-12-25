"""Runs inside the real Blender. It stands in for aniforge/blender/render_job.py until that arrives,
and proves only the join: start hidden, read the job, load both files of each line, render with EEVEE, report progress.
It draws a cube, not the film."""

import json
import sys
import wave
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from aniforge.blender.look import render_path  # noqa: E402
from aniforge.shared.formats import CATALOGUE  # noqa: E402


def tell(**event):
    print("ANIFORGE " + json.dumps(event), flush=True)


folder = Path(sys.argv[sys.argv.index("--") + 1])
job = json.loads((folder / "job.json").read_text(encoding="utf-8"))
if job["title"] == "break":
    tell(event="error", message="The probe was asked to fail.")
    sys.exit(1)
assert not bpy.context.preferences.filepaths.use_scripts_auto_execute

scene = bpy.context.scene
scene.render.engine = "BLENDER_EEVEE"
scene.render.resolution_x, scene.render.resolution_y = 160, 90
scene.render.image_settings.file_format = "PNG"
for shot in job["shots"]:
    assert shot["camera"] in CATALOGUE["cameras"]
    if shot["audio"]:
        with wave.open(str(folder / shot["audio"]["file"])) as audio:
            assert audio.getnframes()
        assert json.loads((folder / shot["mouth"]).read_text())["fps"] == job["fps"]
    if shot["id"] in job["render"]:
        scene.render.filepath = render_path(folder / job["output"] / "still" / f"{shot['id']}-{shot['key'][:10]}.png")
        bpy.ops.render.render(write_still=True)
        tell(event="shot_done", shot=shot["id"], reused=False)
