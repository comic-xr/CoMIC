#!/usr/bin/env python3
"""One table over the live glasses sessions (Week 7, T4a). Descriptive only: live results are functional evidence, not a controlled comparison.

Usage: python3 -I live_summary.py LIVE_DIR OUT_CSV
LIVE_DIR holds sNN-POLICY/{ledger/*.jsonl, check.json, logcat.txt} (written by live_session.sh finish). Directories whose name has a suffix
(s01-P2_attempt0, ...) are earlier or aborted attempts and are listed but not counted. Per session: policy, frames, span, processed, detected,
inference median, display updates attempted / errors / cleared ok, all-checks-passed.
"""
import csv, glob, json, os, re, statistics as st, sys


def main(argv):
    live, out = argv
    rows = []
    for d in sorted(glob.glob(os.path.join(live, "s[0-9][0-9]-P[012]"))):
        m = re.match(r"s(\d+)-(P\d)$", os.path.basename(d))
        led = [json.loads(l) for p in glob.glob(os.path.join(d, "ledger", "*.jsonl")) for l in open(p) if l.strip()]
        chk = json.load(open(os.path.join(d, "check.json")))
        arr = [r["arrival_ns"] for r in led]
        proc = [r for r in led if r.get("outcome") == "processed"]
        inf = [r["inference_ms"] for r in proc if r.get("inference_ms")]
        det = [r for r in proc if r.get("detected")]
        lg = chk["log"]
        rows.append({"session": int(m.group(1)), "policy": m.group(2), "frames": len(led), "span_s": round((max(arr) - min(arr)) / 1e9, 1),
                     "processed": len(proc), "detected_frames": len(det), "inference_ms_median": round(st.median(inf), 1) if inf else None,
                     "display_attempted": lg["display_updates_attempted"], "display_errors": lg["display_update_errors"],
                     "display_cleared_ok": lg["display_cleared_ok"], "ended_by_device": lg["session_ended_by_device"], "all_checks_passed": chk["all_ok"]})
    with open(out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    for r in rows:
        print(r)
    by = {}
    for r in rows:
        a = by.setdefault(r["policy"], [0, 0, 0, 0, 0])
        a[0] += 1; a[1] += r["frames"]; a[2] += r["detected_frames"]; a[3] += r["display_attempted"]; a[4] += r["display_errors"]
    print({p: {"sessions": a[0], "frames": a[1], "detected_frames": a[2], "display_attempted": a[3], "display_errors": a[4]} for p, a in sorted(by.items())})
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
