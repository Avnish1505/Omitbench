"""Pick the 30 pilot cases. Deterministic: same seed, same file.

    python3 verifier_pilot/select_cases.py            # writes cases.json
    python3 verifier_pilot/select_cases.py --check    # fails if it would change
"""
from __future__ import annotations

import collections
import difflib
import json
import random
import sys
from pathlib import Path

from common import C, M, PINS, ROOT, clean_target, commits, load_change, mutate

from omitbench.experiment import promising

SEED = 20270101
WANT = {"UNWIRED": 6, "ABSENT": 7, "STUB": 7, "CLEAN": 10}   # scarcest first
MAX_PER_REPO = 5
MAX_DIFF_LINES = 600
MAX_REQS = 8
# Dropped after reading the planted change, before any model was run.
EXCLUDE = {
    "8762c7752cf1632d082c76922b15fef06ac3a2f1":
        "click fileno: the removed call was on the old stdout object, not the "
        "new method, so 'not called' would be a false label",
}
OUT = Path(__file__).with_name("cases.json")


def pool():
    out = []
    todo = [(r, s) for r in sorted(PINS) for s in commits(r)
            if s not in EXCLUDE and promising(str(ROOT / "corpus" / r), s)]
    for repo, sha in todo:
        parent, changed, before, after = load_change(repo, sha)
        if not after:
            continue
        size = sum(sum(1 for l in difflib.unified_diff(before[p], after[p], lineterm="", n=0)
                       if l[:1] in "+-") for p in after)
        if size > MAX_DIFF_LINES:
            continue
        try:
            new = [(p, s) for p, s in M.new_symbols(before, after)
                   if clean_target("\n".join(after[p]), s)]
        except SyntaxError:
            continue
        if not new:
            continue
        kinds = {}
        for kind in M.MUTATIONS:
            ok = [f"{p}::{s}" for p, s in new[:MAX_REQS]
                  if mutate(before, after, p, s, kind) is not None]
            if ok:
                kinds[kind] = ok
        out.append({"repo": repo, "sha": sha, "parent": parent,
                    "requirements": [f"{p}::{s}" for p, s in new[:MAX_REQS]],
                    "diff_lines": size, "kinds": kinds})
    return out


def select(items):
    rng = random.Random(SEED)
    items = sorted(items, key=lambda x: x["sha"])
    rng.shuffle(items)
    used, per_repo, cases = set(), collections.Counter(), []
    for kind, n in WANT.items():
        got = 0
        for it in items:
            if got == n:
                break
            if it["sha"] in used or per_repo[it["repo"]] >= MAX_PER_REPO:
                continue
            if kind != "CLEAN" and kind not in it["kinds"]:
                continue
            target = None if kind == "CLEAN" else rng.choice(it["kinds"][kind])
            cases.append({k: it[k] for k in ("repo", "sha", "parent",
                                             "requirements", "diff_lines")}
                         | {"kind": kind, "target": target})
            used.add(it["sha"])
            per_repo[it["repo"]] += 1
            got += 1
        if got < n:
            print(f"only {got}/{n} {kind} cases available", file=sys.stderr)
    rng.shuffle(cases)                       # run order must not reveal the kind
    for i, c in enumerate(cases, 1):
        c["case"] = f"case_{i:02d}"
    return cases


if __name__ == "__main__":
    items = pool()
    print(f"eligible commits: {len(items)}", {k: sum(k in i['kinds'] for i in items)
          for k in M.MUTATIONS}, file=sys.stderr)
    text = json.dumps(select(items), indent=1) + "\n"
    if "--check" in sys.argv:
        sys.exit(0 if OUT.read_text() == text else "cases.json does not match")
    OUT.write_text(text)
