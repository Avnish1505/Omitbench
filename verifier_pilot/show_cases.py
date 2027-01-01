"""Print the 20 planted cases for a human read-through.

    python3 verifier_pilot/show_cases.py > /tmp/planted_cases.txt

Each diff runs from the real commit's code to the planted code, so a `-` line
is something the real commit had and the agent's folder does not. This output
is the answer key: keep it out of any folder an agent can read.
"""
import difflib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import C, ROOT, load_change, mutate

CASES = json.loads(Path(__file__).with_name("cases.json").read_text())


def load(case):
    subject = C._git(str(ROOT / "corpus" / case["repo"]), "log", "-1",
                     "--format=%s", case["sha"]).strip()
    _, _, before, after = load_change(case["repo"], case["sha"])
    return subject, before, after


def show(case, subject, before, after):
    path, name = case["target"].split("::")
    planted = mutate(before, after, path, name, case["kind"])
    if planted is None:
        sys.exit(f"{case['case']}: mutation no longer applies")
    # Every file, not just the target's: an UNWIRED call can sit elsewhere.
    diff = [line for p in sorted(after) for line in difflib.unified_diff(
        after[p], planted[p], f"real/{p}", f"planted/{p}", lineterm="")]
    if not diff:
        sys.exit(f"{case['case']}: planted code is identical to the real code")
    print("=" * 78)
    for key, value in (("case", case["case"]), ("repo", case["repo"]),
                       ("kind", case["kind"]), ("target", case["target"]),
                       ("subject", subject)):
        print(f"{key + ':':9}{value}")
    print()
    print("\n".join(diff))
    print()


if __name__ == "__main__":
    planted_cases = [c for c in CASES if c["kind"] != "CLEAN"]
    # Loading is nearly all waiting on git, so threads help; output order holds.
    with ThreadPoolExecutor(4) as pool:
        for case, loaded in zip(planted_cases, pool.map(load, planted_cases)):
            show(case, *loaded)
