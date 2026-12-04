import json
import os
import tempfile
import unittest

import analyze_frame_events as A


def row(policy, session, seq, outcome, arrival, **kw):
    base = dict(v=1, policy=policy, session=session, frame_seq=seq, pts_us=seq * 1000, outcome=outcome,
                admission="pending", drop_reason=None, replaced_by=None, arrival_ns=arrival, depth_at_arrival=0,
                in_flight_at_arrival=1, depth_after=None, drop_ns=None, dispatch_ns=None, inference_start_ns=None,
                inference_end_ns=None, result_ns=None, convert_ms=None, inference_ms=None, detected=None, confidence=None)
    base.update(kw)
    return base


def processed(policy, seq, arrival, dispatch, start, end, result, detected=False, conf=None, depth=0):
    return row(policy, 1, seq, "processed", arrival, dispatch_ns=dispatch, inference_start_ns=start,
               inference_end_ns=end, result_ns=result, convert_ms=3.0, inference_ms=(end - start) / 1e6,
               detected=detected, confidence=conf, depth_at_arrival=depth)


class AnalyzerTest(unittest.TestCase):
    def test_p1_latencies_counts_and_checks(self):
        ms = 1_000_000
        rows = [
            processed("P1", 1, 0, 0, 1 * ms, 101 * ms, 101 * ms),
            processed("P1", 2, 10 * ms, 101 * ms, 102 * ms, 202 * ms, 203 * ms, detected=True, conf=0.6, depth=1),
            row("P1", 1, 3, "dropped", 20 * ms, admission="queue_full", drop_reason="queue_full", drop_ns=20 * ms, depth_at_arrival=3),
        ]
        res = A.analyze(rows)
        self.assertEqual(res["outcomes"], {"processed": 2, "dropped": 1})
        self.assertEqual(res["drop_reasons"], {"queue_full": 1})
        self.assertEqual(res["detections"], 1)
        self.assertAlmostEqual(res["arrival_to_dispatch_ms"]["median"], (0 + 91) / 2)
        self.assertAlmostEqual(res["arrival_to_result_ms"]["max"], 193.0)
        self.assertEqual(res["depth_at_arrival_max"], 3)
        self.assertTrue(all(ok for _, ok, _ in A.check(rows, "P1")))

    def test_checks_catch_violations(self):
        ms = 1_000_000
        bad_depth = [row("P1", 1, 1, "dropped", 0, depth_at_arrival=4, drop_reason="queue_full")]
        self.assertFalse(dict((n, ok) for n, ok, _ in A.check(bad_depth, "P1"))["queue depth at arrival <= 3"])
        overlap = [processed("P0", 1, 0, 0, 1 * ms, 100 * ms, 100 * ms), processed("P0", 2, 5 * ms, 50 * ms, 60 * ms, 150 * ms, 150 * ms)]
        self.assertFalse(dict((n, ok) for n, ok, _ in A.check(overlap, "P0"))["inference intervals never overlap (one worker)"])
        wrong_reason = [row("P1", 1, 1, "dropped", 0, drop_reason="latest_replaced")]
        self.assertFalse(dict((n, ok) for n, ok, _ in A.check(wrong_reason, "P1"))["P1 never replaces (no latest_replaced)"])
        dup = [row("P0", 1, 1, "dropped", 0, drop_reason="latest_replaced"), row("P0", 1, 1, "dropped", 1, drop_reason="latest_replaced")]
        self.assertFalse(dict((n, ok) for n, ok, _ in A.check(dup, "P0"))["one row per frame"])
        inverted = [processed("P0", 1, 0, 100, 101, 102, 103), processed("P0", 2, 0, 50, 104, 105, 106)]
        self.assertFalse(dict((n, ok) for n, ok, _ in A.check(inverted, "P0"))["dispatch order follows frame order"])

    def test_load_roundtrip_and_cli(self):
        ms = 1_000_000
        rows = [processed("P0", 1, 0, 0, ms, 2 * ms, 2 * ms)]
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.jsonl")
            with open(p, "w") as f:
                for r in rows:
                    f.write(json.dumps(r) + "\n")
            self.assertEqual(len(A.load([p])), 1)
            self.assertEqual(A.main([p]), 0)



class P2Checks(unittest.TestCase):
    def p2row(self, seq, outcome, slot, change, **kw):
        r = row("P2", 1, seq, outcome, seq * 1000, p2_slot=slot, change=change, change_threshold=0.05,
                p2_protected_occupied=False, p2_fallback_occupied=True, pixel_bytes=7_000_000, owned_images=3,
                sched_ns=2000, **kw)
        return r

    def good(self):
        return [
            dict(processed("P2", 1, 1000, 1000, 1001, 1100, 1101), p2_slot="direct", change=None, change_threshold=0.05,
                 p2_protected_occupied=False, p2_fallback_occupied=False, pixel_bytes=1, owned_images=1, sched_ns=1),
            self.p2row(2, "dropped", "fallback", 0.01, drop_reason="fallback_replaced", replaced_by=4),
            dict(processed("P2", 3, 1050, 1101, 1102, 1200, 1201), p2_slot="protected", change=0.3, change_threshold=0.05,
                 p2_protected_occupied=True, p2_fallback_occupied=True, pixel_bytes=1, owned_images=2, sched_ns=1, admission="pending"),
        ]

    def test_p2_passes(self):
        res = dict((n, ok) for n, ok, _ in A.check(self.good(), "P2"))
        self.assertTrue(all(res.values()), res)
        self.assertNotIn("dispatch order follows frame order", res)  # not a P2 rule

    def test_p2_flags_violations(self):
        rows = self.good()
        rows[1]["drop_reason"] = "queue_full"
        rows[2]["change"] = 0.04  # protected below threshold
        bad = [n for n, ok, _ in A.check(rows, "P2") if not ok]
        self.assertIn("P2 never reports latest_replaced/queue_full", bad)
        self.assertIn("P2 protected admissions all have change > threshold", bad)

    def test_memory_cap_checks(self):
        rows = self.good()
        rows[0]["pixel_bytes"] = 33 * 1024 * 1024
        rows[0]["owned_images"] = 9
        bad = [n for n, ok, _ in A.check(rows, "P2") if not ok]
        self.assertIn("app-owned pixel bytes <= 32 MiB", bad)
        self.assertIn("app-owned images in use <= 8", bad)

    def test_protected_dropped_is_flagged(self):
        rows = self.good()
        rows.append(self.p2row(9, "dropped", "protected", 0.5, drop_reason="fallback_replaced"))
        bad = [n for n, ok, _ in A.check(rows, "P2") if not ok]
        self.assertIn("P2 protected frame never dropped (except stop)", bad)

if __name__ == "__main__":
    unittest.main()
