#!/usr/bin/env python3
"""Per-frame timeline of one labelled bottle event in one or more replay runs (Week 7, failure analysis R004).

Usage:  python3 -I event_timeline.py ANNOTATIONS CLIPS_ROOT RUNS_ROOT CLIP_ID [--policies P0,P2] [--repeat N]
                                     [--before-ms 300] [--after-ms 1500] [--out FILE.md]

For every delivered frame from `before` ms before the first labelled visible frame to `after` ms after it, one row per
frame: time since the first visible frame (replay clock), what the scheduler did with it (processed / the drop reason),
queue wait, result time since the first visible frame, detector verdict, the frame's change score (P2 rows) and the P2
slot. Uses the Week 5 event-metrics helpers (replay origin, clip index), so times match the Week 6 metrics. Nothing is
estimated: rows missing a value show "-".
"""
import argparse, os, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "week5"))
import event_metrics as em  # noqa: E402


def ms(ns):
    return None if ns is None else ns / 1e6


def fmt(v, spec="{:.0f}"):
    return "-" if v is None else spec.format(v)


def timeline(run, clip, ci, before_ns, after_ns):
    rows = em.load_rows(run["dir"])
    t0 = em.replay_origin(rows, ci["offset_by_pts"])
    out = []
    for e in clip["events"]:
        first = next((f for f in ci["frames"] if f["pts_us"] >= e["start"]), None)
        if first is None or t0 is None:
            out.append((e, None))
            continue
        ref = t0 + first["offset_ns"]
        sel = []
        for r in sorted(rows, key=lambda r: r["arrival_ns"]):
            cb = r.get("callback_ns")
            tcb = (cb - ref) if cb not in (None, -1) else (r["arrival_ns"] - ref)
            if not (-before_ns <= tcb <= after_ns):
                continue
            inside = e["start"] <= r["pts_us"] <= e["end"]
            fate = r["outcome"] if r["outcome"] != "dropped" else "drop:" + (r.get("drop_reason") or "?")
            wait = (r["dispatch_ns"] - r["arrival_ns"]) if r.get("dispatch_ns") else None
            res = (r["result_ns"] - ref) if r.get("result_ns") else None
            sel.append(dict(t=tcb, inside=inside, fate=fate, wait=wait, res=res, det=r.get("detected"),
                            conf=r.get("confidence"), chg=r.get("change"), slot=r.get("p2_slot"), dslot=r.get("p2_dispatch_slot")))
        out.append((e, sel))
    return out


def render(run, tl):
    lines = [f"### {run['clip']}  {run['policy']}{'' if run['threshold'] is None else ' t=%.6f' % run['threshold']}  repeat {run['repeat']}", ""]
    for e, sel in tl:
        if sel is None:
            lines.append("replay origin not found for this run")
            continue
        lines.append(f"event view={e.get('view')} visible {(e['end'] - e['start']) / 1000:.0f} ms; t = ms since first visible frame "
                     f"(deadline 1000); `*` = frame inside the labelled interval")
        lines.append("")
        lines.append("| t ms | in | fate | queue wait ms | result t ms | detected | conf | change | p2 slot > dispatch |")
        lines.append("|---:|:-:|---|---:|---:|:-:|---:|---:|---|")
        for s in sel:
            sl = "" if not s["slot"] else f"{s['slot']} > {s['dslot'] or '-'}"
            lines.append(f"| {s['t'] / 1e6:.0f} | {'*' if s['inside'] else ''} | {s['fate']} | {fmt(ms(s['wait']))} | {fmt(ms(s['res']))} | "
                         f"{'' if s['det'] is None else ('yes' if s['det'] else 'no')} | {fmt(s['conf'], '{:.2f}')} | {fmt(s['chg'], '{:.4f}')} | {sl} |")
        n_in = sum(1 for s in sel if s["inside"])
        n_proc = sum(1 for s in sel if s["inside"] and s["fate"] == "processed")
        n_det = sum(1 for s in sel if s["inside"] and s["det"])
        lines.append("")
        lines.append(f"Frames delivered inside the interval: {n_in}; processed: {n_proc}; detected: {n_det}.")
        lines.append("")
    return "\n".join(lines)


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("annotations"); ap.add_argument("clips_root"); ap.add_argument("runs_root"); ap.add_argument("clip_id")
    ap.add_argument("--policies", default="P0,P1,P2"); ap.add_argument("--repeat", type=int, default=None)
    ap.add_argument("--before-ms", type=float, default=300); ap.add_argument("--after-ms", type=float, default=1500)
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    ann = em.load_annotations(a.annotations)
    clip = ann[a.clip_id]
    ci = em.clip_index(a.clips_root, a.clip_id)
    want = set(a.policies.split(","))
    parts = []
    runs = [r for r in em.find_runs(a.runs_root) if r["clip"] == a.clip_id and r["policy"] in want and (a.repeat is None or r["repeat"] == a.repeat)]
    runs.sort(key=lambda r: (r["policy"], r["repeat"]))
    for run in runs:
        parts.append(render(run, timeline(run, clip, ci, a.before_ms * 1e6, a.after_ms * 1e6)))
    text = "\n".join(parts)
    if a.out:
        open(a.out, "w").write(text + "\n")
    else:
        print(text)
    return 0 if runs else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
