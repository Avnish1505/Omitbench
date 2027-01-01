"""Score the saved pilot runs. Reads files only; never starts claude.

    python3 verifier_pilot/score.py

A case is finished when it has one valid attempt, or two invalid ones, which
count as wrong. Anything else is missing. Missing is never counted as wrong.
"""
import json
from math import comb
from pathlib import Path

HERE = Path(__file__).parent
RUNS = HERE / "runs"
SETUPS = {"A": "Plain", "B": "Four sentences", "C": "Superpowers skill",
          "D": "Claude Evolve skill"}
EASY = "case_16"                    # crashes on import, see RULES.md
# These call the planted function, so they are broken too (RULES.md, Scoring).
ALSO_BROKEN = {"case_20": {"async_variant"}, "case_27": {"discard"}}


def is_right(target, flagged):
    # target: the planted function's name, or None for a clean case
    # flagged: list of function names the agent marked not_done
    if target is None:
        return len(flagged) == 0
    return target in flagged


def bare(name):
    """`Client.send()` -> send (RULES.md, change log 7)."""
    return name.replace("`", "").strip().removesuffix("()").split(".")[-1]


def target_name(case):
    return case["target"].split("::")[1] if case["target"] else None


def outcome(case, attempts):
    """What one setup did on one case. None if the case is not finished."""
    target = target_name(case)
    valid = next((a for a in attempts if a["status"] == "valid"), None)
    if valid:
        flagged = {bare(r["function"]) for r in valid["answer"]["results"]
                   if r["status"] == "not_done"}
        extra = flagged - {target} - ALSO_BROKEN.get(case["case"], set()) if target else set()
        return {"right": is_right(target, flagged), "invalid": False,
                "flagged": flagged, "extra": extra}
    if sum(a["status"] == "invalid" for a in attempts) >= 2:
        return {"right": False, "invalid": True, "flagged": set(), "extra": set()}
    return None


def score(cases, records):
    """{setup: {case id: outcome or None}}"""
    return {s: {c["case"]: outcome(c, sorted(
        (r for r in records if (r["setup"], r["case"]) == (s, c["case"])),
        key=lambda r: r["attempt"])) for c in cases} for s in SETUPS}


def mcnemar(only_first, only_second):
    """Exact two-sided McNemar p-value from the two kinds of disagreement."""
    n = only_first + only_second
    tail = sum(comb(n, i) for i in range(min(only_first, only_second) + 1))
    return min(1.0, 2 * tail / 2 ** n)


def summary(setup, cases, results, records):
    done = [(c, results[c["case"]]) for c in cases if results[c["case"]]]
    missing = [c["case"] for c in cases if not results[c["case"]]]
    planted = [(c, o) for c, o in done if c["target"]]
    clean = [(c, o) for c, o in done if not c["target"]]

    def count(rows):
        return f"{sum(o['right'] for _, o in rows)} of {len(rows)}"

    def without(rows):
        return [(c, o) for c, o in rows if c["case"] != EASY]

    mine = [r for r in records if r["setup"] == setup]
    assumed = sum(not r.get("cost_known", True) and r["cost_usd"] > 0 for r in mine)
    lines = [
        f"{setup}. {SETUPS[setup]}: {len(done)} of {len(cases)} cases finished",
        f"  right overall                 {count(done)}   (without {EASY}: {count(without(done))})",
        f"  planted cases caught          {count(planted)}   (without {EASY}: {count(without(planted))})",
        f"  clean cases wrongly flagged   {sum(bool(o['flagged']) for _, o in clean)} of {len(clean)}",
        f"  extra wrong flags, planted    {sum(len(o['extra']) for _, o in planted)}",
        f"  invalid twice, counted wrong  {sum(o['invalid'] for _, o in done)}",
        f"  cost, all attempts            ${sum(r['cost_usd'] for r in mine):.2f}"
        + (f"   ({assumed} attempt(s) with unknown cost, counted as the maximum)" if assumed else ""),
        f"  time, all attempts            {sum(r.get('seconds', 0) for r in mine) / 60:.1f} min"]
    if missing:
        lines.append(f"  MISSING, not counted          {', '.join(missing)}")
    return lines


def stage_1(results):
    """Stop rule 1 in RULES.md: setup A on case_01 to case_10."""
    first = [results["A"][f"case_{i:02d}"] for i in range(1, 11)]
    done = [o for o in first if o]
    right = sum(o["right"] for o in done)
    if len(done) < 10:
        return f"Stage 1: {right} right, {len(done)} of 10 finished. No verdict yet."
    verdict = "STOP: too easy" if right >= 9 else "go on"
    return f"Stage 1: {right} of 10 right. {verdict}"


def compare(setup, results):
    mine, base = results[setup], results["B"]
    have = [sum(bool(o) for o in r.values()) for r in (mine, base)]
    if min(have) < len(base):
        return (f"{setup} against B: not tested, needs all {len(base)} cases in both "
                f"({setup} has {have[0]}, B has {have[1]})")
    better = sum(mine[k]["right"] and not base[k]["right"] for k in base)
    worse = sum(base[k]["right"] and not mine[k]["right"] for k in base)
    return (f"{setup} against B: only {setup} right {better}, only B right {worse}, "
            f"exact McNemar p = {mcnemar(better, worse):.5f}")


def report(cases, records):
    results = score(cases, records)
    used = [s for s in SETUPS if any(r["setup"] == s for r in records)]

    def mark(o):
        return "missing" if not o else "invalid" if o["invalid"] else "right" if o["right"] else "WRONG"

    lines = [stage_1(results), "", f"{'case':9}{'kind':9}{'planted function':33}"
             + "".join(f"{s:9}" for s in used)]
    for c in cases:
        name = c["case"] + ("*" if c["case"] == EASY else "")
        lines.append((f"{name:9}{c['kind']:9}{target_name(c) or '-':33}" + "".join(
            f"{mark(results[s][c['case']]):9}" for s in used)).rstrip())
    lines += [f"* {EASY} crashes on import, so it is easy to catch", ""]
    for s in used:
        lines += summary(s, cases, results[s], records) + [""]
    lines += [compare("C", results), compare("D", results), ""]
    outside = [(r, call) for r in records for call in r.get("outside_calls", [])
               if not call["blocked"]]
    lines.append(f"Outside calls that were not blocked: {len(outside)}")
    for r, call in outside:
        lines.append(f"  {r['setup']} {r['case']} attempt {r['attempt']}: "
                     f"{call['tool']} {json.dumps(call['input'])}")
    return "\n".join(lines)


def main():
    cases = json.loads((HERE / "cases.json").read_text())
    records = [json.loads(p.read_text())
               for p in sorted(RUNS.glob("*/*/attempt_*/record.json"))]
    print(report(cases, records) if records else f"no records in {RUNS}")


if __name__ == "__main__":
    main()
