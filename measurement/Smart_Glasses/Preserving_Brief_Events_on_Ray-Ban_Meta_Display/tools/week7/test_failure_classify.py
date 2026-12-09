import csv, io, json, os, struct, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import failure_classify as fc  # noqa: E402
import paired_clip_report as pr  # noqa: E402

HDR = struct.Struct(">qqbiii")
FRAME_NS = 41_666_667
T0 = 5_000_000_000_000
N = 120
EV = (30, 50)  # first / last event frame index
PTS = lambda i: 1_000_000 + i * 41_667  # noqa: E731


def write_clip(root, clip):
    d = os.path.join(root, clip); os.makedirs(d)
    with open(os.path.join(d, "frames.rbf"), "wb") as f:
        f.write(b"RBCLIP01")
        for i in range(N):
            f.write(HDR.pack(i * FRAME_NS, PTS(i), 0, 504, 896, 4) + b"abcd")


def make_fixture(tmp):
    """Four clips x P0/P1/P2, one repeat each, every outcome class on purpose.
    c1 recognisable (offline) frames 32, 40 | c2 none in the window (frame 100 only) | c3 like c2 but the reference has no rows for frames 31-33
    c4 recognisable frame 32 and the runtime detector disagrees."""
    clips, runs, refs = os.path.join(tmp, "clips"), os.path.join(tmp, "runs"), os.path.join(tmp, "ref")
    recog = {"c1": {32, 40}, "c2": {100}, "c3": {100}, "c4": {32}}
    ann = io.StringIO(); w = csv.writer(ann)
    w.writerow(["clip_id", "session", "target", "duration_class", "view", "event_start_pts_us", "event_end_pts_us"])
    for c in recog:
        write_clip(clips, c)
        w.writerow([c, "S1", "pos", "0.5", "stationary", PTS(EV[0]), PTS(EV[1])])
        os.makedirs(os.path.join(refs, c))
        with open(os.path.join(refs, c, "reference.jsonl"), "w") as f:
            for i in range(N):
                if c == "c3" and 31 <= i <= 33:
                    continue
                f.write(json.dumps({"clip": c, "idx": i, "pts_us": PTS(i), "detected": i in recog[c], "score": 0.6 if i in recog[c] else None}) + "\n")
    # behaviour per (clip, policy): (processed frame, runtime detected, result delay after its callback in ms) or None = recognisable frames dropped
    beh = {("c1", "P0"): (32, True, 260), ("c1", "P1"): None, ("c1", "P2"): (32, True, 1500),
           ("c2", "P0"): (31, False, 250), ("c2", "P1"): (31, False, 250), ("c2", "P2"): (31, False, 250),
           ("c3", "P0"): (35, False, 250), ("c3", "P1"): (35, False, 250), ("c3", "P2"): (35, False, 250),
           ("c4", "P0"): (32, False, 250), ("c4", "P1"): (32, False, 250), ("c4", "P2"): (32, False, 250)}
    for (c, p), b in beh.items():
        rd = os.path.join(runs, c, f"{p}-r1"); os.makedirs(os.path.join(rd, "frame_events"))
        rows = []
        for i in range(N):
            cb = T0 + i * FRAME_NS
            r = {"pts_us": PTS(i), "callback_ns": cb, "arrival_ns": cb + 1000, "outcome": "dropped", "drop_reason": "latest_replaced",
                 "inference_start_ns": None, "result_ns": None, "detected": None, "confidence": None, "inference_ms": None, "dispatch_ns": None}
            if b and i == b[0]:
                r.update({"outcome": "processed", "drop_reason": None, "inference_start_ns": cb + 10_000_000, "dispatch_ns": cb + 5_000_000,
                          "result_ns": cb + b[2] * 1_000_000, "detected": b[1], "confidence": 0.6 if b[1] else None, "inference_ms": 230.0})
            rows.append(r)
        with open(os.path.join(rd, "frame_events", "s.jsonl"), "w") as f:
            f.write("\n".join(json.dumps(r) for r in rows) + "\n")
        json.dump({"clip": c, "policy": p, "repeat": 1, "order": 1, "frames_delivered": N, "offered": N, "dispatched": 1 if b else 0,
                   "max_replay_lateness_ns": 1_000_000, "git_commit": "test"}, open(os.path.join(rd, "stats.json"), "w"))
    ann_path = os.path.join(tmp, "ann.csv"); open(ann_path, "w").write(ann.getvalue())
    return ann_path, clips, runs, refs


class FailureClassify(unittest.TestCase):
    def test_every_class_is_assigned_by_its_rule(self):
        with tempfile.TemporaryDirectory() as t:
            ann, clips, runs, refs = make_fixture(t)
            out = os.path.join(t, "out")
            self.assertEqual(fc.main([ann, clips, runs, refs, out]), 0)
            rows = {(r["clip"], r["policy"]): r for r in csv.DictReader(open(os.path.join(out, "failure_classification.csv")))}
            cls = {k: v["class"] for k, v in rows.items()}
            self.assertEqual(cls[("c1", "P0")], "on_time")
            self.assertEqual(cls[("c1", "P1")], "scheduler_selection")
            self.assertEqual(cls[("c1", "P2")], "late_detection")
            for p in ("P0", "P1", "P2"):
                self.assertEqual(cls[("c2", p)], "detector_limitation")
                self.assertEqual(cls[("c3", p)], "uncertain")
                self.assertEqual(cls[("c4", p)], "reference_runtime_mismatch")
            self.assertEqual(rows[("c1", "P1")]["recognisable_window_drop_reasons"], "latest_replaced=2")
            self.assertEqual(rows[("c1", "P0")]["on_time"], "True")
            summ = json.load(open(os.path.join(out, "failure_summary.json")))
            ag = summ["reference_runtime_agreement"]
            # processed frames: c1 P0 (agree det), c1 P2 (agree det), c2 x3 (agree no), c3 x3 (agree no), c4 x3 (ref yes, runtime no)
            self.assertEqual(ag["ref_detected_runtime_detected"], 2)
            self.assertEqual(ag["ref_detected_runtime_not"], 3)
            self.assertEqual(ag["neither"], 6)

    def test_paired_report_counts(self):
        with tempfile.TemporaryDirectory() as t:
            ann, clips, runs, refs = make_fixture(t)
            out = os.path.join(t, "out")
            self.assertEqual(pr.main([ann, clips, runs, refs, out]), 0)
            ver = json.load(open(os.path.join(out, "verification.json")))
            self.assertEqual(ver["totals"]["P0"]["on_time"], 1)
            self.assertEqual(ver["totals"]["P1"]["on_time"], 0)
            self.assertEqual(ver["totals"]["P2"]["on_time"], 0)
            self.assertEqual((ver["totals"]["P0"]["detected"], ver["totals"]["P1"]["detected"], ver["totals"]["P2"]["detected"]), (1, 0, 1))
            self.assertEqual(ver["events"], 4)
            paired = {r["clip"]: r for r in csv.DictReader(open(os.path.join(out, "per_event_paired.csv")))}
            self.assertEqual(paired["c1"]["P0_on_time_by_repeat"], "1")
            self.assertEqual(paired["c1"]["P2_detected_by_repeat"], "1")
            self.assertEqual(paired["c1"]["P2_minus_P0_on_time"], "-1")


if __name__ == "__main__":
    unittest.main()
