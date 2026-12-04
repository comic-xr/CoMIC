import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import live_trial_plan as lp  # noqa: E402


class PlanTests(unittest.TestCase):
    def test_shape_and_determinism(self):
        a, b = lp.plan(692), lp.plan(692)
        self.assertEqual(a, b)
        self.assertEqual(len({r["session"] for r in a}), 9)
        self.assertEqual(len(a), 9 * 6)
        self.assertEqual(lp.check([{k: str(v) for k, v in r.items()} for r in a]), [])
        self.assertNotEqual(lp.plan(1), a)

    def test_each_policy_three_sessions(self):
        rows = lp.plan(692)
        for p in lp.POLICIES:
            self.assertEqual(len({r["session"] for r in rows if r["policy"] == p}), 3)

    def test_split_variant(self):
        rows = lp.plan(692, split=True)
        self.assertEqual(len({r["session"] for r in rows}), 18)
        self.assertEqual(lp.check([{k: str(v) for k, v in r.items()} for r in rows]), [])

    def test_check_detects_bad_cues(self):
        rows = [{k: str(v) for k, v in r.items()} for r in lp.plan(692)]
        rows[0]["cue_time_s"] = "1"   # inside the 5 s edge margin
        self.assertTrue(lp.check(rows))


if __name__ == "__main__":
    unittest.main()
