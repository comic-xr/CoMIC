import csv, json, os, subprocess, sys, tempfile, unittest

TOOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "live_summary.py")


class LiveSummary(unittest.TestCase):
    def test_counts_one_session_and_skips_attempt_dirs(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("s01-P2", "s01-P2_attempt0"):
                os.makedirs(os.path.join(d, name, "ledger"))
                rows = [{"arrival_ns": 1_000_000_000 * i, "outcome": "processed", "inference_ms": 80.0, "detected": i == 2} for i in range(5)]
                with open(os.path.join(d, name, "ledger", "x.jsonl"), "w") as fh:
                    fh.write("\n".join(json.dumps(r) for r in rows))
                json.dump({"all_ok": True, "log": {"display_updates_attempted": 1, "display_update_errors": 0, "display_cleared_ok": 1, "session_ended_by_device": 0}},
                          open(os.path.join(d, name, "check.json"), "w"))
            out = os.path.join(d, "o.csv")
            p = subprocess.run([sys.executable, "-I", TOOL, d, out], capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            r = list(csv.DictReader(open(out)))
            self.assertEqual(len(r), 1)
            self.assertEqual((r[0]["policy"], r[0]["frames"], r[0]["detected_frames"], r[0]["span_s"]), ("P2", "5", "1", "4.0"))


if __name__ == "__main__":
    unittest.main()
