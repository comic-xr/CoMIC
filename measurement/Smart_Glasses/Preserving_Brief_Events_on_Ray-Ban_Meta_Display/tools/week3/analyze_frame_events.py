#!/usr/bin/env python3
"""Analyze RayBanScheduler frame-event files (JSONL, one row per observed frame).

Usage:  analyze_frame_events.py FILE.jsonl [FILE2.jsonl ...]   (rows are grouped by policy)

Rows come from FrameLedger (app/.../scheduling/FrameLedger.kt). All times are monotonic
nanoseconds from one clock, so only differences are meaningful. Prints counts, latencies
(arrival -> dispatch / inference start / result), occupancy and invariant checks; nothing is estimated.
"""
import json
import statistics as st
import sys
from collections import Counter, defaultdict

CAPACITY = {"P0": 1, "P1": 3, "P2": 2}  # pending slots per policy (proposal)


def load(paths):
    rows = []
    for p in paths:
        with open(p) as f:
            for n, line in enumerate(f, 1):
                line = line.strip()
                if line:
                    r = json.loads(line)
                    r["_src"] = p
                    rows.append(r)
    return rows


def stats(xs):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return {"n": 0}
    n = len(xs)
    out = {"n": n, "median": st.median(xs), "min": xs[0], "max": xs[-1], "mean": st.mean(xs)}
    if n >= 20:
        out["p95"] = xs[max(0, -(-95 * n // 100) - 1)]
    return out


def ms(a, b):
    return None if a is None or b is None else (b - a) / 1e6


def analyze(rows):
    """Return a dict of results for the rows of ONE policy."""
    res = {}
    res["rows"] = len(rows)
    res["outcomes"] = dict(Counter(r["outcome"] for r in rows))
    res["drop_reasons"] = dict(Counter(r["drop_reason"] for r in rows if r["drop_reason"]))
    proc = [r for r in rows if r["outcome"] == "processed"]
    res["arrival_to_dispatch_ms"] = stats([ms(r["arrival_ns"], r["dispatch_ns"]) for r in proc])
    res["arrival_to_inference_start_ms"] = stats([ms(r["arrival_ns"], r["inference_start_ns"]) for r in proc])
    res["arrival_to_result_ms"] = stats([ms(r["arrival_ns"], r["result_ns"]) for r in proc])
    res["inference_ms"] = stats([r["inference_ms"] for r in proc])
    res["convert_ms"] = stats([r["convert_ms"] for r in proc])
    res["depth_at_arrival_max"] = max((r["depth_at_arrival"] for r in rows), default=0)
    res["detections"] = sum(1 for r in proc if r["detected"])
    confs = [r["confidence"] for r in proc if r["detected"] and r["confidence"] is not None]
    res["detection_confidence"] = stats(confs)
    # Week 4 additive fields (absent in Week 3 files -> None / omitted)
    pb = [r["pixel_bytes"] for r in rows if r.get("pixel_bytes") is not None]
    res["pixel_bytes_max"] = max(pb) if pb else None
    oi = [r["owned_images"] for r in rows if r.get("owned_images") is not None]
    res["owned_images_max"] = max(oi) if oi else None
    sched = [r["sched_ns"] / 1e3 for r in rows if r.get("sched_ns") is not None]
    res["scheduler_admission_us"] = stats(sched)
    cb = [ms(r["callback_ns"], r["result_ns"]) for r in proc if r.get("callback_ns") is not None]
    res["callback_to_result_ms"] = stats(cb)  # proposal's phone arrival = SDK callback time
    if any(r.get("p2_slot") is not None for r in rows):
        res["p2_admission_slots"] = dict(Counter(r.get("p2_slot") for r in rows if r.get("p2_slot")))
        res["p2_dispatch_slots"] = dict(Counter(r.get("p2_dispatch_slot") for r in proc if r.get("p2_dispatch_slot")))
        res["p2_feature_us"] = stats([r["feature_ns"] / 1e3 for r in rows if r.get("feature_ns") is not None])
        res["p2_feature_cpu_us"] = stats([r["feature_cpu_ns"] / 1e3 for r in rows if r.get("feature_cpu_ns") is not None])
        res["p2_change"] = stats([r["change"] for r in rows if r.get("change") is not None])
    if rows:
        t0 = min(r["arrival_ns"] for r in rows)
        t1 = max([r["result_ns"] for r in rows if r["result_ns"] is not None] + [r["arrival_ns"] for r in rows])
        dur = (t1 - t0) / 1e9
        res["span_s"] = dur
        res["arrival_rate_fps"] = len(rows) / dur if dur > 0 else None
        res["processed_rate_fps"] = len(proc) / dur if dur > 0 else None
    return res


def check(rows, policy):
    """Invariant checks on one policy's rows; returns list of (name, ok, detail)."""
    out = []
    keys = Counter((r["session"], r["frame_seq"]) for r in rows if r["admission"] != "rejected")
    dup = [k for k, v in keys.items() if v > 1]
    out.append(("one row per frame", not dup, f"{len(dup)} duplicated" if dup else ""))
    cap = CAPACITY.get(policy)
    if cap is not None:
        worst = max((r["depth_at_arrival"] for r in rows), default=0)
        out.append((f"queue depth at arrival <= {cap}", worst <= cap, f"max {worst}"))
    bad_order = []
    for r in rows:
        if r["outcome"] in ("processed", "stale"):
            seq = [r["arrival_ns"], r["dispatch_ns"], r["inference_start_ns"], r["inference_end_ns"], r["result_ns"]]
            if None in seq or seq != sorted(seq):
                bad_order.append(r["frame_seq"])
    out.append(("arrival <= dispatch <= inference start <= end <= result", not bad_order, f"{len(bad_order)} bad" if bad_order else ""))
    # one worker: inference intervals never overlap
    spans = sorted((r["inference_start_ns"], r["inference_end_ns"]) for r in rows
                   if r["inference_start_ns"] is not None and r["inference_end_ns"] is not None)
    overlap = sum(1 for a, b in zip(spans, spans[1:]) if b[0] < a[1])
    out.append(("inference intervals never overlap (one worker)", overlap == 0, f"{overlap} overlaps" if overlap else ""))
    # dispatch order: increasing frame_seq within a session for P0/P1 (P2 alternates slots, so a
    # protected frame can be older than the fallback dispatched before it; checked separately below)
    by_session = defaultdict(list)
    for r in rows:
        if r["dispatch_ns"] is not None:
            by_session[r["session"]].append((r["dispatch_ns"], r["frame_seq"]))
    disorder = 0
    for lst in by_session.values():
        seqs = [f for _, f in sorted(lst)]
        disorder += sum(1 for a, b in zip(seqs, seqs[1:]) if b < a)
    if policy != "P2":
        out.append(("dispatch order follows frame order", disorder == 0, f"{disorder} inversions" if disorder else ""))
    # policy-specific reasons
    reasons = {r["drop_reason"] for r in rows if r["drop_reason"]}
    if policy == "P1":
        out.append(("P1 never replaces (no latest_replaced)", "latest_replaced" not in reasons, ""))
    if policy == "P0":
        out.append(("P0 never reports queue_full", "queue_full" not in reasons, ""))
    if policy in ("P0", "P1"):
        out.append((f"{policy} never reports fallback_replaced", "fallback_replaced" not in reasons, ""))
    if policy == "P2":
        out.append(("P2 never reports latest_replaced/queue_full", not ({"latest_replaced", "queue_full"} & reasons), ""))
        # protected and fallback slot each hold at most one frame (occupancy after every arrival decision)
        both = [r for r in rows if r.get("p2_protected_occupied") is not None]
        out.append(("P2 occupancy recorded on every admitted row", len(both) == sum(1 for r in rows if r["admission"] in ("pending", "dispatched")), ""))
        # A protected frame is held until dispatch: it may only leave as processed/stale/failed or be cleared by stop.
        prot_dropped = [r["frame_seq"] for r in rows if r.get("p2_slot") == "protected" and r["outcome"] == "dropped"
                        and r["drop_reason"] != "session_stopped"]
        out.append(("P2 protected frame never dropped (except stop)", not prot_dropped, f"{prot_dropped[:5]}" if prot_dropped else ""))
        bad_change = [r["frame_seq"] for r in rows if r.get("change") is not None and not (0.0 <= r["change"] <= 1.0)]
        out.append(("P2 change in [0, 1]", not bad_change, f"{len(bad_change)} bad" if bad_change else ""))
        thr = {r.get("change_threshold") for r in rows}
        out.append(("P2 one threshold per file set", len(thr) == 1, f"{sorted(map(str, thr))}"))
        wrong = [r["frame_seq"] for r in rows if r.get("p2_slot") == "protected" and r.get("change") is not None
                 and r.get("change_threshold") is not None and not r["change"] > r["change_threshold"] - 1e-6]  # 6-decimal rounding
        out.append(("P2 protected admissions all have change > threshold", not wrong, f"{wrong[:5]}" if wrong else ""))
    pb = [r["pixel_bytes"] for r in rows if r.get("pixel_bytes") is not None]
    if pb:
        out.append(("app-owned pixel bytes <= 32 MiB", max(pb) <= 32 * 1024 * 1024, f"max {max(pb)}"))
    oi = [r["owned_images"] for r in rows if r.get("owned_images") is not None]
    if oi:
        out.append(("app-owned images in use <= 8", max(oi) <= 8, f"max {max(oi)}"))
    unfinal = sum(1 for r in rows if r["outcome"] == "unfinalized")
    out.append(("no unfinalized frames", unfinal == 0, f"{unfinal}" if unfinal else ""))
    return out


def fmt(d):
    if d.get("n", 0) == 0:
        return "n/a"
    return " ".join(f"{k}={v:.2f}" if isinstance(v, float) else f"{k}={v}" for k, v in d.items())


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    rows = load(argv)
    by_policy = defaultdict(list)
    for r in rows:
        by_policy[r["policy"]].append(r)
    all_ok = True
    for policy in sorted(by_policy):
        pr = by_policy[policy]
        res = analyze(pr)
        print(f"\n=== policy {policy}: {res['rows']} frames, sessions {sorted({r['session'] for r in pr})}")
        print("  outcomes:", res["outcomes"], " drop reasons:", res["drop_reasons"])
        for k in ("arrival_to_dispatch_ms", "arrival_to_inference_start_ms", "arrival_to_result_ms", "inference_ms", "convert_ms"):
            print(f"  {k}: {fmt(res[k])}")
        print(f"  max depth at arrival: {res['depth_at_arrival_max']}  detections: {res['detections']}  confidence: {fmt(res['detection_confidence'])}")
        for k in ("callback_to_result_ms", "scheduler_admission_us", "p2_feature_us", "p2_feature_cpu_us", "p2_change"):
            if res.get(k) is not None and res[k].get("n"):
                print(f"  {k}: {fmt(res[k])}")
        for k in ("pixel_bytes_max", "owned_images_max", "p2_admission_slots", "p2_dispatch_slots"):
            if res.get(k) is not None:
                print(f"  {k}: {res[k]}")
        if "span_s" in res:
            print(f"  span {res['span_s']:.1f}s  arrival {res['arrival_rate_fps']:.2f}/s  processed {res['processed_rate_fps']:.2f}/s")
        for name, ok, detail in check(pr, policy):
            all_ok &= ok
            print(f"  [{'PASS' if ok else 'FAIL'}] {name}{(' - ' + detail) if detail else ''}")
    print("\nINVARIANT CHECKS:", "ALL PASS" if all_ok else "SOME FAILED")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
