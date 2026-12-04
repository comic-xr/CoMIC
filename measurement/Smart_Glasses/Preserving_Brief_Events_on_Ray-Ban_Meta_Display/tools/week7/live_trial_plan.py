#!/usr/bin/env python3
"""Cue sheet for the supervisor's live trials (Week 7, requirement T4a): 3 two-minute sessions per policy.

Usage:  python3 -I live_trial_plan.py plan OUT.csv [--seed 692]
        python3 -I live_trial_plan.py check OUT.csv

Design (interpretation of "three two-minute live trials for each scheduling policy, stationary and head-motion conditions"):
9 sessions of 120 s, 3 per policy P0 / P1 / P2, the policy order drawn with a fixed seed (no policy is always first). Every session has
a stationary block (0-60 s: bottle on a table, the wearer lifts it into view for about 1 s at 3 cued moments) and a head-motion block
(60-120 s: bottle on a stand, the wearer turns the head across it at 3 cued moments). Cue moments are drawn per session with a fixed
seed, at least 12 s apart and at least 5 s from a block edge, so the 3 sessions of a policy do not share timings. If the supervisor prefers
separate sessions per condition the same generator can be run with --split (18 sessions of 120 s, one condition each). Nothing here
is a result: the cue sheet only tells the wearer when to act.
"""
import csv, os, random, sys

POLICIES = ["P0", "P1", "P2"]
SESSION_S = 120
MIN_GAP = 12
EDGE = 5


def cues(rng, lo, hi, n=3):
    while True:
        t = sorted(rng.randint(lo + EDGE, hi - EDGE) for _ in range(n))
        if all(b - a >= MIN_GAP for a, b in zip(t, t[1:])):
            return t


def plan(seed=692, split=False):
    rng = random.Random(seed)
    order = [p for p in POLICIES for _ in range(3)]
    rng.shuffle(order)
    rows = []
    sessions = [(p, c) for p in order for c in (("stationary", "head_motion") if split else ("both",))]
    for n, (pol, cond) in enumerate(sessions, 1):
        blocks = {"stationary": (0, 60), "head_motion": (60, 120)} if cond == "both" else {cond: (0, SESSION_S)}
        for b, (lo, hi) in blocks.items():
            for k, t in enumerate(cues(rng, lo, hi), 1):
                what = "lift the bottle into view for about 1 s, then lower it" if b == "stationary" else "turn the head across the bottle on the stand, then back"
                rows.append({"session": n, "policy": pol, "condition": b, "block_start_s": lo, "block_end_s": hi, "cue": k, "cue_time_s": t, "instruction": what})
    return rows


def check(rows):
    errs = []
    by = {}
    for r in rows:
        by.setdefault(int(r["session"]), []).append(r)
    pol = {s: {r["policy"] for r in rs} for s, rs in by.items()}
    if any(len(v) != 1 for v in pol.values()):
        errs.append("a session has more than one policy")
    per_policy = {p: sum(1 for s, v in pol.items() if p in v) for p in POLICIES}
    if len(set(per_policy.values())) != 1:
        errs.append(f"unequal sessions per policy {per_policy}")
    for s, rs in by.items():
        for b in {r["condition"] for r in rs}:
            t = sorted(int(r["cue_time_s"]) for r in rs if r["condition"] == b)
            lo, hi = int(next(r for r in rs if r["condition"] == b)["block_start_s"]), int(next(r for r in rs if r["condition"] == b)["block_end_s"])
            if len(t) != 3 or any(x < lo + EDGE or x > hi - EDGE for x in t) or any(y - x < MIN_GAP for x, y in zip(t, t[1:])):
                errs.append(f"session {s} {b}: bad cues {t}")
    return errs


def main(argv):
    if argv and argv[0] == "plan" and len(argv) >= 2:
        seed = int(argv[argv.index("--seed") + 1]) if "--seed" in argv else 692
        rows = plan(seed, "--split" in argv)
        with open(argv[1], "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
        print(f"{len({r['session'] for r in rows})} sessions, {len(rows)} cues -> {argv[1]}")
        return 0
    if argv and argv[0] == "check" and len(argv) == 2:
        with open(argv[1], newline="") as fh:
            errs = check(list(csv.DictReader(fh)))
        print("OK" if not errs else "\n".join(errs))
        return 1 if errs else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
