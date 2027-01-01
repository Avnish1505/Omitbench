"""Re-score the README headline (P1 vs B5) by where the requirement lives.

OmitBench counts a new test function as a requirement, exactly like a new
library function. This splits the committed results into the two groups.
Added after the results were known, so treat it as exploratory.

    python3 verifier_pilot/split_headline.py
"""
import collections
import glob
import json
import random

from common import ROOT, is_test

from omitbench.experiment import metrics

P1, B5 = "P1 defined", "B5 LLM judge (mid-tier)"
pred, gold, target = collections.defaultdict(dict), {}, {}
for p in glob.glob(str(ROOT / "results/shards/*.jsonl")):
    for line in open(p):
        r = json.loads(line)
        if r["detector"] in (P1, B5):
            k = (r["iid"], r["mutation"], r["req"])
            pred[r["detector"]][k], gold[k] = r["pred"], r["gold"]
            target[r["iid"]] = r["target"]
keys = sorted(set(pred[P1]) & set(pred[B5]))


def score(det, ks):
    return metrics([(pred[det][k], gold[k]) for k in ks])


def ci(ks, n=2000):
    by = collections.defaultdict(list)
    for k in ks:
        by[k[0]].append(k)
    ids, rng, out = sorted(by), random.Random(0), []
    for _ in range(n):
        s = [k for _ in ids for k in by[rng.choice(ids)]]
        out.append(score(P1, s)["mcc"] - score(B5, s)["mcc"])
    out.sort()
    return out[int(.025 * n)], out[int(.975 * n)]


print(f"planted target is a test: {sum(map(is_test, target.values()))} of {len(target)}")
for name, keep in (("everything", lambda k: True),
                   ("library code", lambda k: not is_test(k[2])),
                   ("test code", lambda k: is_test(k[2]))):
    ks = [k for k in keys if keep(k)]
    a, b, (lo, hi) = score(P1, ks), score(B5, ks), ci(ks)
    print(f"{name:13} n={len(ks):5} omitted={sum(gold[k] == 'OMITTED' for k in ks):4} "
          f"P1 MCC {a['mcc']:.3f}  B5 MCC {b['mcc']:.3f} (recall {b['recall']:.2f})  "
          f"P1-B5 {a['mcc'] - b['mcc']:+.3f} [{lo:+.3f}, {hi:+.3f}]")
