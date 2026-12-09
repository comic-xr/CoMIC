import json, os, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, "live_session_check.py")


def row(seq, policy="P2", outcome="processed", detected=False, depth_after=1, session=1, dispatch=True):
    t = 1_000_000_000 * seq
    return {"policy": policy, "session": session, "frame_seq": seq, "outcome": outcome, "detected": detected, "depth_after": depth_after,
            "arrival_ns": t, "dispatch_ns": t + 10 if dispatch and outcome == "processed" else None,
            "inference_start_ns": t + 20 if outcome == "processed" else None, "inference_end_ns": t + 30 if outcome == "processed" else None,
            "result_ns": t + 40 if outcome == "processed" else None}


def run(policy, rows, log_lines):
    with tempfile.TemporaryDirectory() as d:
        lp, gp = os.path.join(d, "l.jsonl"), os.path.join(d, "log.txt")
        with open(lp, "w") as fh:
            fh.write("\n".join(json.dumps(r) for r in rows))
        with open(gp, "w") as fh:
            fh.write("\n".join(log_lines))
        p = subprocess.run([sys.executable, "-I", TOOL, policy, lp, "--log", gp], capture_output=True, text=True)
        return p.returncode, p.stdout


class LiveSessionCheck(unittest.TestCase):
    def test_good_session_passes(self):
        rows = [row(1), row(2, detected=True), row(3, outcome="dropped")]
        log = ["I/CameraViewModel: live event=display_update session=1 frame_seq=2 confidence=0.700", "I/X: live event=display_cleared ok=true after_ms=5000"]
        code, out = run("P2", rows, log)
        self.assertEqual(code, 0, out)
        self.assertIn("SESSION COMPLETE", out)

    def test_wrong_policy_fails(self):
        code, out = run("P1", [row(1)], [])
        self.assertEqual(code, 1)
        self.assertIn("FAIL policy", out)

    def test_display_update_for_undetected_frame_fails(self):
        rows = [row(1), row(2, detected=False)]
        log = ["live event=display_update session=1 frame_seq=2 confidence=0.700"]
        code, out = run("P2", rows, log)
        self.assertEqual(code, 1)
        self.assertIn("FAIL every display_update", out)

    def test_display_error_fails(self):
        rows = [row(1, detected=True)]
        log = ["live event=display_update session=1 frame_seq=1 confidence=0.600", "live event=display_update_error error=boom"]
        code, out = run("P2", rows, log)
        self.assertEqual(code, 1)
        self.assertIn("FAIL no display errors", out)

    def test_missing_dispatch_and_over_capacity_fail(self):
        code, out = run("P0", [row(1, dispatch=False), row(2, policy="P0", depth_after=2)], [])
        self.assertEqual(code, 1)
        self.assertIn("FAIL dispatch_ns", out)
        self.assertIn("FAIL depth_after", out)


if __name__ == "__main__":
    unittest.main()
