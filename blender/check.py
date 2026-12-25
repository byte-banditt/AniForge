"""Acceptance checks for the Windows G0 run and the proposed G1 catalogue."""
import hashlib
import json
from pathlib import Path
import struct
import unittest

ROOT = Path(__file__).resolve().parent


class Acceptance(unittest.TestCase):
    def test_bundled_models(self):
        folder = ROOT.parent / "assets" / "pixiv"
        article = json.loads((folder / "license.json").read_text(encoding="utf-8"))["article"]
        for name, digest in {
            "HairSample_Female": "adfd242317aaabc773f31f7fff7b013979fbb5baa47e97427a78913d9cb4e979",
            "HairSample_Male": "7aeca142dabbc26ba0f5b9c998c8f3cb6df341287d67788427ac837223785a3f",
        }.items():
            self.assertIn(name, article["body"].split("▼CC0 license models")[1])
            raw = (folder / f"{name}.vrm").read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(), digest)
            magic, version, size, length, kind = struct.unpack_from("<4sIII4s", raw)
            self.assertEqual((magic, version, size, kind), (b"glTF", 2, len(raw), b"JSON"))
            model = json.loads(raw[20:20 + length])
            meta = model["extensions"]["VRM"]["meta"]
            self.assertEqual((meta["title"], meta["licenseName"]), (name, "CC0"))
            for item in model["buffers"] + model["images"]:
                self.assertNotIn("uri", item)

    def test_catalogue(self):
        data = json.loads((ROOT / "catalogue.json").read_text())
        for key in ("moves", "cameras", "effects"):
            self.assertTrue(all(name.isidentifier() for name in data[key]))
        self.assertIn("low_side_track", data["cameras"])
        self.assertIn("kick_high", data["moves"])
        self.assertTrue({"speed_lines", "impact_frame", "shake_strong"} <= set(data["effects"]))
        punch = data["moves"]["punch_straight"]
        self.assertGreater(punch["reach_m"], 0)
        self.assertIn(punch["freeze_frames"], range(2, 5))
        self.assertLess(punch["contact_frame"] + punch["freeze_frames"], punch["frames"])

    def test_punch(self):
        import OpenImageIO as oiio

        out = ROOT / "output"
        result = json.loads((out / "benchmark.json").read_text())
        self.assertEqual(result["blender"], "5.3.1")
        self.assertEqual(result["vrm_addon"], "4.10.7")
        self.assertEqual(result["engine"], "BLENDER_EEVEE")
        self.assertEqual(result["fps"], 24)
        self.assertTrue(result["background"])
        self.assertLessEqual(result["max_texture"], 2048)
        self.assertGreater(result["meshes"], 0)
        punch = json.loads((ROOT / "catalogue.json").read_text())["moves"]["punch_straight"]
        frames = result["frames"]
        self.assertEqual(len(frames), punch["frames"])
        contact = punch["contact_frame"] - 1
        hand = [f["hand_m"] for f in frames]
        self.assertAlmostEqual(hand[contact], punch["reach_m"], delta=0.01)
        self.assertGreater(hand[contact] - hand[0], 0.24)
        self.assertAlmostEqual(hand[0], hand[-1], delta=0.01)
        for i in range(0, len(frames), 2):
            self.assertAlmostEqual(hand[i], hand[i + 1], delta=0.001)
        for i in range(punch["freeze_frames"]):
            self.assertAlmostEqual(hand[contact], hand[contact + i], delta=0.001)
        self.assertLess(hand[contact + punch["freeze_frames"]], hand[contact] - 0.04)
        guard = None
        for i, frame in enumerate(frames, 1):
            self.assertGreater(frame["seconds"], 0)
            img = oiio.ImageBuf(str(out / f"{i:04d}.png"))
            self.assertEqual((img.spec().width, img.spec().height), (1920, 1080))
            pixels = img.get_pixels()
            self.assertGreater(pixels.std(), 0.05)
            if i == 1:
                guard = pixels
            if i == contact + 1:
                self.assertGreater(abs(pixels - guard).mean(), 0.02)
        self.assertTrue((out / "contact.png").is_file())


if __name__ == "__main__":
    unittest.main()
