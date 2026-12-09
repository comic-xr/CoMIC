import json, os, shutil, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "week5"))
import event_metrics as em  # noqa: E402
import week6_metrics as w6  # noqa: E402
from test_week5_metrics import FPS_NS, T0, pts, row, write_ann, write_clip, write_run  # noqa: E402


def det(i, delay_ms):
    return row(i, "processed", True, delay_ms)


def miss(i, delay_ms=300):
    return row(i, "processed", False, delay_ms)


class Week6MetricsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.clips = os.path.join(self.tmp, "clips")
        self.runs = os.path.join(self.tmp, "runs")
        os.makedirs(self.clips)
        for c in ("pos1", "neg1", "multi"):
            write_clip(self.clips, c, 240)
        em.clip_index.__defaults__[0].clear()  # clip cache is keyed by path; temp dirs differ, clear anyway
        self.ann = os.path.join(self.tmp, "ann.csv")
        write_ann(self.ann, [
            {"clip_id": "pos1", "session": "s1", "target": "pos", "duration_class": "0.5", "view": "stationary",
             "event_start_pts_us": pts(100), "event_end_pts_us": pts(111)},
            {"clip_id": "neg1", "session": "s1", "target": "neg", "duration_class": "", "view": "hand",
             "event_start_pts_us": "", "event_end_pts_us": ""}])

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def one(self, cid, rows, policy="P0", thr=None, rep=1, ann=None):
        write_run(self.runs, cid, policy, thr, rows, rep)
        a = ann or em.load_annotations(self.ann)
        run = [r for r in em.find_runs(self.runs) if r["clip"] == cid and r["policy"] == policy and r["repeat"] == rep][-1]
        return w6.analyze(run, a, self.clips)

    def base_rows(self, extra):
        rows = [miss(i) for i in range(0, 90, 10)]  # processed background frames give the replay origin
        return rows + extra

    def test_detection_exactly_at_deadline_is_on_time(self):
        r = self.one("pos1", self.base_rows([det(100, 1000)]))
        e = r["events"][0]
        self.assertEqual(e["response_ms"], 1000.0)
        self.assertTrue(e["on_time"])
        self.assertEqual(e["failure_class"], "on_time")

    def test_detection_just_after_deadline_is_late(self):
        r = self.one("pos1", self.base_rows([det(100, 1001)]))
        e = r["events"][0]
        self.assertTrue(e["detected"])
        self.assertFalse(e["on_time"])
        self.assertEqual(e["failure_class"], "late")
        self.assertEqual(e["miss_cause"], "scheduler")  # no event frame had a result by the deadline

    def test_miss_cause_detector_when_frame_inferred_in_time(self):
        r = self.one("pos1", self.base_rows([miss(100, 300), det(110, 1500)]), rep=2)
        e = r["events"][0]
        self.assertEqual((e["failure_class"], e["event_results_by_deadline"], e["miss_cause"]), ("late", 1, "detector"))
        s = w6.summarize([r])[0]
        self.assertEqual((s["not_on_time_detector_limited"], s["not_on_time_scheduler_limited"]), (1, 0))

    def test_multiple_detections_of_one_event_count_once(self):
        r = self.one("pos1", self.base_rows([det(102, 400), det(105, 350), det(110, 300)]))
        self.assertEqual(len(r["events"]), 1)
        e = r["events"][0]
        self.assertEqual(e["detected_frames"], 3)
        self.assertEqual(e["event_frames_processed"], 3)
        self.assertTrue(e["on_time"])
        self.assertEqual(r["false_reports"], 0)

    def test_not_preserved_vs_processed_not_recognized(self):
        dropped = [row(i, "dropped") for i in range(100, 112)]
        for d in dropped:
            d["drop_reason"] = "latest_replaced"
        r = self.one("pos1", self.base_rows(dropped))
        self.assertEqual(r["events"][0]["failure_class"], "not_preserved")
        self.assertEqual(r["drops_by_reason"], {"latest_replaced": 12})
        r2 = self.one("pos1", self.base_rows([miss(104)]), rep=2)
        self.assertTrue(r2["events"][0]["preserved"])
        self.assertEqual(r2["events"][0]["failure_class"], "processed_not_recognized")

    def test_multiple_events_in_one_clip(self):
        path = os.path.join(self.tmp, "multi.csv")
        write_ann(path, [
            {"clip_id": "multi", "session": "s1", "target": "pos", "duration_class": "0.5", "view": "stationary",
             "event_start_pts_us": pts(50), "event_end_pts_us": pts(60)},
            {"clip_id": "multi", "session": "s1", "target": "pos", "duration_class": "1.5", "view": "head_turn",
             "event_start_pts_us": pts(150), "event_end_pts_us": pts(170)}])
        ann = em.load_annotations(path, allow_multi=True)
        r = self.one("multi", [miss(i) for i in range(0, 40, 10)] + [det(55, 200), miss(160)], ann=ann)
        self.assertEqual([e["failure_class"] for e in r["events"]], ["on_time", "processed_not_recognized"])

    def test_negative_clip_repeated_reports_grouped(self):
        rows = self.base_rows([det(100, 300), det(103, 300), det(130, 300)])  # 0.125 s apart, then +1.1 s
        r = self.one("neg1", rows)
        self.assertEqual(r["events"], [])
        self.assertEqual(r["false_report_rows"], 3)
        self.assertEqual(r["false_reports"], 2)

    def test_no_detections_and_missing_timestamps(self):
        rows = [miss(i) for i in range(100, 112)]
        for x in rows:
            x["callback_ns"] = -1
        r = self.one("pos1", rows)
        self.assertFalse(r["replay_origin_found"])
        self.assertEqual(r["events"][0]["failure_class"], "replay_error")
        self.assertEqual(r["e2e_ns"], [])  # no callback time -> no end-to-end latency, never a negative one
        self.assertEqual(r["negative_latency_rows"], 0)

    def test_first_event_inference_and_protected_frames(self):
        rows = self.base_rows([det(103, 400)])
        rows[-1]["p2_dispatch_slot"] = "protected"
        r = self.one("pos1", rows, policy="P2", thr=0.003121)
        e = r["events"][0]
        # inference start of frame 103 = callback(103) + 70 ms arrival + 2 ms; first event frame = 100
        self.assertAlmostEqual(e["first_event_inference_ms"], round((3 * FPS_NS + 72_000_000) / 1e6, 1))
        self.assertEqual(e["event_frames_from_protected"], 1)
        r0 = self.one("pos1", self.base_rows([det(103, 400)]), policy="P0")
        self.assertIsNone(r0["events"][0]["event_frames_from_protected"])

    def test_latency_uses_callback_and_scheduler_arrival(self):
        r = self.one("pos1", [det(100, 250)])
        self.assertEqual(r["e2e_ns"], [250_000_000])
        self.assertEqual(r["sched_latency_ns"], [250_000_000 - 70_000_000])

    def test_lost_before_scheduler_from_stats(self):
        write_run(self.runs, "pos1", "P2", 0.003121, self.base_rows([det(100, 300)]), 1)
        st_path = os.path.join(self.runs, "pos1", "P2-t0.003121-r1", "stats.json")
        st = json.load(open(st_path))
        st.update(frames_delivered=240, offered=233)
        json.dump(st, open(st_path, "w"))
        run = em.find_runs(self.runs)[0]
        r = w6.analyze(run, em.load_annotations(self.ann), self.clips)
        self.assertEqual(r["lost_before_scheduler"], 7)
        self.assertEqual(w6.summarize([r])[0]["lost_before_scheduler"], 7)

    def test_summary_repeats_protected_and_na(self):
        for rep, extra in ((1, [det(100, 400)]), (2, [det(100, 1500)]), (3, [miss(101)])):
            write_run(self.runs, "pos1", "P0", None, self.base_rows(extra), rep)
        p2 = self.base_rows([det(100, 300)])
        p2[-1]["p2_slot"] = "protected"
        p2[0]["p2_slot"] = "protected"
        write_run(self.runs, "pos1", "P2", 0.003121, p2, 1)
        ann = em.load_annotations(self.ann)
        res = [w6.analyze(r, ann, self.clips) for r in em.find_runs(self.runs)]
        s = {x["policy"]: x for x in w6.summarize(res)}
        self.assertEqual(s["P0"]["on_time"], 1)
        self.assertEqual(s["P0"]["event_runs"], 3)
        self.assertEqual(s["P0"]["on_time_recall_by_repeat"], [1.0, 0.0, 0.0])
        self.assertEqual((s["P0"]["late"], s["P0"]["processed_not_recognized"]), (1, 1))
        self.assertIsNone(s["P0"]["protected_admissions"])  # N/A, never 0
        self.assertEqual((s["P2"]["protected_admissions"], s["P2"]["protected_in_event"]), (2, 1))
        pc = w6.per_clip(res)
        self.assertEqual(pc[0]["P0_on_time"], "1/3")
        self.assertEqual(pc[0]["P1_on_time"], "")  # policy not run -> blank, not 0

    def test_main_expect_runs(self):
        write_run(self.runs, "pos1", "P0", None, self.base_rows([det(100, 400)]), 1)
        out = os.path.join(self.tmp, "out")
        self.assertEqual(w6.main([self.ann, self.clips, self.runs, out, "--expect-runs", "1"]), 1)  # P1, P2 missing
        for p, t in (("P1", None), ("P2", 0.003121)):
            write_run(self.runs, "pos1", p, t, self.base_rows([det(100, 400)]), 1)
        self.assertEqual(w6.main([self.ann, self.clips, self.runs, out, "--expect-runs", "1"]), 0)
        for f in ("week6_metrics.json", "summary.csv", "per_run.csv", "per_event.csv", "per_clip.csv"):
            self.assertTrue(os.path.isfile(os.path.join(out, f)), f)
        with open(os.path.join(out, "week6_metrics.json")) as fh:
            self.assertEqual(len(json.load(fh)["summary"]), 3)


if __name__ == "__main__":
    unittest.main()
