#!/usr/bin/env python3
"""Turns a RayBanScheduler live.log (see live_capture.py) into the Week 2 measurements.

Usage:  analyze_live_log.py live.log [resources.csv]

Everything printed is computed from the log; nothing is estimated. Invariant checks print PASS/FAIL.
Derived values are labelled DERIVED. If a quantity does not appear in the log it prints n/a.
"""
import re
import statistics as st
import sys
from collections import defaultdict
from datetime import datetime

KV = re.compile(r"(\w+)=(\S+)")
TS = re.compile(r"^(\d\d-\d\d \d\d:\d\d:\d\d\.\d{3})")


def kv(line):
    return dict(KV.findall(line))


def ts(line):
    m = TS.match(line)
    return datetime.strptime("2000-" + m.group(1), "%Y-%m-%d %H:%M:%S.%f") if m else None


def f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def stats(xs):
    xs = [x for x in xs if x is not None]
    if not xs:
        return "n/a"
    s = sorted(xs)
    n = len(s)
    med = s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2
    p95 = f"{s[max(0, -(-95 * n // 100) - 1)]:.2f}" if n >= 20 else "n/a (n<20)"
    return f"n={n} median={med:.2f} min={s[0]:.2f} max={s[-1]:.2f} p95={p95} mean={st.mean(s):.2f}"


def check(name, ok, detail=""):
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}{(' - ' + detail) if detail else ''}")
    return ok


def main():
    path = sys.argv[1]
    lines = open(path, errors="replace").read().splitlines()
    res_path = sys.argv[2] if len(sys.argv) > 2 else None

    print(f"== {path}: {len(lines)} lines")

    # --- crashes / errors ---
    bad = [l for l in lines if re.search(r"FATAL EXCEPTION|ANR in|am_anr|am_proc_died", l)]
    print("\n== Crashes / ANRs")
    check("none in log", not bad, f"{len(bad)} line(s)" if bad else "")
    for l in bad[:5]:
        print("   ", l[:200])

    # --- SDK frame properties ---
    print("\n== SDK VideoFrame properties (first frames of each session)")
    sizes = defaultdict(list)
    for l in lines:
        if "event=sdk_frame" in l:
            d = kv(l)
            sizes[d.get("session")].append((d.get("width"), d.get("height"), d.get("pts_us"), d.get("codec_config"), d.get("bytes")))
    for s, v in sizes.items():
        print(f"  session {s}: distinct sizes={sorted(set((w, h) for w, h, *_ in v))} first frames={v[:3]}")
    rc = [l for l in lines if "event=resolution_change" in l]
    check("no resolution change reported", not rc, f"{len(rc)} change(s)" if rc else "")
    for l in rc[:3]:
        print("   ", l[:200])
    if not sizes:
        print("  n/a (no sdk_frame lines)")

    print("\n== Detector decoder image layout (decoded Image, first frames)")
    lay = [l.split("CameraAccess:DetectorDecoder: ")[-1] for l in lines if "image layout:" in l]
    for l in lay[:3]:
        print("  ", l)
    if not lay:
        print("  n/a")

    print("\n== Decoders")
    for l in lines:
        if "Using software HEVC decoder" in l or "No software HEVC decoder" in l:
            print("  preview decoder (HevcDecoder):", l.split("HevcDecoder:")[-1].strip())
            break
    codecs = {kv(l).get("codec") for l in lines if "event=summary" in l}
    print("  detector decoder codec (from summary):", sorted(c for c in codecs if c) or "n/a")

    # --- camera FPS from the unchanged instrumentation ---
    fps = [f(m.group(1)) for l in lines for m in [re.search(r"Measured camera FPS: ([\d.]+)", l)] if m]
    print("\n== Camera arrival (existing 'Measured camera FPS' instrumentation, 1 s windows)")
    print("  ", stats(fps))
    if len(fps) > 4:
        print("   excluding first and last window:", stats(fps[1:-1]))
    print("  baseline from earlier hardware session: ~24 FPS (23.5-24.5)")

    # --- summaries per session ---
    summ = defaultdict(list)
    for l in lines:
        if "event=summary" in l:
            d = kv(l)
            summ[d.get("session")].append((d.get("kind"), d, ts(l)))
    print("\n== Pipeline summaries")
    for s, v in summ.items():
        periodic = [d for k, d, _ in v if k == "periodic"]
        final = [d for k, d, _ in v if k == "session_stop"]
        print(f"  session {s}: {len(periodic)} periodic windows")
        for name in ("arrival_fps", "imagereader_delivered_fps", "dispatch_fps", "completion_fps"):
            print(f"    {name}: {stats([f(d.get(name)) for d in periodic])}")
        if final:
            d = final[-1]
            keys = ["total_offered", "total_dispatched", "total_replaced", "total_completed", "max_inflight", "max_pending",
                    "stale", "failed", "detections", "images_acquired", "images_closed", "acquire_errors", "pool_drops",
                    "suspect_dropped", "codec_inputs", "codec_outputs", "codec_lost_inputs", "codec_queue_full",
                    "codec_before_irap", "codec_reorder_seen"]
            print("    final:", {k: d.get(k) for k in keys})
            print(f"    in-pipeline inference summary: n={d.get('infer_n')} first={d.get('infer_first_ms')} "
                  f"warm_n={d.get('warm_n')} median={d.get('warm_median_ms')} min={d.get('warm_min_ms')} "
                  f"max={d.get('warm_max_ms')} p95={d.get('warm_p95_ms')} derived_capacity_fps={d.get('derived_capacity_fps')} (DERIVED)")

    # --- per-inference analysis ---
    inf = defaultdict(list)
    for l in lines:
        if "event=inference " in l:
            d = kv(l)
            d["_ts"] = ts(l)
            inf[d["session"]].append(d)
    print("\n== Inference results (from per-inference log lines)")
    all_ok = True
    for s, v in inf.items():
        cur = [d for d in v if d.get("current") == "true"]
        ms = [f(d.get("inference_ms")) for d in cur]
        print(f"  session {s}: {len(v)} results ({len(cur)} current)")
        if ms:
            print(f"    first (cold, this session) = {ms[0]:.2f} ms")
            print(f"    warm inference_ms: {stats(ms[1:])}")
            warm = sorted(ms[1:])
            if warm:
                med = warm[len(warm) // 2] if len(warm) % 2 else (warm[len(warm) // 2 - 1] + warm[len(warm) // 2]) / 2
                print(f"    derived detector capacity ~ {1000 / med:.2f} FPS (DERIVED = 1000/median)")
        print(f"    convert_ms (YUV->ARGB): {stats([f(d.get('convert_ms')) for d in v])}")
        arr_disp = [(f(d["dispatch_ns"]) - f(d["arrival_ns"])) / 1e6 for d in v]
        disp_start = [(f(d["inference_start_ns"]) - f(d["dispatch_ns"])) / 1e6 for d in v]
        arr_end = [(f(d["inference_end_ns"]) - f(d["arrival_ns"])) / 1e6 for d in v]
        print(f"    arrival->dispatch (time pending) ms: {stats(arr_disp)}")
        print(f"    dispatch->inference start (conversion) ms: {stats(disp_start)}")
        print(f"    arrival->inference end (frame age at result) ms: {stats(arr_end)}")
        det = [d for d in cur if d.get("bottle_detected") == "true"]
        confs = [f(d.get("confidence")) for d in det]
        print(f"    bottle_detected=true in {len(det)}/{len(cur)} results; confidences: {stats(confs)}")

        # invariants
        spans = sorted(((f(d["inference_start_ns"]), f(d["inference_end_ns"]), int(d["frame_seq"])) for d in v))
        all_ok &= check(f"session {s}: inference intervals never overlap (one worker)",
                        all(spans[i][0] >= spans[i - 1][1] for i in range(1, len(spans))))
        seqs = [int(d["frame_seq"]) for d in v]
        all_ok &= check(f"session {s}: dispatched frame_seq strictly increasing (newest kept)",
                        all(seqs[i] > seqs[i - 1] for i in range(1, len(seqs))))
        all_ok &= check(f"session {s}: arrival <= dispatch <= inference start <= end",
                        all(f(d["arrival_ns"]) <= f(d["dispatch_ns"]) <= f(d["inference_start_ns"]) <= f(d["inference_end_ns"]) for d in v))
    if not inf:
        print("  n/a (no inference lines)")

    # --- scheduler ---
    print("\n== P0 scheduler evidence")
    rep = [l for l in lines if "event=latest_replaced" in l]
    print(f"  latest_replaced lines in log (sampled: first 20 then every 20th): {len(rep)}")
    for l in rep[:2]:
        print("   ", l[l.find("p0 event"):][:160])
    for s, v in summ.items():
        fin = [d for k, d, _ in v if k == "session_stop"]
        if fin:
            d = fin[-1]
            all_ok &= check(f"session {s}: max in-flight == 1", d.get("max_inflight") == "1", f"max_inflight={d.get('max_inflight')}")
            all_ok &= check(f"session {s}: max pending <= 1", f(d.get("max_pending")) is not None and f(d.get("max_pending")) <= 1, f"max_pending={d.get('max_pending')}")
            all_ok &= check(f"session {s}: every acquired Image closed", d.get("images_acquired") == d.get("images_closed"),
                            f"{d.get('images_acquired')} vs {d.get('images_closed')}")
            print(f"    replacement count (authoritative, from counters): {d.get('total_replaced')} of {d.get('total_offered')} offered; dispatched {d.get('total_dispatched')}")
    print(f"  stale_result lines: {len([l for l in lines if 'event=stale_result' in l])} (expected <=1 per stop: the job in flight at stop)")

    # --- display ---
    print("\n== Display updates")
    du = [(ts(l), l) for l in lines if "event=display_update " in l]
    print(f"  display_update events: {len(du)}")
    gaps = [(du[i][0] - du[i - 1][0]).total_seconds() for i in range(1, len(du))]
    if gaps:
        check("spacing >= ~1.0 s between updates", min(gaps) >= 0.95, f"min gap {min(gaps):.3f}s, median {st.median(gaps):.3f}s")
    fails = [l for l in lines if "Failed to update display" in l or "display_update_error" in l]
    print(f"  failed display updates: {len(fails)}")
    for l in fails[:3]:
        print("   ", l[:200])

    # --- resources ---
    if res_path:
        print("\n== Process resources (sampled)")
        rows = [r.split(",") for r in open(res_path).read().splitlines()[1:] if r and not r.startswith("#")]
        rows = [r for r in rows if len(r) >= 5]
        pss = [(f(r[0]), f(r[2])) for r in rows if f(r[2])]
        cpu = [f(r[3]) for r in rows if f(r[3]) is not None]
        thr = [f(r[4]) for r in rows if f(r[4])]
        if pss:
            first, last = pss[0], pss[-1]
            dur = max(last[0] - first[0], 1)
            print(f"  PSS: first={first[1] / 1024:.0f} MB last={last[1] / 1024:.0f} MB max={max(p for _, p in pss) / 1024:.0f} MB "
                  f"over {dur:.0f}s (trend {(last[1] - first[1]) / 1024 / (dur / 60):+.1f} MB/min)")
        if cpu:
            print(f"  CPU % (top, process): {stats(cpu)}")
        if thr:
            print(f"  threads: min={min(thr):.0f} max={max(thr):.0f}")
    print("\nINVARIANT CHECKS: " + ("ALL PASS" if all_ok else "SOME FAILED"))


if __name__ == "__main__":
    main()
