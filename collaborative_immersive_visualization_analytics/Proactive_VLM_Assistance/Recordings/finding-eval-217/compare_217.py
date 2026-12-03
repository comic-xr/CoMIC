"""Compares two row-Findings-on Finding eval runs (argv[1] master, argv[2] #217): unfinished share, why runs ended,
Findings naming a record id, and a paired sign-flip test over offers on the unfinished share."""
import json
import random
import re
import sys
from collections import Counter, defaultdict

ID = re.compile(r"\b[DV]\d+\b")


def load(folder):
    return [json.loads(line) for line in open(folder + "/samples.jsonl", encoding="utf-8")]


def offer_key(s):
    return (s["case"], s["of_run"], s["of_sample"])


runs = {"master": load(sys.argv[1]), "#217": load(sys.argv[2])}
for name, samples in runs.items():
    n = len(samples)
    unfinished = [s for s in samples if s["finding"] is None]
    given = [s for s in samples if s["finding"] is not None]
    with_ids = [s for s in given if ID.search(s["finding"]["title"] + " " + s["finding"]["label"])]
    print("==", name, "runs", n)
    print("  unfinished %d/%d (%.1f%%)" % (len(unfinished), n, 100 * len(unfinished) / n))
    print("  reasons", Counter((s["unfinished"], s["failed_check"]) for s in unfinished).most_common())
    print("  Findings given %d; naming a record id %d (%.1f%% of given)" % (
        len(given), len(with_ids), 100 * len(with_ids) / max(1, len(given))))
    print("  Findings citing rows %d, whole Chart %d" % (
        sum(1 for s in given if s["finding"]["cited_ids"]), sum(1 for s in given if not s["finding"]["cited_ids"])))

# Paired by offer: each offer's unfinished share under #217 minus under master.
share = {name: defaultdict(list) for name in runs}
for name, samples in runs.items():
    for s in samples:
        share[name][offer_key(s)].append(s["finding"] is None)
both = sorted(set(share["master"]) & set(share["#217"]))
diffs = [sum(share["#217"][k]) / len(share["#217"][k]) - sum(share["master"][k]) / len(share["master"][k])
         for k in both]
observed = sum(diffs) / len(diffs)
rng = random.Random(217)
trials = 20000
extreme = sum(1 for _ in range(trials)
              if abs(sum(d if rng.random() < 0.5 else -d for d in diffs) / len(diffs)) >= abs(observed) - 1e-12)
print("paired over %d offers: unfinished %+.1f points under #217, sign-flip p = %.3f" % (
    len(both), 100 * observed, extreme / trials))

# By case, as the eval's own report: each case's mean difference, exact sign-flip over cases.
by_case = defaultdict(list)
for k, d in zip(both, diffs):
    by_case[k[0]].append(d)
case_diffs = [sum(v) / len(v) for v in by_case.values()]
mean = sum(case_diffs) / len(case_diffs)
from itertools import product  # noqa: E402
flips = [abs(sum(s * d for s, d in zip(signs, case_diffs)) / len(case_diffs))
         for signs in product((1, -1), repeat=len(case_diffs))]
p = sum(1 for f in flips if f >= abs(mean) - 1e-12) / len(flips)
print("by case over %d cases: unfinished %+.1f points under #217, exact sign-flip p = %.3f" % (
    len(case_diffs), 100 * mean, p))
for case, v in sorted(by_case.items()):
    print("   %-45s %+.1f points over %d offers" % (case, 100 * sum(v) / len(v), len(v)))
