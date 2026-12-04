import csv, os, subprocess, sys, unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))


class FinalOutputs(unittest.TestCase):
    def run_tool(self, name):
        p = subprocess.run([sys.executable, "-I", os.path.join("tools", "final", name)], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr[-500:])

    def test_table_matches_week6_totals(self):
        self.run_tool("make_table.py")
        t = open(os.path.join(ROOT, "docs/final/comparison_table.md")).read()
        self.assertIn("| On-time detection within 1 s (event-runs, of 33) | 6/33 | 1/33 | 7/33 |", t)
        self.assertIn("| Detected at any time (event-runs, of 33) | 26/33 | 26/33 | 24/33 |", t)
        self.assertIn("| Event preservation (event-runs with >= 1 event frame run through the detector, of 33) | 33/33 | 33/33 | 33/33 |", t)

    def test_figure_sources_match_week6_totals(self):
        self.run_tool("make_figures.py")
        rows = list(csv.DictReader(open(os.path.join(ROOT, "docs/final/figures/figure1_source.csv"))))
        a = {(r["policy"], r["series"]): int(r["numerator"]) for r in rows if r["panel"] == "A_week6_overall"}
        self.assertEqual([a[("P0", "on_time")], a[("P1", "on_time")], a[("P2", "on_time")]], [6, 1, 7])
        self.assertEqual([a[("P0", "detected")], a[("P1", "detected")], a[("P2", "detected")]], [26, 26, 24])
        b = [r for r in rows if r["panel"] == "B_week6_by_condition" and r["policy"] == "P2"]
        self.assertEqual(sum(int(r["numerator"]) for r in b), 7)          # the conditions partition the 33 event-runs
        self.assertEqual(sum(int(r["denominator"]) for r in b), 33)



class DemoVerify(unittest.TestCase):
    def test_verdicts(self):
        import json, tempfile, numpy as np, cv2
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "ledger"))
            rows = [{"policy": "P0", "frame_seq": i, "outcome": "processed", "detected": i == 5, "arrival_ns": 10**9 * i // 4} for i in range(12)]
            with open(os.path.join(d, "ledger", "P0-session1-1700000000000.jsonl"), "w") as fh:
                fh.write("\n".join(json.dumps(r) for r in rows))
            with open(os.path.join(d, "logcat.txt"), "w") as fh:
                fh.write("11-12 19:00:00.000 1 1 I CameraAccess:CameraViewModel: live event=display_update session=1 frame_seq=5 confidence=0.600\n")
            json.dump({"log_complete": True, "log": {"display_update_errors": 0}}, open(os.path.join(d, "check.json"), "w"))
            v = os.path.join(d, "v.mp4"); w = cv2.VideoWriter(v, cv2.VideoWriter_fourcc(*"mp4v"), 10, (64, 48))
            for i in range(30):
                w.write(np.full((48, 64, 3), i * 8, np.uint8))
            w.release()
            out = os.path.join(d, "o")
            p = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "tools/final/demo_verify.py"), d, "P0", v, out], capture_output=True, text=True)
            self.assertEqual(p.returncode, 1)
            self.assertEqual(json.load(open(os.path.join(out, "demo_verdict.json")))["verdict"], "display sent, visibility not verified")
            p = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "tools/final/demo_verify.py"), d, "P0", v, out, "--visual-confirmed"], capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stdout)
            p = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "tools/final/demo_verify.py"), d, "P1", v, out, "--visual-confirmed"], capture_output=True, text=True)
            self.assertEqual(p.returncode, 1)   # wrong policy label fails criterion 1

if __name__ == "__main__":
    unittest.main()
