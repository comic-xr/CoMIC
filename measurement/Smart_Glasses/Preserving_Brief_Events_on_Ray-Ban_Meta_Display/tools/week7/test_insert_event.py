import json, os, sys, tempfile, unittest
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import insert_event as ie  # noqa: E402

SC = b"\x00\x00\x00\x01"


def nal(t, first=1, body=b"\x11\x22"):
    # 2-byte NAL header (type in bits 1..6 of byte 0), then a payload byte whose MSB is first_slice_segment_in_pic_flag
    return SC + bytes([t << 1, 1, 0x80 if first else 0x00]) + body


class AccessUnitSplit(unittest.TestCase):
    def test_header_run_stays_with_its_picture(self):
        es = nal(32) + nal(33) + nal(34) + nal(19) + nal(1) + nal(1)
        au = ie.split_access_units(es)
        self.assertEqual(len(au), 3)
        self.assertEqual(au[0], nal(32) + nal(33) + nal(34) + nal(19))
        self.assertEqual(au[1], nal(1))

    def test_second_slice_does_not_start_a_picture(self):
        es = nal(19) + nal(19, first=0) + nal(1) + nal(1, first=0) + nal(1)
        self.assertEqual(len(ie.split_access_units(es)), 3)  # IDR (2 slices) | TRAIL (2 slices) | TRAIL
        self.assertEqual([len(a) for a in ie.split_access_units(es)], [len(nal(19)) * 2, len(nal(1)) * 2, len(nal(1))])

    def test_suffix_sei_stays_with_current_picture(self):
        es = nal(19) + nal(40) + nal(1)
        au = ie.split_access_units(es)
        self.assertEqual(au[0], nal(19) + nal(40))

    def test_total_bytes_preserved(self):
        es = nal(32) + nal(33) + nal(34) + nal(39) + nal(19) + nal(1) + nal(35) + nal(1)
        self.assertEqual(b"".join(ie.split_access_units(es)), es)


class Composite(unittest.TestCase):
    def test_box_inside_is_still_outside_is_base(self):
        base = np.zeros((100, 80, 3), np.uint8)
        still = np.full((100, 80, 3), 200, np.uint8)
        out = ie.composite(base, still, [20, 20, 60, 80], feather=6)
        self.assertEqual(int(out[50, 40, 0]), 200)          # deep inside the box
        self.assertEqual(int(out[5, 5, 0]), 0)               # far outside
        self.assertEqual(int(out[50, 5, 0]), 0)              # left of the box, beyond the feather
        edge = int(out[50, 20, 0])
        self.assertTrue(0 < edge < 200)                      # the edge is blended, not a hard cut

    def test_zero_feather_is_hard_box(self):
        base = np.zeros((40, 40, 3), np.uint8); still = np.full((40, 40, 3), 255, np.uint8)
        out = ie.composite(base, still, [10, 10, 30, 30], feather=0)
        self.assertEqual(int(out[20, 20, 0]), 255); self.assertEqual(int(out[5, 5, 0]), 0)
        self.assertEqual(int(out[10, 10, 0]), 255); self.assertEqual(int(out[9, 10, 0]), 0)


class PlanAndSegments(unittest.TestCase):
    PLAN = {"modes": ["full_frame", "composite_box"], "frames": [6, 12, 24, 36],
            "bases": [{"clip": "live-1", "first": 5, "count": 20}, {"clip": "live-2", "first": 0, "count": 20}]}

    def test_spec_count_and_unique_ids(self):
        specs = ie.clip_specs(self.PLAN)
        self.assertEqual(len(specs), 2 * (1 + 2 * 2 * 4))
        self.assertEqual(len({s["clip_id"] for s in specs}), len(specs))
        self.assertEqual(sum(1 for s in specs if s["mode"] == "reencode_only"), 2)

    def test_segment_recorded_timing_rebases_offsets_and_keeps_pts(self):
        recs = [{"idx": i, "offset_ns": 1000 + i * 41_000_000, "pts_us": 5_000_000 + i * 41_666, "w": 4, "h": 4, "data": b"x"} for i in range(30)]
        seg = ie.segment(recs, {"first": 5, "count": 10}, "recorded")
        self.assertEqual(len(seg), 10)
        self.assertEqual(seg[0]["offset_ns"], 0)
        self.assertEqual(seg[3]["offset_ns"], 3 * 41_000_000)
        self.assertEqual(seg[0]["pts_us"], recs[5]["pts_us"])
        self.assertNotIn("data", seg[0])
        self.assertIn("data", recs[0])                        # the input records are not modified


    def test_regular_grid_makes_frame_counts_exact_durations(self):
        recs = [{"idx": i, "offset_ns": i * i * 1_000_000, "pts_us": 5_000_000 + i * 41_666, "w": 4, "h": 4, "data": b"x"} for i in range(200)]  # jittery
        seg = ie.segment(recs, {"first": 10, "count": 150})            # default timing
        for n, ms in ((6, 250), (12, 500), (24, 1000), (36, 1500)):
            self.assertEqual((seg[60 + n]["offset_ns"] - seg[60]["offset_ns"]) // 1_000_000, ms)
        self.assertEqual(seg[0]["offset_ns"], 0)
        self.assertEqual(seg[24]["offset_ns"], 1_000_000_000)
        self.assertEqual(seg[7]["pts_us"], recs[17]["pts_us"])          # pts (frame identity) is untouched


class ClipRoundTrip(unittest.TestCase):
    def test_write_then_read_clip(self):
        recs = [{"offset_ns": i * 41_000_000, "pts_us": 100 + i, "w": 504, "h": 896} for i in range(5)]
        units = [bytes([i]) * (10 + i) for i in range(5)]
        with tempfile.TemporaryDirectory() as t:
            ie.write_clip(os.path.join(t, "c"), "c", recs, units, "n", "abc")
            back = ie.ct.read_clip(os.path.join(t, "c"), with_data=True)
            man = json.load(open(os.path.join(t, "c", "manifest.json")))
        self.assertEqual([r["pts_us"] for r in back], [100 + i for i in range(5)])
        self.assertEqual([r["data"] for r in back], units)
        self.assertEqual(man["frame_count"], 5); self.assertEqual(man["source"], "insert"); self.assertFalse(any(r["config"] for r in back))

    def test_psnr(self):
        a = np.zeros((8, 8, 3), np.uint8)
        self.assertEqual(ie.psnr(a, a), 99.0)
        self.assertLess(ie.psnr(a, a + 10), 40.0)


if __name__ == "__main__":
    unittest.main()


class PhotoLoad(unittest.TestCase):
    def test_exif_rotation_is_honoured(self):
        from PIL import Image
        a = np.zeros((40, 20, 3), np.uint8); a[:20] = 255   # portrait, top half white
        im = Image.fromarray(a); ex = im.getexif(); ex[0x0112] = 3  # stored upside down
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.jpg"); im.save(p, exif=ex, quality=100)
            out = ie.load_photo(p)
        self.assertLess(out[:10].mean(), 60); self.assertGreater(out[-10:].mean(), 190)
