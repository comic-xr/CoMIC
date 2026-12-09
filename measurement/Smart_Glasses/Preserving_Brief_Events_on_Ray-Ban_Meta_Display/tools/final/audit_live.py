#!/usr/bin/env python3
"""Audit of the nine live glasses sessions against the plan (Phase 7.1). python3 -I audit_live.py LIVE_DIR CUE_SHEET.csv OUT.json
Per session: policy equals the cue sheet; policy markers in the ledger; span about 120 s; frames; one worker (inference intervals never overlap); display attempts / errors /
clears; ended by device; first detection and first card times; checks file passed. Planned design: 3 sessions per policy, each = 60 s stationary + 60 s head-motion block
(what the wearer did is known from the cue sheet and the wearer's report, not from the logs)."""
import csv, glob, json, os, re, sys
from collections import Counter


def main(a):
    live, sheet, outp = a
    plan = {}
    for r in csv.DictReader(open(sheet)):
        plan.setdefault(int(r["session"]), {"policy": r["policy"], "cues": 0, "conds": set()})
        plan[int(r["session"])]["cues"] += 1; plan[int(r["session"])]["conds"].add(r["condition"])
    rows = []
    for d in sorted(glob.glob(os.path.join(live, "s0[0-9]-P[012]"))):
        n = int(os.path.basename(d)[1:3]); pol = os.path.basename(d)[4:]
        led = [json.loads(l) for p in glob.glob(os.path.join(d, "ledger", "*.jsonl")) for l in open(p) if l.strip()]
        chk = json.load(open(os.path.join(d, "check.json")))
        t0 = min(r["arrival_ns"] for r in led); span = (max(r["arrival_ns"] for r in led) - t0) / 1e9
        proc = sorted((r for r in led if r.get("inference_start_ns") is not None), key=lambda r: r["inference_start_ns"])
        overlap = sum(1 for x, y in zip(proc, proc[1:]) if y["inference_start_ns"] < x["inference_end_ns"])
        byseq = {r["frame_seq"]: r for r in led}
        card = []
        for l in open(os.path.join(d, "logcat.txt"), errors="replace"):
            m = re.search(r"display_update session=\d+ frame_seq=(\d+)", l)
            if m and int(m.group(1)) in byseq:
                card.append((byseq[int(m.group(1))]["arrival_ns"] - t0) / 1e9)
        det = sorted((r["arrival_ns"] - t0) / 1e9 for r in led if r.get("detected"))
        rows.append({"session": n, "policy": pol, "policy_matches_plan": plan[n]["policy"] == pol, "policies_in_ledger": sorted({r["policy"] for r in led}),
                     "span_s": round(span, 1), "span_ok_110_135": 110 <= span <= 135, "frames": len(led), "processed": len(proc), "worker_overlaps": overlap,
                     "detected_frames": len(det), "first_detection_s": round(det[0], 1) if det else None, "cards_attempted": len(card), "first_card_s": round(card[0], 1) if card else None,
                     "display_errors": chk["log"]["display_update_errors"], "ended_by_device": chk["log"]["session_ended_by_device"], "checks_passed": chk["all_ok"],
                     "planned_cues": plan[n]["cues"], "planned_conditions": sorted(plan[n]["conds"])})
    res = {"sessions_found": len(rows), "per_policy": dict(Counter(r["policy"] for r in rows)),
           "all_ok": len(rows) == 9 and all(r["policy_matches_plan"] and r["span_ok_110_135"] and r["worker_overlaps"] == 0 and r["checks_passed"] and r["display_errors"] == 0 and r["ended_by_device"] == 0 for r in rows)
                     and Counter(r["policy"] for r in rows) == Counter({"P0": 3, "P1": 3, "P2": 3}), "rows": rows}
    json.dump(res, open(outp, "w"), indent=1)
    print(json.dumps({k: res[k] for k in ("sessions_found", "per_policy", "all_ok")}))
    for r in rows:
        print(r["session"], r["policy"], r["span_s"], "frames", r["frames"], "det", r["detected_frames"], "first det", r["first_detection_s"], "cards", r["cards_attempted"], "first card", r["first_card_s"], "overlaps", r["worker_overlaps"])
    return 0 if res["all_ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
