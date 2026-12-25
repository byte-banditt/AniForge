"""Blender regression checks using two real CC0 avatars and the sample WAV."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
import wave

import bpy

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from film import mix
from imported import Imported
from look import render_path


class WindowsChecks(unittest.TestCase):
    def test_literal_output_folder(self):
        render = bpy.context.scene.render
        with TemporaryDirectory() as temp:
            folder = Path(temp) / "film-{draft}"
            render.filepath = render_path(folder / "shot")
            self.assertEqual(Path(render.frame_path(frame=1)).parent, folder)

    def test_two_imports_keep_their_own_textures(self):
        folder = HERE.parent / "assets" / "pixiv"
        for avatar in ("HairSample_Female", "HairSample_Male"):
            before = set(bpy.data.images)
            character = {"name": avatar, "source": {"file": avatar + ".vrm"}}
            model = Imported(character, bpy.context.scene.collection, folder)
            pictures = {node.image for mesh in model.outlined for mat in mesh.data.materials
                        for node in mat.node_tree.nodes if node.type == "TEX_IMAGE"}
            self.assertTrue(pictures)
            self.assertFalse(pictures & before, f"{avatar} reused another model's textures")
            self.assertLessEqual(max(max(image.size) for image in pictures), 2048)

    def test_speech_cannot_overrun_a_shot_or_the_film(self):
        folder = HERE.parent / "shared" / "sample_job"
        job = json.loads((folder / "job.json").read_text(encoding="utf-8"))
        with TemporaryDirectory() as temp:
            output = Path(temp) / "mix.wav"
            mix(job, folder, output)
            with wave.open(str(output)) as audio:
                self.assertEqual(audio.getnframes(), 408000)
            for shot in job["shots"][:2]:
                original = shot["line_start"]
                shot["line_start"] = 2.9
                with self.assertRaisesRegex(ValueError, shot["id"]):
                    mix(job, folder, output)
                shot["line_start"] = original
            job["shots"] = job["shots"][:1]
            job["frames"] = job["shots"][0]["frames"]
            job["shots"][0]["line_start"] = 2.9
            with self.assertRaisesRegex(ValueError, "shot_03"):
                mix(job, folder, output)


if __name__ == "__main__":
    if not unittest.main(argv=[__file__], exit=False).result.wasSuccessful():
        raise RuntimeError("Windows checks failed")
