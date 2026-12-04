import csv, json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_labels
from test_week5_metrics import write_clip, pts, FPS_NS


class MakeLabelsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.clips = os.path.join(self.tmp, "clips")
        self.ref = os.path.join(self.tmp, "ref")
        os.makedirs(self.clips)
        write_clip(self.clips, "pos1", 480)
        write_clip(self.clips, "pos2", 480)
        write_clip(self.clips, "neg1", 480)
        os.makedirs(os.path.join(self.ref, "pos1"))
        os.makedirs(os.path.join(self.ref, "neg1"))
        with open(os.path.join(self.ref, "pos1", "reference.jsonl"), "w") as f:
            for i in range(480):
                f.write(json.dumps({"idx": i, "pts_us": pts(i), "offset_ms": i * FPS_NS / 1e6, "detected": i in (245, 250, 400)}) + "\n")
        with open(os.path.join(self.ref, "neg1", "reference.jsonl"), "w") as f:
            for i in range(480):
                f.write(json.dumps({"idx": i, "pts_us": pts(i), "offset_ms": i * FPS_NS / 1e6, "detected": i == 100}) + "\n")
        self.log = os.path.join(self.tmp, "log.csv")
        cw = 1_000_000
        rows = [  # cue at 10.0 s .. 10.5 s of clip time
            {"n": 1, "clip_id": "pos1", "session": "S1", "target": "pos", "duration_class": "0.5", "view": "stationary",
             "clip_created_wall_ms": cw, "cue_in_ms": cw + 10_000, "cue_out_ms": cw + 10_500},
            {"n": 2, "clip_id": "pos2", "session": "S1", "target": "pos", "duration_class": "1.5", "view": "head_turn",
             "clip_created_wall_ms": cw, "cue_in_ms": cw + 5_000, "cue_out_ms": cw + 6_500},
            {"n": 3, "clip_id": "neg1", "session": "S1", "target": "neg", "duration_class": "", "view": "hand",
             "clip_created_wall_ms": cw, "cue_in_ms": "", "cue_out_ms": ""}]
        with open(self.log, "w", newline="") as fh:
            w = csv.DictWriter(fh, list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)

    def test_propose_and_apply(self):
        out = os.path.join(self.tmp, "labels")
        prop = {r["clip_id"]: r for r in make_labels.propose(self.log, self.clips, self.ref, out)}
        # pos1: hits 245 and 250 are inside [9 s, 12.5 s] (idx 216..300); 400 is outside -> noted
        self.assertEqual((prop["pos1"]["label_source"], prop["pos1"]["start_idx"], prop["pos1"]["end_idx"]), ("detector", 245, 250))
        self.assertIn("outside", prop["pos1"]["note"])
        # pos2: no reference -> cue frames (5.0 s = idx 120, 6.5 s = idx 156)
        self.assertEqual((prop["pos2"]["label_source"], prop["pos2"]["start_idx"], prop["pos2"]["end_idx"]), ("cue", 120, 156))
        self.assertIn("NEGATIVE", prop["neg1"]["note"])
        corr = os.path.join(self.tmp, "corr.csv")
        with open(corr, "w") as f:
            f.write("clip_id,start_idx,end_idx,status\npos1,240,262,\npos2,,,reject\n")
        ann = os.path.join(self.tmp, "ann.csv")
        rows = {r["clip_id"]: r for r in make_labels.apply(os.path.join(out, "proposed.csv"), corr, self.clips, ann)}
        self.assertNotIn("pos2", rows)
        self.assertEqual((rows["pos1"]["event_start_pts_us"], rows["pos1"]["event_end_pts_us"]), (pts(240), pts(262)))
        self.assertEqual(rows["neg1"]["event_start_pts_us"], "")


if __name__ == "__main__":
    unittest.main()
