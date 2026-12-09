#!/usr/bin/env python3
"""Event-level paired statistics for the Week 6 held-out comparison (Week 7, R008). Read-only on per_event.csv.

Usage: python3 -I paired_stats.py PER_EVENT.csv OUT.json [--seed 692] [--boot 20000]

Unit of analysis = the labelled bottle event (11 events). The 3 repeats of an event are replays of the same recording, so
they are averaged per event first (on-time fraction in {0, 1/3, 2/3, 1}); they are NOT treated as independent samples.
Reports, for each policy, the mean on-time fraction with a percentile bootstrap 95% CI over events, and for each pair the
mean paired difference with a bootstrap CI, an exact two-sided sign test on events with non-zero difference, and the
counts of events won / lost / tied. 11 events and 3 repeats of one phone give wide intervals; this describes the data,
it is not a generalisation to other scenes, bottles or users.
"""
import csv, json, random, sys, itertools, collections
from math import comb

def sign_p(w, l):
    n = w + l
    if n == 0:
        return 1.0
    k = min(w, l)
    return min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n)

def main(argv):
    seed = 692; boot = 20000
    if "--seed" in argv: seed = int(argv[argv.index("--seed") + 1])
    if "--boot" in argv: boot = int(argv[argv.index("--boot") + 1])
    rows = list(csv.DictReader(open(argv[0])))
    pols = sorted({r["policy"] for r in rows})
    ev = collections.defaultdict(lambda: collections.defaultdict(list))
    for r in rows:
        ev[(r["clip"], r["event"])][r["policy"]].append(1.0 if r["on_time"] in ("True", "true", "1") else 0.0)
    keys = sorted(ev)
    frac = {p: [sum(ev[k][p]) / len(ev[k][p]) for k in keys] for p in pols}
    rng = random.Random(seed)
    idx = [[rng.randrange(len(keys)) for _ in keys] for _ in range(boot)]
    pct = lambda xs, q: sorted(xs)[min(len(xs) - 1, int(q * len(xs)))]
    out = {"events": len(keys), "repeats_per_event": sorted({len(v) for k in keys for v in ev[k].values()}), "bootstrap": boot, "seed": seed,
           "per_policy": {}, "pairs": {}, "event_fractions": {p: [round(x, 3) for x in frac[p]] for p in pols}}
    for p in pols:
        m = sum(frac[p]) / len(keys)
        bs = [sum(frac[p][i] for i in b) / len(keys) for b in idx]
        out["per_policy"][p] = {"mean_on_time_fraction": round(m, 4), "ci95": [round(pct(bs, .025), 4), round(pct(bs, .975), 4)]}
    for a, b in itertools.combinations(pols, 2):
        d = [frac[b][i] - frac[a][i] for i in range(len(keys))]
        bs = [sum(d[i] for i in bb) / len(keys) for bb in idx]
        w = sum(x > 0 for x in d); l = sum(x < 0 for x in d); t = sum(x == 0 for x in d)
        out["pairs"][f"{b}-{a}"] = {"mean_diff": round(sum(d) / len(keys), 4), "ci95": [round(pct(bs, .025), 4), round(pct(bs, .975), 4)],
                                    "events_better": w, "events_worse": l, "events_tied": t, "sign_test_p": round(sign_p(w, l), 4)}
    json.dump(out, open(argv[1], "w"), indent=1)
    print(json.dumps(out, indent=1))

if __name__ == "__main__":
    main(sys.argv[1:])
