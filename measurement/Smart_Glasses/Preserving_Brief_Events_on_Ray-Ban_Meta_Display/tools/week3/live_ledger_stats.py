#!/usr/bin/env python3
"""Arrival and queue statistics for ONE live-session frame-event file, plus decoded-size changes from a log.

Usage: python3 -I live_ledger_stats.py FRAME_EVENTS.jsonl [LIVE_LOG]
Reports (from the ledger): frames, arrival span and average rate, inter-arrival percentiles, frames per second,
queue depth at arrival histogram, outcomes, stale / session_stopped frames, inference, arrival->dispatch/result.
With LIVE_LOG (app logcat lines): sequence of detector image sizes ('BottleDetector: detect: ... image=WxH').
Percentiles use nearest rank. Descriptive only; no pass/fail (see analyze_frame_events.py for invariants).
"""
import json, math, re, statistics as st, sys

def pct(xs, p):
    s = sorted(xs)
    return s[max(0, math.ceil(p * len(s)) - 1)] if s else None

def main(path, log=None):
    with open(path) as f:
        rows = [json.loads(l) for l in f if l.strip()]
    arr = sorted(r["arrival_ns"] for r in rows)
    span = (arr[-1] - arr[0]) / 1e9
    gaps = [(b - a) / 1e6 for a, b in zip(arr, arr[1:])]
    print("frames %d, arrival span %.1f s, average %.2f frames/s" % (len(rows), span, len(rows) / span))
    print("inter-arrival ms: median %.1f p95 %.1f p99 %.1f max %.1f; gaps>100ms %d, >500ms %d"
          % (st.median(gaps), pct(gaps, .95), pct(gaps, .99), max(gaps), sum(g > 100 for g in gaps), sum(g > 500 for g in gaps)))
    sec = {}
    for a in arr:
        k = int((a - arr[0]) / 1e9)
        sec[k] = sec.get(k, 0) + 1
    v = list(sec.values())
    print("frames per second: median %d min %d max %d (over %d s)" % (st.median(v), min(v), max(v), len(v)))
    hist = {}
    for r in rows:
        hist[r["depth_at_arrival"]] = hist.get(r["depth_at_arrival"], 0) + 1
    print("depth at arrival:", dict(sorted(hist.items())))
    out = {}
    for r in rows:
        k = r["outcome"] + (":" + r["drop_reason"] if r.get("drop_reason") else "")
        out[k] = out.get(k, 0) + 1
    print("outcomes:", dict(sorted(out.items())))
    pr = [r for r in rows if r["outcome"] == "processed"]
    inf = [r["inference_ms"] for r in pr]
    a2d = [(r["dispatch_ns"] - r["arrival_ns"]) / 1e6 for r in rows if r.get("dispatch_ns") is not None]
    a2r = [(r["result_ns"] - r["arrival_ns"]) / 1e6 for r in pr]
    print("inference ms: median %.2f min %.2f max %.2f p95 %.2f" % (st.median(inf), min(inf), max(inf), pct(inf, .95)))
    print("arrival->dispatch ms: median %.1f p95 %.1f max %.1f" % (st.median(a2d), pct(a2d, .95), max(a2d)))
    print("arrival->result ms: median %.1f p95 %.1f max %.1f" % (st.median(a2r), pct(a2r, .95), max(a2r)))
    if log:
        prev, n, changes = None, 0, []
        with open(log, errors="replace") as f:
            for l in f:
                m = re.search(r"^(\S+ \S+).*BottleDetector: detect:.*image=(\d+x\d+)", l)
                if m:
                    n += 1
                    if m.group(2) != prev:
                        changes.append((n, m.group(1), m.group(2)))
                        prev = m.group(2)
        print("detector image size changes (inference#, time, size):", changes)

if __name__ == "__main__":
    main(*sys.argv[1:3])
