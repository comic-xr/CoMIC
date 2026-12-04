import json, os, shutil, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "week5"))
import verify_runs as vr  # noqa: E402
from test_week5_metrics import row, write_run  # noqa: E402


def rows_for(policy, n=12):
    out = []
    for i in range(n):
        r = row(i, "processed" if i % 3 == 0 else "dropped", False, 300)
        r.update(session=1, frame_seq=i + 1, policy=policy)
        if policy == "P2":
            r["p2_slot"] = "fallback"
        else:
            r.pop("p2_slot")
        out.append(r)
    return out


class VerifyRunsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.runs = os.path.join(self.tmp, "runs")
        self.split = os.path.join(self.tmp, "split.json")
        self.frozen = os.path.join(self.tmp, "frozen.json")
        json.dump({"development": ["devclip"], "test": ["testclip"]}, open(self.split, "w"))
        json.dump({"p2_threshold": 0.003121}, open(self.frozen, "w"))
        for pol, thr in (("P0", None), ("P1", None), ("P2", 0.003121)):
            self.add("devclip", pol, thr)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def add(self, clip, pol, thr, rows=None):
        rows = rows or rows_for(pol)
        write_run(self.runs, clip, pol, thr, rows)
        name = pol + (f"-t{thr:.6f}" if thr is not None else "") + "-r1"
        p = os.path.join(self.runs, clip, name, "stats.json")
        st = json.load(open(p))
        proc = sum(1 for r in rows if r["outcome"] == "processed")
        st.update(offered=len(rows), completed=proc, dispatched=proc, max_pending=1, max_inflight=1, failed=0,
                  speed=1.0, git_commit="abc1234")
        json.dump(st, open(p, "w"))

    def run_verify(self, *extra):
        return vr.main([self.runs, self.split, self.frozen, "--set", "dev", *extra])

    def test_complete_matrix_passes(self):
        self.assertEqual(self.run_verify(), 0)

    def test_repeats_option_sets_expected_matrix(self):
        # Week 7 runs use 2 repeats: with --repeats 2 the single-repeat set is incomplete, with --repeats 1 it passes
        self.assertEqual(self.run_verify("--repeats", "1"), 0)
        self.assertEqual(self.run_verify("--repeats", "2"), 1)

    def test_wrong_threshold_fails(self):
        shutil.rmtree(os.path.join(self.runs, "devclip", "P2-t0.003121-r1"))
        self.add("devclip", "P2", 0.017834)
        self.assertEqual(self.run_verify(), 1)

    def test_missing_run_and_reused_session_fail(self):
        shutil.rmtree(os.path.join(self.runs, "devclip", "P1-r1"))
        self.assertEqual(self.run_verify(), 1)
        rows = rows_for("P1")
        rows[5]["session"] = 2
        self.add("devclip", "P1", None, rows)
        self.assertEqual(self.run_verify(), 1)

    def test_ledger_race_row_is_warning_not_failure(self):
        rows = rows_for("P0")
        rows[3]["dispatch_ns"] = None  # processed, inference times present, dispatch time lost
        shutil.rmtree(os.path.join(self.runs, "devclip", "P0-r1"))
        self.add("devclip", "P0", None, rows)
        out = os.path.join(self.tmp, "v.json")
        self.assertEqual(self.run_verify("--json", out), 0)
        self.assertEqual(len(json.load(open(out))["warnings"]), 1)

    def test_out_of_order_timestamps_fail(self):
        rows = rows_for("P0")
        rows[0]["result_ns"] = rows[0]["dispatch_ns"] - 1
        shutil.rmtree(os.path.join(self.runs, "devclip", "P0-r1"))
        self.add("devclip", "P0", None, rows)
        self.assertEqual(self.run_verify(), 1)

    def test_calibration_leakage_detected(self):
        cal = os.path.join(self.tmp, "calib")
        os.makedirs(os.path.join(cal, "live-test"))
        json.dump({"development": ["devclip"], "test": ["testclip"]}, open(self.split, "w"))
        self.assertEqual(self.run_verify("--calib", cal), 1)


if __name__ == "__main__":
    unittest.main()
