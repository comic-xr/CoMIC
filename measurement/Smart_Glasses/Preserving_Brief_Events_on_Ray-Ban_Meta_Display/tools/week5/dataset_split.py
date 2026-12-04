#!/usr/bin/env python3
"""Week 5 PREPARATION: validate clip annotations and make the development / held-out test split.

Usage:
  python3 -I dataset_split.py annotations.csv [--seed 692] [--dev 8] [--out split.json]

Does NOT record, annotate, calibrate or evaluate anything. It only checks an annotation table against the
proposal's dataset design and assigns clips to development vs test, deterministically.

annotations.csv columns (one row per recorded clip, written by hand after recording):
  clip_id            directory name under files/clips/ (e.g. live-1791836053953)
  session            recording session label (clips from one sitting share it; the split keeps sessions whole
                     where possible)
  target             "pos" (exactly one bottle appearance) or "neg" (no bottle)
  duration_class     "0.5" or "1.5" for pos clips (approximate visible duration), "" for neg
  view               "stationary" | "head_turn" (pos), "hand" | "lighting" | "stationary" | "head_turn" (neg)
  event_start_pts_us first RECEIVED frame (SDK pts, us) where the bottle is visible; "" for neg
  event_end_pts_us   last received frame where it is visible; "" for neg

Proposal targets (section 5): 24 clips of about 30 s = 16 pos + 8 neg; both durations; stationary and head
turns; negatives with hand movement or lighting change. Split: 8 development + 16 test, both splits containing
pos and neg, split by session where possible. Reduced scope (section 6): 12 clips, 4 dev + 8 test.

Split rule (fixed before any footage exists): sessions are shuffled with the seed and assigned whole to the
development split while that keeps it <= --dev clips and does not use up every pos or neg clip; remaining
development places are filled per stratum (target, duration_class) from the leftover clips in seeded order.
The output records which clips were assigned and the seed; re-running gives the same split.
"""
import csv
import json
import random
import sys
from collections import Counter, defaultdict

POS_VIEWS = {"stationary", "head_turn"}
NEG_VIEWS = {"hand", "lighting", "stationary", "head_turn"}


def load(path):
    with open(path, newline="") as fh:
        return [{k: (v or "").strip() for k, v in r.items()} for r in csv.DictReader(fh)]


def validate(rows):
    """Returns (errors, warnings) as lists of strings."""
    err, warn = [], []
    ids = Counter(r["clip_id"] for r in rows)
    err += [f"duplicate clip_id {k}" for k, v in ids.items() if v > 1]
    for r in rows:
        cid = r["clip_id"]
        if r["target"] not in ("pos", "neg"):
            err.append(f"{cid}: target must be pos/neg")
            continue
        if r["target"] == "pos":
            if r["duration_class"] not in ("0.5", "1.5"):
                err.append(f"{cid}: pos clip needs duration_class 0.5 or 1.5")
            if r["view"] not in POS_VIEWS:
                err.append(f"{cid}: pos view must be one of {sorted(POS_VIEWS)}")
            try:
                s, e = int(r["event_start_pts_us"]), int(r["event_end_pts_us"])
                if e < s:
                    err.append(f"{cid}: event end before start")
                else:
                    dur = (e - s) / 1e6
                    want = float(r["duration_class"] or 0)
                    if want and not (0.5 * want <= dur <= 2.0 * want):
                        warn.append(f"{cid}: annotated visible duration {dur:.2f}s far from class {want}s")
            except ValueError:
                err.append(f"{cid}: pos clip needs integer event_start_pts_us / event_end_pts_us")
        else:
            if r["duration_class"] or r["event_start_pts_us"] or r["event_end_pts_us"]:
                err.append(f"{cid}: neg clip must not have duration or event times")
            if r["view"] not in NEG_VIEWS:
                err.append(f"{cid}: neg view must be one of {sorted(NEG_VIEWS)}")
        if not r["session"]:
            err.append(f"{cid}: session label missing")
    pos = [r for r in rows if r["target"] == "pos"]
    neg = [r for r in rows if r["target"] == "neg"]
    n = len(rows)
    if n not in (24, 12):
        warn.append(f"{n} clips (proposal: 24, or 12 in the reduced plan)")
    if n == 24 and (len(pos), len(neg)) != (16, 8):
        warn.append(f"pos/neg = {len(pos)}/{len(neg)} (proposal: 16/8)")
    for need in ("0.5", "1.5"):
        if not any(r["duration_class"] == need for r in pos):
            err.append(f"no pos clip with duration_class {need}")
    for need in ("stationary", "head_turn"):
        if not any(r["view"] == need for r in pos):
            err.append(f"no pos clip with view {need}")
    if not any(r["view"] in ("hand", "lighting") for r in neg):
        warn.append("no negative clip with hand movement or lighting change")
    return err, warn


def split(rows, dev_size, seed):
    rnd = random.Random(seed)
    sessions = defaultdict(list)
    for r in sorted(rows, key=lambda r: r["clip_id"]):
        sessions[r["session"]].append(r)
    order = sorted(sessions)
    rnd.shuffle(order)
    total = Counter(r["target"] for r in rows)
    dev = []
    for s in order:
        cand = dev + sessions[s]
        c = Counter(r["target"] for r in cand)
        if len(cand) <= dev_size and c["pos"] < total["pos"] and c["neg"] < total["neg"]:
            dev = cand
    # fill remaining places by stratum, keeping pos/neg proportions close to the whole set
    rest = [r for r in rows if r not in dev]
    rnd.shuffle(rest)
    strata = defaultdict(list)
    for r in rest:
        strata[(r["target"], r["duration_class"])].append(r)
    want_pos = round(dev_size * total["pos"] / max(1, len(rows)))
    while len(dev) < dev_size and rest:
        c = Counter(r["target"] for r in dev)
        tgt = "pos" if c["pos"] < want_pos else "neg"
        keys = sorted(k for k in strata if k[0] == tgt and strata[k]) or sorted(k for k in strata if strata[k])
        # the stratum least represented in dev so far
        dc = Counter((r["target"], r["duration_class"]) for r in dev)
        k = min(keys, key=lambda k: (dc[k], k))
        r = strata[k].pop(0)
        dev.append(r)
        rest.remove(r)
    test = [r for r in rows if r not in dev]
    return dev, test


def describe(rs):
    return {"clips": len(rs), "pos": sum(r["target"] == "pos" for r in rs), "neg": sum(r["target"] == "neg" for r in rs),
            "pos_0.5": sum(r["duration_class"] == "0.5" for r in rs), "pos_1.5": sum(r["duration_class"] == "1.5" for r in rs),
            "views": dict(Counter(r["view"] for r in rs)), "sessions": sorted({r["session"] for r in rs})}


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    seed, dev_size, out = 692, None, None
    args = list(argv)
    for flag in ("--seed", "--dev", "--out"):
        if flag in args:
            i = args.index(flag)
            val = args[i + 1]
            del args[i:i + 2]
            if flag == "--seed":
                seed = int(val)
            elif flag == "--dev":
                dev_size = int(val)
            else:
                out = val
    rows = load(args[0])
    err, warn = validate(rows)
    for w in warn:
        print("WARNING:", w)
    for e in err:
        print("ERROR:", e)
    if err:
        return 1
    if dev_size is None:
        dev_size = 8 if len(rows) >= 24 else max(1, len(rows) // 3)
    dev, test = split(rows, dev_size, seed)
    res = {"seed": seed, "dev_size": dev_size, "development": [r["clip_id"] for r in dev],
           "test": [r["clip_id"] for r in test], "dev_summary": describe(dev), "test_summary": describe(test),
           "shared_sessions": sorted({r["session"] for r in dev} & {r["session"] for r in test})}
    for name in ("dev_summary", "test_summary"):
        print(name, res[name])
    if res["shared_sessions"]:
        print("NOTE: sessions split across dev/test (unavoidable with this session layout):", res["shared_sessions"])
    for name, rs in (("development", dev), ("test", test)):
        c = Counter(r["target"] for r in rs)
        if not c["pos"] or not c["neg"]:
            print(f"ERROR: {name} split lacks pos or neg clips")
            return 1
    if out:
        with open(out, "w") as fh:
            json.dump(res, fh, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
