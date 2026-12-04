"""Tests for change_distribution.py on tiny SYNTHETIC ledgers (hand-computed expectations)."""
import json, os, tempfile, unittest
import change_distribution as cd

def write(d, name, scores, sizes=None, shuffle=False):
    p = os.path.join(d, name)
    rows = []
    for i, s in enumerate(scores):
        w, h = (sizes[i] if sizes else (360, 640))
        rows.append({"arrival_ns": i * 41_000_000, "change_score": s, "w": w, "h": h})
    if shuffle:
        rows.reverse()
    with open(p, "w") as f:
        f.write("".join(json.dumps(r) + "\n" for r in rows))
    return p

class T(unittest.TestCase):
    def test_percentiles_nearest_rank(self):
        xs = [float(i) for i in range(1, 101)]
        self.assertEqual(cd.pct(xs, 0.70), 70.0)
        self.assertEqual(cd.pct(xs, 0.95), 95.0)
        self.assertEqual(cd.pct([5.0], 0.95), 5.0)
        self.assertIsNone(cd.pct([], 0.5))

    def test_pooled_thresholds_and_exceedance(self):
        with tempfile.TemporaryDirectory() as d:
            still = write(d, "a.jsonl", [None] + [1.0] * 99)            # 99 scored frames of 1.0
            turns = write(d, "b.jsonl", [None] + [float(i) for i in range(1, 100)])  # scores 1..99
            r = cd.analyze({"still": [still], "turn": [turns]})
            pooled = sorted([1.0] * 99 + [float(i) for i in range(1, 100)])
            self.assertEqual(r["pooled"]["scored"], 198)
            self.assertEqual(r["candidate_thresholds"]["p70"], cd.pct(pooled, 0.70))
            self.assertEqual(r["candidate_thresholds"]["p95"], cd.pct(pooled, 0.95))
            self.assertEqual(r["scenarios"]["still"]["exceed"]["p70"], 0.0)  # all 1.0, threshold > 1
            self.assertGreater(r["scenarios"]["turn"]["exceed"]["p70"], 0.0)
            self.assertEqual(r["scenarios"]["still"]["frames"], 100)
            self.assertEqual(r["scenarios"]["still"]["scored"], 99)

    def test_arrival_order_and_size_switch(self):
        with tempfile.TemporaryDirectory() as d:
            sizes = [(504, 896)] * 3 + [(360, 640)] * 3
            p = write(d, "c.jsonl", [None, 1.0, 1.0, 40.0, 1.0, 1.0], sizes=sizes, shuffle=True)  # file stored in reverse
            r = cd.analyze({"live": [p]})
            self.assertEqual(len(r["size_switches"]), 1)
            sw = r["size_switches"][0]
            self.assertEqual((sw["from"], sw["to"], sw["score"]), ([504, 896], [360, 640], 40.0))

    def test_empty_scores_do_not_crash(self):
        with tempfile.TemporaryDirectory() as d:
            p = write(d, "e.jsonl", [None])
            r = cd.analyze({"x": [p]})
            self.assertIsNone(r["pooled"]["max"])
            self.assertIsNone(r["scenarios"]["x"]["mean"])

    def test_normalized_candidates_and_csv_export(self):
        with tempfile.TemporaryDirectory() as d:
            a = write(d, "a.jsonl", [None, 25.5, 51.0, 255.0])
            # rows need session/frame_seq for the CSV
            rows = [dict(json.loads(l), session=1, frame_seq=i + 1) for i, l in enumerate(open(a).read().splitlines())]
            with open(a, "w") as f:
                f.write("".join(json.dumps(r) + "\n" for r in rows))
            r = cd.analyze({"x": [a]})
            for k, v in r["candidate_thresholds"].items():
                self.assertAlmostEqual(r["candidate_thresholds_normalized"][k], v / 255.0)
            out = os.path.join(d, "s.csv")
            self.assertEqual(cd.export_csv({"x": [a]}, out), 3)
            lines = open(out).read().splitlines()
            self.assertEqual(lines[0].split(",")[-1], "change")
            self.assertEqual(lines[1].split(",")[-1], "0.100000")
            self.assertEqual(lines[3].split(",")[-1], "1.000000")

if __name__ == "__main__":
    unittest.main()
