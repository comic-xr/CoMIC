import csv, json, os, struct, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import calibrate, clip_tool, event_metrics as em

FPS_NS = 41_666_667
PTS0 = 1_000_000


def write_clip(root, cid, n):
    d = os.path.join(root, cid)
    os.makedirs(d)
    with open(os.path.join(d, "frames.rbf"), "wb") as f:
        f.write(b"RBCLIP01")
        for i in range(n):
            data = b"\x00\x00\x00\x01" + bytes([2, 1]) + bytes(10)
            f.write(struct.pack(">qqbiii", i * FPS_NS, PTS0 + i * 41_667, 0, 504, 896, len(data)) + data)
    with open(os.path.join(d, "manifest.json"), "w") as f:
        json.dump({"clip_id": cid, "frame_count": n}, f)


def pts(i):
    return PTS0 + i * 41_667


def write_run(root, cid, policy, thr, rows, rep=1):
    name = policy + (f"-t{thr:.6f}" if thr is not None else "") + f"-r{rep}"
    d = os.path.join(root, cid, name)
    os.makedirs(os.path.join(d, "frame_events"))
    with open(os.path.join(d, "stats.json"), "w") as f:
        json.dump({"clip": cid, "policy": policy, "threshold": thr, "repeat": rep}, f)
    with open(os.path.join(d, "frame_events", "x.jsonl"), "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")


T0 = 5_000_000_000


def row(i, outcome="dropped", detected=None, result_delay_ms=None, change=None, slot=None):
    cb = T0 + i * FPS_NS
    r = {"pts_us": pts(i), "callback_ns": cb, "arrival_ns": cb + 70_000_000, "outcome": outcome, "detected": detected,
         "result_ns": None, "inference_start_ns": None, "dispatch_ns": None, "feature_cpu_ns": 3_800_000,
         "sched_ns": 50_000, "owned_images": 4, "pixel_bytes": 8_000_000, "change_score": change, "p2_slot": slot}
    if outcome == "processed":
        r["dispatch_ns"] = r["arrival_ns"] + 1_000_000
        r["inference_start_ns"] = r["dispatch_ns"] + 1_000_000
        r["result_ns"] = cb + result_delay_ms * 1_000_000
    return r


def write_ann(path, rows):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, ["clip_id", "session", "target", "duration_class", "view", "event_start_pts_us", "event_end_pts_us"])
        w.writeheader()
        for r in rows:
            w.writerow(r)


class Week5MetricsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.clips = os.path.join(self.tmp, "clips")
        self.runs = os.path.join(self.tmp, "runs")
        os.makedirs(self.clips)
        write_clip(self.clips, "pos1", 240)
        write_clip(self.clips, "neg1", 240)
        self.ann = os.path.join(self.tmp, "ann.csv")
        write_ann(self.ann, [
            {"clip_id": "pos1", "session": "s1", "target": "pos", "duration_class": "0.5", "view": "stationary",
             "event_start_pts_us": pts(100), "event_end_pts_us": pts(111)},
            {"clip_id": "neg1", "session": "s1", "target": "neg", "duration_class": "", "view": "hand",
             "event_start_pts_us": "", "event_end_pts_us": ""}])

    def test_clip_reader_and_info(self):
        fr = clip_tool.read_clip(os.path.join(self.clips, "pos1"))
        self.assertEqual(len(fr), 240)
        self.assertEqual(fr[100]["pts_us"], pts(100))

    def test_on_time_late_missed_and_false_reports(self):
        # pos1: first event frame 100 has no row (never reached the scheduler); frame 103 detected 300 ms after ITS
        # callback -> 3 frames (125 ms) + 300 ms after the first event frame's arrival = on time.
        rows = [row(i) for i in range(240) if i != 100]
        rows[102] = row(103, "processed", True, 300)
        rows[150] = row(151, "processed", True, 200)  # outside the event -> false report
        write_run(self.runs, "pos1", "P0", None, rows)
        nrows = [row(i) for i in range(240)]
        nrows[10] = row(10, "processed", True, 100)
        nrows[15] = row(15, "processed", True, 100)   # 208 ms after the previous report -> grouped
        nrows[40] = row(40, "processed", True, 100)   # > 0.5 s later -> new report
        write_run(self.runs, "neg1", "P0", None, nrows)
        results, summary = em.evaluate(self.ann, self.clips, self.runs)
        s = summary[0]
        self.assertEqual((s["events"], s["on_time"], s["missed"]), (1, 1, 0))
        ev = [e for r in results for e in r["events"]][0]
        self.assertAlmostEqual(ev["response_ms"], 3 * FPS_NS / 1e6 + 300, delta=0.2)
        self.assertEqual(s["false_reports"], 3)          # 1 in pos1 + 2 grouped in neg1
        self.assertEqual(s["false_reports_in_neg_clips"], 2)
        self.assertAlmostEqual(s["neg_clip_minutes"], 239 * FPS_NS / 60e9, places=3)

    def test_late_detection_is_not_on_time(self):
        rows = [row(i) for i in range(240)]
        rows[110] = row(110, "processed", True, 700)  # 10 frames (417 ms) + 700 ms > 1 s
        write_run(self.runs, "pos1", "P2", 0.05, rows)
        write_run(self.runs, "neg1", "P2", 0.05, [row(i) for i in range(240)])
        _, summary = em.evaluate(self.ann, self.clips, self.runs)
        s = summary[0]
        self.assertEqual((s["detected"], s["on_time"], s["late"], s["missed"]), (1, 0, 1, 0))

    def test_missed_event(self):
        write_run(self.runs, "pos1", "P1", None, [row(i) for i in range(240)])
        write_run(self.runs, "neg1", "P1", None, [row(i) for i in range(240)])
        _, summary = em.evaluate(self.ann, self.clips, self.runs)
        self.assertEqual((summary[0]["missed"], summary[0]["on_time_recall"]), (1, 0.0))

    def _split(self):
        p = os.path.join(self.tmp, "split.json")
        with open(p, "w") as f:
            json.dump({"development": ["pos1", "neg1"], "test": ["test1"]}, f)
        return p

    def test_candidates_and_select_rule(self):
        score_root = os.path.join(self.tmp, "score")
        for cid in ("pos1", "neg1"):
            write_run(score_root, cid, "P0", None, [row(i, change=float(i % 100)) for i in range(240)])
        cand = calibrate.candidates(self.ann, self._split(), self.clips, score_root)
        self.assertEqual(cand["scored_frames"], 480)
        vals = sorted([i % 100 for i in range(240)] * 2)
        self.assertAlmostEqual(cand["candidates"]["p70"], calibrate.pct(vals, 0.70) / 255.0)
        cpath = os.path.join(self.tmp, "cand.json")
        with open(cpath, "w") as f:
            json.dump(cand, f)
        calib = os.path.join(self.tmp, "calib")
        thr = {k: round(v, 6) for k, v in cand["candidates"].items()}
        for k, t in thr.items():
            prow = [row(i) for i in range(240)]
            if k != "p70":  # only p85/p95 detect the event on time
                prow[105] = row(105, "processed", True, 200)
            write_run(calib, "pos1", "P2", t, prow)
            nrow = [row(i) for i in range(240)]
            if k == "p85":
                nrow[50] = row(50, "processed", True, 100)  # p85 has a false report -> p95 wins the tie
            write_run(calib, "neg1", "P2", t, nrow)
        res = calibrate.select(self.ann, self._split(), self.clips, calib, cpath)
        self.assertEqual(res["p2_threshold_candidate"], "p95")
        self.assertEqual(res["table"][0]["on_time"], 1)

    def test_select_refuses_test_clips(self):
        write_clip(self.clips, "test1", 10)
        calib = os.path.join(self.tmp, "calib")
        write_run(calib, "test1", "P2", 0.1, [row(i) for i in range(10)])
        cpath = os.path.join(self.tmp, "cand.json")
        with open(cpath, "w") as f:
            json.dump({"candidates": {"p70": 0.1}}, f)
        with self.assertRaises(SystemExit):
            calibrate.select(self.ann, self._split(), self.clips, calib, cpath)

    def test_duplicate_clip_rejected_without_allow_multi(self):
        write_ann(self.ann, [
            {"clip_id": "pos1", "session": "s", "target": "pos", "duration_class": "0.5", "view": "stationary",
             "event_start_pts_us": pts(1), "event_end_pts_us": pts(2)},
            {"clip_id": "pos1", "session": "s", "target": "pos", "duration_class": "0.5", "view": "stationary",
             "event_start_pts_us": pts(5), "event_end_pts_us": pts(6)}])
        with self.assertRaises(ValueError):
            em.load_annotations(self.ann)
        self.assertEqual(len(em.load_annotations(self.ann, allow_multi=True)["pos1"]["events"]), 2)


if __name__ == "__main__":
    unittest.main()
