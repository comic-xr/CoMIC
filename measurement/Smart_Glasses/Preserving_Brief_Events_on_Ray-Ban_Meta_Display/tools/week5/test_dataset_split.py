"""Tests for dataset_split.py on SYNTHETIC annotation tables (no footage)."""
import csv
import os
import tempfile
import unittest

import dataset_split as ds

COLS = ["clip_id", "session", "target", "duration_class", "view", "event_start_pts_us", "event_end_pts_us"]


def table(n_sessions=6):
    rows = []
    k = 0
    for s in range(n_sessions):
        for j in range(4):  # 4 clips per session: 24 total
            k += 1
            if j < 3 and k <= 24:
                pos = len([r for r in rows if r["target"] == "pos"]) < 16
            else:
                pos = False
            if pos:
                dc = "0.5" if k % 2 else "1.5"
                start = 10_000_000
                rows.append(dict(clip_id=f"c{k:02d}", session=f"s{s}", target="pos", duration_class=dc,
                                 view="head_turn" if k % 3 == 0 else "stationary",
                                 event_start_pts_us=str(start), event_end_pts_us=str(start + int(float(dc) * 1e6))))
            else:
                rows.append(dict(clip_id=f"c{k:02d}", session=f"s{s}", target="neg", duration_class="",
                                 view="hand" if k % 2 else "lighting", event_start_pts_us="", event_end_pts_us=""))
    return rows


def write(d, rows):
    p = os.path.join(d, "a.csv")
    with open(p, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS)
        w.writeheader()
        w.writerows(rows)
    return p


class T(unittest.TestCase):
    def test_valid_table_splits_8_16_with_pos_and_neg_deterministically(self):
        rows = table()
        self.assertEqual((sum(r["target"] == "pos" for r in rows), len(rows)), (16, 24))
        err, _ = ds.validate(rows)
        self.assertEqual(err, [])
        dev, test = ds.split(rows, 8, 692)
        self.assertEqual((len(dev), len(test)), (8, 16))
        for part in (dev, test):
            self.assertTrue(any(r["target"] == "pos" for r in part))
            self.assertTrue(any(r["target"] == "neg" for r in part))
        self.assertEqual(set(r["clip_id"] for r in dev) & set(r["clip_id"] for r in test), set())
        dev2, _ = ds.split(rows, 8, 692)
        self.assertEqual([r["clip_id"] for r in dev], [r["clip_id"] for r in dev2])
        # whole sessions first: with 4 clips per session the 8 dev clips come from exactly 2 sessions
        self.assertEqual(len({r["session"] for r in dev}), 2)

    def test_validation_errors(self):
        rows = table()
        rows[0]["duration_class"] = "2.0"
        rows[1]["event_end_pts_us"] = "1"
        neg = next(r for r in rows if r["target"] == "neg")
        neg["event_start_pts_us"] = "5"
        err, _ = ds.validate(rows)
        self.assertTrue(any("duration_class" in e for e in err))
        self.assertTrue(any("end before start" in e for e in err))
        self.assertTrue(any("neg clip must not" in e for e in err))

    def test_main_writes_split(self):
        with tempfile.TemporaryDirectory() as d:
            p = write(d, table())
            out = os.path.join(d, "split.json")
            self.assertEqual(ds.main([p, "--out", out]), 0)
            self.assertTrue(os.path.exists(out))


if __name__ == "__main__":
    unittest.main()
