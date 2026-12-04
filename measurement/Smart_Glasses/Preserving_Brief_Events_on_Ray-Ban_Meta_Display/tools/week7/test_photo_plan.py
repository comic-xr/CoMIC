"""Tests for photo_plan.py on SYNTHETIC images and a temporary clips root."""
import json, os, sys, tempfile, unittest
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_plan as pp


def scene(seed=1, h=896, w=504):
    return (np.random.RandomState(seed).rand(h, w, 3) * 60 + 80).astype(np.uint8)


class T(unittest.TestCase):
    def test_box_found_with_margin(self):
        s = scene(); b = s.copy(); b[300:640, 180:260] = (30, 160, 60)
        box, st = pp.find_box(b, s)
        self.assertTrue(box[0] <= 180 and box[2] >= 260 and box[1] <= 300 and box[3] >= 640)
        self.assertLess(box[2] - box[0], 80 + 30)       # margin 8 %, not a huge box
        self.assertGreater(st["changed_in_box_frac"], 0.95)

    def test_refuses_identical_global_change_and_edge(self):
        s = scene(); b = s.copy(); b[300:640, 180:260] = 255
        for bad_a, bad_b in ((s, s), ((s.astype(np.int16) + 45).clip(0, 255).astype(np.uint8), s)):
            with self.assertRaises(ValueError):
                pp.find_box(bad_a, bad_b)
        e = s.copy(); e[300:640, 0:60] = 255
        with self.assertRaises(ValueError):
            pp.find_box(e, s)

    def test_refuses_two_far_apart_changes(self):
        s = scene(); b = s.copy(); b[50:130, 20:100] = 255; b[760:840, 380:460] = 255
        with self.assertRaises(ValueError):
            pp.find_box(b, s)   # one box spanning both would be mostly empty: refused by the fill check


    def test_make_writes_a_plan_with_the_box_and_footage_size(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            root = os.path.join(d, "clips", "base"); os.makedirs(root)
            json.dump({"width": 504, "height": 896}, open(os.path.join(root, "manifest.json"), "w"))
            # a landscape 'photo' pair: centre-crop to 9:16 keeps the middle strip, the bottle is in it
            s = (np.random.RandomState(2).rand(1500, 2000, 3) * 60 + 80).astype(np.uint8); b = s.copy(); b[500:1100, 950:1050] = (200, 40, 40)
            Image.fromarray(b).save(os.path.join(d, "bottle.png")); Image.fromarray(s).save(os.path.join(d, "control.png"))
            plan = {"dataset": "x", "clips_root": os.path.join(d, "clips"), "bases": [{"clip": "base", "first": 0, "count": 150}], "frames": [6], "modes": ["full_frame"], "sources": {}}
            json.dump(plan, open(os.path.join(d, "plan.json"), "w"))
            box, st = pp.make(os.path.join(d, "plan.json"), os.path.join(d, "bottle.png"), os.path.join(d, "control.png"), os.path.join(d, "out.json"))
            out = json.load(open(os.path.join(d, "out.json")))
            self.assertEqual(out["dataset"], "w7_insertion_photo_v1")
            self.assertEqual(out["sources"]["bottle"]["box"], box)
            self.assertEqual(out["sources"]["control"]["box"], box)
            self.assertEqual(st["frame_wh"], [504, 896])
            self.assertTrue(os.path.isabs(out["sources"]["bottle"]["image"]))

    def test_align_control_recovers_a_shift(self):
        rng = np.random.RandomState(3)
        base = (rng.rand(896, 504, 3) * 40 + 90).astype(np.uint8)
        base[600:640, 50:450] = 20            # a "table edge" gives the aligner structure
        base[700:760, 60:200] = (200, 60, 60)
        shifted = np.roll(np.roll(base, 20, axis=0), -9, axis=1)   # content moved down 20, left 9
        out, (dx, dy), cc = pp.align_control(base, shifted, None, None)
        self.assertLess(abs(dx - (-9)), 1.5)
        self.assertLess(abs(dy - 20), 1.5)
        self.assertLess(np.abs(out[100:800, 50:450].astype(int) - base[100:800, 50:450].astype(int)).mean(), 6)

if __name__ == "__main__":
    unittest.main()