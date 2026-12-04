"""Tests for coco_event_metrics.py on a tiny SYNTHETIC fixture (hand-computed expectations)."""
import json, os, tempfile, unittest
import coco_event_metrics as m

MS = 1_000_000

def make_run(root, policy, run, processed_frames, detect_frames):
    """Workload: frames 0..9. Events: id1 = frames 2,3 (0.5s class), id2 = frames 6,7,8 (1.5s class). 1 ms spacing is irrelevant."""
    d = os.path.join(root, "run%d-%s" % (run, policy)); os.makedirs(os.path.join(d, "frame_events"))
    ev = {2: 1, 3: 1, 6: 2, 7: 2, 8: 2}
    truth = [{"frame_index": i, "pts_us": i * 1000, "arrival_offset_ns": i * 40 * MS, "image_id": "A" if ev.get(i) == 1 else ("B" if ev.get(i) == 2 else "C"),
              "bottle_present": i in ev, "event_id": ev.get(i, 0), "duration_class": {1: "0.5s", 2: "1.5s"}.get(ev.get(i), "none")} for i in range(10)]
    open(os.path.join(d, "truth.jsonl"), "w").write("".join(json.dumps(t) + "\n" for t in truth))
    open(os.path.join(d, "inputs.jsonl"), "w").write("".join(json.dumps({"frame_index": i, "pixel_crc": 7, "lateness_ns": run * 1000 + i}) + "\n" for i in range(10)))
    rows = []
    for i in range(10):
        arr = i * 40 * MS
        r = {"pts_us": i * 1000, "arrival_ns": arr, "admission": "dispatched", "depth_at_arrival": 0, "outcome": "dropped", "drop_reason": "latest_replaced" if policy == "P0" else "queue_full",
             "dispatch_ns": None, "inference_start_ns": None, "result_ns": None}
        if i in processed_frames:
            r.update(outcome="processed", drop_reason=None, dispatch_ns=arr + 10 * MS, inference_start_ns=arr + 11 * MS, result_ns=arr + (1100 * MS if i == 8 else 300 * MS),
                     inference_ms=200.0, convert_ms=50.0, detected=i in detect_frames, confidence=0.9 if i in detect_frames else None)
        rows.append(r)
    open(os.path.join(d, "frame_events", "p-session1-1.jsonl"), "w").write("".join(json.dumps(r) + "\n" for r in rows))
    open(os.path.join(d, "reference.json"), "w").write(json.dumps({"image_id": "A", "detected": True}) + "\n" + json.dumps({"image_id": "B", "detected": False}) + "\n" + json.dumps({"image_id": "C", "detected": False}) + "\n")
    json.dump({"policy": policy, "run": run}, open(os.path.join(d, "env.json"), "w"))
    return d

class T(unittest.TestCase):
    def test_event_metrics(self):
        with tempfile.TemporaryDirectory() as root:
            d = make_run(root, "P0", 1, processed_frames={0, 3, 8}, detect_frames={3, 8})
            r = m.analyze_run(d)
            e1, e2 = r["events"]
            self.assertTrue(e1["preserved"] and e1["detected"] and e1["on_time"])   # frame 3 processed, detected, 300 ms after frame 2 arrival? (result 120+300-80=340 ms)
            self.assertEqual(e1["frames_reaching_inference"], 1)
            self.assertTrue(e2["preserved"] and e2["detected"])
            self.assertFalse(e2["on_time"])  # frame 8 result at 320+1100=1420 ms; first event frame (6) arrived at 240 ms -> 1180 ms > 1 s
            self.assertAlmostEqual(e2["response_ms"], 1420 - 240)
            self.assertTrue(e1["reference_detected"] and not e2["reference_detected"])
            self.assertEqual((r["input_frames"], r["processed"], r["dispatched"], r["latest_replaced"], r["queue_full"]), (10, 3, 3, 7, 0))
            self.assertEqual(r["completion_rate"], 1.0)
            self.assertEqual(r["a2d_median_ms"], 10.0)

    def test_preserved_but_not_detected_is_distinct(self):
        with tempfile.TemporaryDirectory() as root:
            d = make_run(root, "P1", 1, processed_frames={2, 6}, detect_frames=set())
            r = m.analyze_run(d)
            self.assertTrue(all(e["preserved"] for e in r["events"]))
            self.assertFalse(any(e["detected"] for e in r["events"]))
            self.assertEqual(r["queue_full"], 8)

    def test_missed_event_and_equality_and_summary(self):
        with tempfile.TemporaryDirectory() as root:
            a = make_run(root, "P0", 1, {0, 1}, set())
            b = make_run(root, "P1", 1, {3, 7}, {3})
            same, n, crcs = m.input_equality([a, b])
            self.assertTrue(same); self.assertEqual((n, crcs), (10, 1))
            ra, rb = m.analyze_run(a), m.analyze_run(b)
            self.assertFalse(any(e["preserved"] for e in ra["events"]))
            s = m.summarize([ra, rb])
            self.assertEqual(s["P0"]["all"]["preserved"], 0)
            self.assertEqual(s["P1"]["all"]["preserved"], 2)
            self.assertEqual(s["P1"]["all"]["detected"], 1)
            # break equality: change one pixel CRC
            lines = open(os.path.join(b, "inputs.jsonl")).read().replace('"pixel_crc": 7', '"pixel_crc": 8', 1)
            open(os.path.join(b, "inputs.jsonl"), "w").write(lines)
            self.assertFalse(m.input_equality([a, b])[0])

    def test_percentiles(self):
        self.assertEqual(m.pct(list(range(1, 101)), 0.95), 95)
        self.assertEqual(m.pct([5], 0.95), 5)
        self.assertIsNone(m.pct([], 0.5))

if __name__ == "__main__":
    unittest.main()
