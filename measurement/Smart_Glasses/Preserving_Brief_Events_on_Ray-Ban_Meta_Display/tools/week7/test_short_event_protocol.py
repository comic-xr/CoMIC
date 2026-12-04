import csv, json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import short_event_protocol as sp  # noqa: E402


class PlanTests(unittest.TestCase):
    def test_plan_shape_and_determinism(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = os.path.join(d, "a.csv"), os.path.join(d, "b.csv")
            ra, rb = sp.plan(a, 692), sp.plan(b, 692)
            self.assertEqual(ra, rb)
            self.assertEqual(len(ra), 30)
            self.assertEqual(sum(r["target"] == "pos" for r in ra), 24)
            for s in sp.SESSIONS:  # every duration x view exactly once per session
                pos = [(r["target_duration_s"], r["view"]) for r in ra if r["session"] == s and r["target"] == "pos"]
                self.assertEqual(sorted(pos), sorted((d_, v) for d_ in sp.DURATIONS for v in sp.VIEWS))
            self.assertTrue(all(r["role"] == ("development" if r["session"] == "S1" else "held-out") for r in ra))


class ValidateTests(unittest.TestCase):
    def _clip(self, root, cid, frames=720, dur_s=30.0, truncated=False):
        os.makedirs(os.path.join(root, cid))
        json.dump({"frame_count": frames, "duration_ns": int(dur_s * 1e9), "truncated": truncated}, open(os.path.join(root, cid, "manifest.json"), "w"))

    def test_validate_flags_long_event_and_accepts_complete_set(self):
        with tempfile.TemporaryDirectory() as d:
            ann = os.path.join(d, "ann.csv")
            rows = []
            n = 0
            for s in sp.SESSIONS:
                for dur in sp.DURATIONS:
                    for v in sp.VIEWS:
                        n += 1
                        cid = "c%d" % n
                        self._clip(d, cid)
                        start = 10_000_000
                        rows.append({"clip_id": cid, "session": s, "target": "pos", "duration_class": dur, "view": v,
                                     "event_start_pts_us": start, "event_end_pts_us": start + int(dur * 1e6)})
            with open(ann, "w", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
            self.assertTrue(sp.validate(ann, d))
            rows[0]["event_end_pts_us"] = rows[0]["event_start_pts_us"] + 3_000_000  # a "0.25 s" event visible 3 s
            with open(ann, "w", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
            self.assertFalse(sp.validate(ann, d))


if __name__ == "__main__":
    unittest.main()
