import csv, json, os, subprocess, sys, tempfile, unittest

TOOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "insertion_analysis.py")


def wcsv(path, rows):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)


class InsertionAnalysis(unittest.TestCase):
    def test_condition_table_and_p2_protected_counts(self):
        with tempfile.TemporaryDirectory() as d:
            met, runs, ins, out = (os.path.join(d, x) for x in ("met", "runs", "ins", "out"))
            for x in (met, runs, ins):
                os.makedirs(x)
            man = []
            for c, content in (("c-bottle", "bottle"), ("c-control", "control")):
                man.append({"clip_id": c, "base_clip": "b", "mode": "full_frame", "content": content, "replaced_frames": "6", "start_pts_us": "1000", "end_pts_us": "5000"})
            wcsv(os.path.join(ins, "insertion_manifest.csv"), man)
            ev = [{"clip": "c-bottle", "policy": p, "repeat": "1", "on_time": ot, "detected": "True", "preserved": "True"} for p, ot in (("P0", "True"), ("P1", "False"), ("P2", "True"))]
            wcsv(os.path.join(met, "per_event.csv"), ev)
            wcsv(os.path.join(met, "per_run.csv"), [{"clip": "c-control", "policy": "P2", "target": "neg", "false_reports": "0"}])
            # P2 run logs for both clips: frame at pts 2000 is above threshold and admitted to the protected slot, the frame at 3000 is not
            for c in ("c-bottle", "c-control"):
                rd = os.path.join(runs, c, "P2-t0.003121-r1"); os.makedirs(os.path.join(rd, "frame_events"))
                json.dump({"clip": c, "policy": "P2", "repeat": 1}, open(os.path.join(rd, "stats.json"), "w"))
                with open(os.path.join(rd, "frame_events", "x.jsonl"), "w") as fh:
                    fh.write(json.dumps({"pts_us": 2000, "change": 0.1, "change_threshold": 0.003121, "p2_slot": "protected"}) + "\n")
                    fh.write(json.dumps({"pts_us": 3000, "change": 0.001, "change_threshold": 0.003121, "p2_slot": "fallback"}) + "\n")
                    fh.write(json.dumps({"pts_us": 9000, "change": 0.5, "change_threshold": 0.003121, "p2_slot": "protected"}) + "\n")  # outside the edit
            p = subprocess.run([sys.executable, "-I", TOOL, met, runs, ins, out], capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            rows = {(r["policy"]): r for r in csv.DictReader(open(os.path.join(out, "by_condition.csv")))}
            self.assertEqual((rows["P0"]["on_time"], rows["P1"]["on_time"], rows["P2"]["on_time"]), ("1", "0", "1"))
            self.assertEqual(rows["P0"]["event_ms"], "250")
            s = json.load(open(os.path.join(out, "summary.json")))["edit_interval_p2"]
            for k in ("full_frame/bottle", "full_frame/control"):
                self.assertEqual((s[k]["edit_frames"], s[k]["above_threshold"], s[k]["admitted_protected"]), (2, 1, 1))


if __name__ == "__main__":
    unittest.main()
