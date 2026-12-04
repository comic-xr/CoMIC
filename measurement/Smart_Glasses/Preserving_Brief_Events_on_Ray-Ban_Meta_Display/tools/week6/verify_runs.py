#!/usr/bin/env python3
"""Independent raw-log checks of Week 6 replay runs (does not import the metrics code).

Usage:
  python3 -I verify_runs.py RUNS_ROOT SPLIT.json FROZEN.json --set dev|test [--calib CALIB_RUNS_ROOT ...]
      [--metrics week6_metrics.json] [--json out.json]

Per run: folder name == stats policy / threshold / repeat; P2 threshold == frozen value, P0/P1 have none; one git
commit for all runs; fresh scheduler state (one session, session id 1, frame_seq 1..n without gaps, every row's
policy == run policy); rows == offered; processed == completed; dispatched rows == dispatched; per-row time order
callback <= arrival <= dispatch <= inference_start <= inference_end <= result; no negative latency; processed rows
that lost only dispatch_ns to the known FrameLedger ordering race are listed as warnings; P2 rows carry a
p2_slot and P0/P1 rows do not; pending/in-flight bounds; run matrix complete (every clip of the set x policy x repeat
exactly once); clips belong to the requested set only. --calib: every clip in the given calibration folders must be a
development clip (no test leakage into threshold choice). --metrics: the end-to-end latency median and the processed
count per policy recomputed here from raw rows must equal week6_metrics.json.
Exit status 1 on any failure.
"""
import glob, json, math, os, re, statistics, sys
from collections import defaultdict

CAP = {"P0": 1, "P1": 3, "P2": 2}


def rows_of(d):
    out = []
    for f in sorted(glob.glob(os.path.join(d, "frame_events", "*.jsonl"))):
        out += [json.loads(l) for l in open(f) if l.strip()]
    return out, len(glob.glob(os.path.join(d, "frame_events", "*.jsonl")))


def check_run(d, frozen_thr):
    p = []
    st = json.load(open(os.path.join(d, "stats.json")))
    name = os.path.basename(d)
    m = re.fullmatch(r"(P[012])(?:-t([0-9.]+))?-r(\d+)", name)
    if not m:
        return st, [f"bad run folder name {name}"], [], []
    pol, thr, rep = m.group(1), m.group(2), int(m.group(3))
    if (st["policy"], st["repeat"]) != (pol, rep):
        p.append("folder name != stats policy/repeat")
    if pol == "P2":
        if thr is None or st["threshold"] is None or abs(st["threshold"] - frozen_thr) > 5e-7 or abs(float(thr) - frozen_thr) > 5e-7:
            p.append(f"P2 threshold {st['threshold']} != frozen {frozen_thr}")
    elif st["threshold"] is not None or thr is not None:
        p.append("threshold set on a non-P2 run")
    if st.get("speed") != 1.0:
        p.append(f"replay speed {st.get('speed')}")
    rows, nfiles = rows_of(d)
    if nfiles != 1:
        p.append(f"{nfiles} frame-event files (expected 1 session)")
    if {r.get("session") for r in rows} != {1}:
        p.append("session id != 1 (scheduler not fresh)")
    seqs = sorted(r["frame_seq"] for r in rows)
    if seqs != list(range(1, len(rows) + 1)):
        p.append("frame_seq not 1..n")
    if any(r.get("policy") != pol for r in rows):
        p.append("row policy != run policy")
    if len(rows) != st["offered"]:
        p.append(f"rows {len(rows)} != offered {st['offered']}")
    proc = [r for r in rows if r["outcome"] == "processed"]
    if len(proc) != st["completed"]:
        p.append(f"processed {len(proc)} != completed {st['completed']}")
    # Known ledger race (FrameScheduler.offer logs ARRIVAL_PENDING after releasing the lock; if the worker dispatches
    # the frame in that gap, FrameLedger sees DISPATCH_FROM_QUEUE before the row exists and loses dispatch_ns only).
    # Such a row is processed with inference times; it is counted as a warning, any other mismatch is a failure.
    lost_dispatch = [r for r in proc if r.get("dispatch_ns") is None and r.get("inference_start_ns") is not None]
    if sum(1 for r in rows if r.get("dispatch_ns") is not None) + len(lost_dispatch) != st["dispatched"]:
        p.append("dispatched rows != dispatched")
    w = [f"{len(lost_dispatch)} processed row(s) without dispatch_ns (ledger race)"] if lost_dispatch else []
    if st["max_pending"] > CAP[pol] or st["max_inflight"] > 1:
        p.append("pending/in-flight bound exceeded")
    if st.get("failed"):
        p.append(f"{st['failed']} failed inferences")
    bad_order = 0
    for r in rows:
        chain = [r.get("callback_ns"), r.get("arrival_ns"), r.get("dispatch_ns"), r.get("inference_start_ns"),
                 r.get("inference_end_ns"), r.get("result_ns")]
        chain = [x for x in chain if x not in (None, -1)]
        if any(b < a for a, b in zip(chain, chain[1:])):
            bad_order += 1
        has_slot = "p2_slot" in r
        if (pol == "P2") != has_slot:
            p.append("p2_slot presence does not match policy")
            break
    if bad_order:
        p.append(f"{bad_order} rows with timestamps out of order")
    e2e = [r["result_ns"] - r["callback_ns"] for r in proc if r.get("callback_ns") not in (None, -1)]
    return st, p, e2e, w


def main(argv):
    args = list(argv)
    opts = defaultdict(list)
    for k in ("--set", "--calib", "--metrics", "--json", "--repeats"):
        while k in args:
            i = args.index(k); opts[k].append(args[i + 1]); del args[i:i + 2]
    if len(args) != 3 or not opts["--set"]:
        print(__doc__)
        return 2
    runs_root, split_p, frozen_p = args
    split = json.load(open(split_p))
    frozen = json.load(open(frozen_p))["p2_threshold"]
    want_set = {"dev": "development", "test": "test"}[opts["--set"][0]]
    clips = set(split[want_set])
    other = set(split["test" if want_set == "development" else "development"])
    problems, warnings = [], []
    seen = defaultdict(int)
    commits = set()
    e2e_by_pol = defaultdict(list)
    proc_by_pol = defaultdict(int)
    nruns = 0
    for sp in sorted(glob.glob(os.path.join(runs_root, "*", "*", "stats.json"))):
        d = os.path.dirname(sp)
        st, p, e2e, w = check_run(d, frozen)
        nruns += 1
        clip = os.path.basename(os.path.dirname(d))
        if st["clip"] != clip:
            p.append("stats clip != folder clip")
        if clip in other:
            p.append(f"clip belongs to the {'test' if want_set == 'development' else 'development'} set")
        elif clip not in clips:
            p.append("clip not in the split")
        seen[(clip, st["policy"], st["repeat"])] += 1
        commits.add(st.get("git_commit"))
        e2e_by_pol[st["policy"]] += e2e
        proc_by_pol[st["policy"]] += st["completed"]
        problems += [f"{clip} {os.path.basename(d)}: {x}" for x in p]
        warnings += [f"{clip} {os.path.basename(d)}: {x}" for x in w]
    reps = int(opts["--repeats"][0]) if opts["--repeats"] else (3 if want_set == "test" else 1)  # Week 6 defaults; --repeats for Week 7 runs
    for c in sorted(clips):
        for pol in CAP:
            for k in range(1, reps + 1):
                n = seen.get((c, pol, k), 0)
                if n != 1:
                    problems.append(f"matrix: {c} {pol} r{k} present {n} times")
    if len(commits) != 1:
        problems.append(f"runs from several builds: {sorted(map(str, commits))}")
    for cal in opts["--calib"]:
        for d in sorted(glob.glob(os.path.join(cal, "live-*"))):
            if os.path.basename(d) not in split["development"]:
                problems.append(f"leakage: calibration folder {cal} contains non-development clip {os.path.basename(d)}")
    recomputed = {pol: {"e2e_ms_median": statistics.median(v) / 1e6 if v else None, "processed": proc_by_pol[pol],
                        "negative_e2e": sum(1 for x in v if x < 0)} for pol, v in sorted(e2e_by_pol.items())}
    for pol, r in recomputed.items():
        if r["negative_e2e"]:
            problems.append(f"{pol}: {r['negative_e2e']} negative end-to-end latencies")
    if opts["--metrics"]:
        S = {s["policy"]: s for s in json.load(open(opts["--metrics"][0]))["summary"]}
        for pol, r in recomputed.items():
            s = S.get(pol)
            if s is None or s["processed"] != r["processed"] or not math.isclose(s["e2e_latency_ms_median"], r["e2e_ms_median"], rel_tol=1e-9):
                problems.append(f"{pol}: metrics file disagrees with raw logs ({s and s['processed']} vs {r['processed']}, "
                                f"{s and s['e2e_latency_ms_median']} vs {r['e2e_ms_median']})")
    out = {"set": want_set, "runs": nruns, "expected_runs": len(clips) * 3 * reps, "git_commits": sorted(map(str, commits)),
           "frozen_threshold": frozen, "recomputed": recomputed, "problems": problems, "warnings": warnings, "passed": not problems}
    if opts["--json"]:
        json.dump(out, open(opts["--json"][0], "w"), indent=1)
    print(json.dumps({k: out[k] for k in ("set", "runs", "expected_runs", "git_commits", "passed")}))
    print(json.dumps(recomputed))
    for x in problems[:40]:
        print("FAIL", x)
    for x in warnings[:40]:
        print("WARN", x)
    return 0 if not problems and nruns == out["expected_runs"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
