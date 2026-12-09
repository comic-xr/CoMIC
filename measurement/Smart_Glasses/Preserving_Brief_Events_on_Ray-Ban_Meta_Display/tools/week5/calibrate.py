#!/usr/bin/env python3
"""Week 5: choose and freeze P2's single change threshold from DEVELOPMENT clips only.

Usage:
  python3 -I calibrate.py candidates ANNOTATIONS.csv SPLIT.json CLIPS_ROOT SCORE_RUNS_ROOT [--pool all|absent] [--out candidates.json]
  python3 -I calibrate.py select ANNOTATIONS.csv SPLIT.json CLIPS_ROOT CALIB_RUNS_ROOT CANDIDATES.json [--out frozen_settings.json]
  (--allow-multi: dry runs only, several labelled events in one clip)

candidates  Pooled distribution of the normalized change score (change_score / 255, the units of the app's
            p2_threshold file) over every scored frame of the development clips, from P0 replays run with
            log_change=1 (Week5ReplayTest). Candidate thresholds = 70th, 85th, 95th percentiles (proposal section 4).
            --pool all (default): every development frame, i.e. static views, head turns, hand/lighting changes and
            bottle entries, as the proposal describes ("static scenes and head turns"). --pool absent: only frames
            outside annotated bottle intervals. Also reports the scores of annotated bottle-entry frames, so the
            report can show where entries fall relative to the candidates.
select      Reads the P2 calibration replays of the development clips (one run set per candidate threshold) and
            applies the selection rule below, then writes frozen_settings.json. It refuses to run if any run in
            CALIB_RUNS_ROOT is from a TEST clip.

Selection rule (fixed before any Week 5 footage was recorded):
  1. highest development on-time event recall (events detected within 1 s, counted over all repeats);
  2. tie -> fewest false reports per minute of negative development footage;
  3. tie -> fewer protected admissions (less protection spent on non-events);
  4. tie -> the higher threshold.
"""
import json, math, os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import event_metrics as em  # noqa: E402

PCTS = (0.70, 0.85, 0.95)


def pct(sorted_xs, p):
    return sorted_xs[max(0, math.ceil(p * len(sorted_xs)) - 1)] if sorted_xs else None


def load_split(path):
    with open(path) as fh:
        s = json.load(fh)
    return set(s["development"]), set(s["test"])


def candidates(ann_path, split_path, clips_root, runs_root, pool="all", allow_multi=False):
    dev, test = load_split(split_path)
    ann = em.load_annotations(ann_path, allow_multi)
    scores, entry_scores, used, per_clip = [], [], set(), {}
    for run in em.find_runs(runs_root):
        if run["clip"] in test:
            raise SystemExit(f"refusing: score run for TEST clip {run['clip']}")
        if run["clip"] not in dev or run["policy"] != "P0":
            continue
        if run["clip"] in used:
            continue  # one score run per clip (scores do not depend on the policy or repeat)
        used.add(run["clip"])
        evs = ann[run["clip"]]["events"]
        rows = sorted(em.load_rows(run["dir"]), key=lambda r: r["arrival_ns"])
        cs = []
        for r in rows:
            s = r.get("change_score")
            if s is None:
                continue
            c = s / 255.0
            inside = em.in_any(r["pts_us"], evs)
            if pool == "all" or not inside:
                scores.append(c)
                cs.append(c)
        # score of the first offered frame of each bottle entry (and the max over the first 3 offered frames)
        for e in evs:
            ev = [r for r in rows if e["start"] <= r["pts_us"] <= e["end"] and r.get("change_score") is not None]
            if ev:
                entry_scores.append({"clip": run["clip"], "first": ev[0]["change_score"] / 255.0,
                                     "max_first3": max(r["change_score"] for r in ev[:3]) / 255.0})
        per_clip[run["clip"]] = {"scored": len(cs), "p95": pct(sorted(cs), 0.95)}
    missing = sorted(dev - used)
    if missing:
        raise SystemExit(f"no P0 score run (log_change=1) for development clips: {missing}")
    scores.sort()
    cand = {"p%d" % round(p * 100): pct(scores, p) for p in PCTS}
    return {"pool": pool, "development_clips": sorted(dev), "scored_frames": len(scores),
            "candidates": cand, "pooled": {"p50": pct(scores, 0.5), "p99": pct(scores, 0.99), "max": scores[-1] if scores else None},
            "per_clip": per_clip, "bottle_entry_scores": entry_scores,
            "entries_above": {k: sum(1 for e in entry_scores if e["max_first3"] > v) for k, v in cand.items()}}


def rank_key(s):
    fr = s["false_reports_per_neg_min"]
    return (-(s["on_time_recall"] or 0.0), fr if fr is not None else float("inf"), s["protected_admissions"], -(s["threshold"] or 0.0))


def select(ann_path, split_path, clips_root, runs_root, cand_path, allow_multi=False):
    dev, test = load_split(split_path)
    with open(cand_path) as fh:
        cand = json.load(fh)
    wanted = {k: round(v, 6) for k, v in cand["candidates"].items()}
    runs = em.find_runs(runs_root)
    bad = sorted({r["clip"] for r in runs} & test)
    if bad:
        raise SystemExit(f"refusing: calibration runs contain TEST clips {bad}")
    results, summary = em.evaluate(ann_path, clips_root, runs_root, clip_filter=dev, allow_multi=allow_multi)
    p2 = [s for s in summary if s["policy"] == "P2" and s["threshold"] is not None
          and round(float(s["threshold"]), 6) in wanted.values()]
    if len(p2) != len(wanted):
        raise SystemExit(f"expected P2 runs for {sorted(wanted.values())}, found {[s['threshold'] for s in p2]}")
    clips_seen = {r["clip"] for r in results}
    if clips_seen != dev:
        raise SystemExit(f"calibration runs must cover exactly the development clips; missing {sorted(dev - clips_seen)}")
    ranked = sorted(p2, key=rank_key)
    best = ranked[0]
    name = next(k for k, v in wanted.items() if v == round(float(best["threshold"]), 6))
    return {
        "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "p2_threshold": round(float(best["threshold"]), 6), "p2_threshold_candidate": name,
        "rule": "max dev on-time recall; tie -> min false reports/neg-min; tie -> fewer protected admissions; tie -> higher threshold",
        "candidates": cand["candidates"], "candidate_pool": cand.get("pool"),
        "development_clips": sorted(dev), "test_clips": sorted(test),
        "table": [{k: s[k] for k in ("threshold", "events", "on_time", "on_time_recall", "missed", "late", "response_ms_median",
                                     "false_reports_per_neg_min", "protected_admissions", "feature_cpu_ms_median", "runs")}
                  for s in ranked],
        "fixed_settings": {"detector": "EfficientDet-Lite0, label bottle, score >= 0.5, IMAGE mode, 1 worker",
                           "stream": "MEDIUM 24 fps HEVC", "thumbnail": "96x72 luma, normalized mean abs diff",
                           "deadline_s": 1.0, "false_report_grouping_s": 0.5},
    }


def _opt(args, flag, default):
    if flag in args:
        i = args.index(flag)
        v = args[i + 1]
        del args[i:i + 2]
        return v
    return default


def main(argv):
    if not argv or argv[0] not in ("candidates", "select"):
        print(__doc__)
        return 2
    cmd, args = argv[0], list(argv[1:])
    out = _opt(args, "--out", None)
    multi = "--allow-multi" in args
    if multi:
        args.remove("--allow-multi")  # dry runs only: several events per clip
    if cmd == "candidates":
        pool = _opt(args, "--pool", "all")
        if pool not in ("all", "absent") or len(args) != 4:
            print(__doc__)
            return 2
        res = candidates(*args, pool=pool, allow_multi=multi)
    else:
        if len(args) != 5:
            print(__doc__)
            return 2
        res = select(*args, allow_multi=multi)
    print(json.dumps(res, indent=1))
    if out:
        with open(out, "w") as fh:
            json.dump(res, fh, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
