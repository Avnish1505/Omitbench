"""Re-score every detector on library code and on test code separately.

OmitBench counts a new test function as a requirement, exactly like a new
library function, and most of the corpus is test functions. This splits the
committed per-requirement records into the two groups. It was written after the
results were known, so it is exploratory. No API calls.

    python3 scripts/split_by_location.py
"""
import collections
import glob
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from omitbench.experiment import metrics  # noqa: E402

P1, B3, B4, B5 = ("P1 defined", "B3 line-grep (no AST)", "B4 LLM judge (gpt-oss-120b)",
                  "B5 LLM judge (mid-tier)")
JEV1, JEV3 = "B7 Jev (single)", "B7 Jev (split)"
DETECTORS = (P1, B3, B4, B5, JEV1, JEV3)
PAIRS = ((P1, B3), (P1, B4), (P1, B5), (JEV1, B5), (JEV3, B5))


def is_test(path):
    parts = path.split("::")[0].split("/")
    name = parts[-1]
    return (any(p in ("tests", "test", "testsuite") for p in parts[:-1])
            or name in ("tests.py", "test.py", "conftest.py")
            or name.startswith("test_") or name.endswith("_test.py"))


pred, gold, target = collections.defaultdict(dict), {}, {}
for p in glob.glob(str(ROOT / "results/shards/*.jsonl")):
    for line in open(p):
        r = json.loads(line)
        if r["detector"] in DETECTORS:
            k = (r["iid"], r["mutation"], r["req"])
            pred[r["detector"]][k], gold[k] = r["pred"], r["gold"]
            target[r["iid"]] = r["target"]
keys = sorted(set.intersection(*(set(pred[d]) for d in DETECTORS)))


def score(det, ks):
    return metrics([(pred[det][k], gold[k]) for k in ks])


def interval(stat, ks, n=2000):
    """95% cluster bootstrap over instances."""
    by = collections.defaultdict(list)
    for k in ks:
        by[k[0]].append(k)
    ids, rng = sorted(by), random.Random(0)
    out = sorted(stat([k for _ in ids for k in by[rng.choice(ids)]]) for _ in range(n))
    return out[int(.025 * n)], out[int(.975 * n)]


print(f"target functions that are tests: {sum(map(is_test, target.values()))} of {len(target)}")
for title, keep in (("everything", lambda k: True),
                    ("library code", lambda k: not is_test(k[2])),
                    ("test code", lambda k: is_test(k[2]))):
    ks = [k for k in keys if keep(k)]
    print(f"\n{title}: {len(ks)} records, {sum(gold[k] == 'OMITTED' for k in ks)} omitted, "
          f"{len({k[0] for k in ks})} instances")
    for d in DETECTORS:
        m = score(d, ks)
        print(f"  {d:30} MCC {m['mcc']:6.3f}  precision {m['precision']:.3f}  "
              f"recall {m['recall']:.3f}  FPR {m['fpr']:.3f}")
    lo, hi = interval(lambda s: score(P1, s)["precision"], ks)
    print(f"  P1 precision, 95% interval [{lo:.3f}, {hi:.3f}]")
    for a, b in PAIRS:
        diff = lambda s: score(a, s)["mcc"] - score(b, s)["mcc"]  # noqa: E731
        lo, hi = interval(diff, ks)
        print(f"  {a} minus {b}: {diff(ks):+.3f} [{lo:+.3f}, {hi:+.3f}]")
    for kind in ("ABSENT", "STUB", "UNWIRED"):
        hit = [k for k in ks if k[1] == kind and gold[k] == "OMITTED"]
        print(f"  {kind:8} n={len(hit):3}  recall P1 "
              f"{sum(pred[P1][k] == 'OMITTED' for k in hit) / len(hit):.2f}  B5 "
              f"{sum(pred[B5][k] == 'OMITTED' for k in hit) / len(hit):.2f}")
