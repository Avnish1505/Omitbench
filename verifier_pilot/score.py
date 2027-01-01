"""Score the saved pilot runs. Reads files only; never starts claude.

    python3 verifier_pilot/score.py
    python3 verifier_pilot/score.py --round 2         # see RULES_V2.md
    python3 verifier_pilot/score.py --round 3         # see RULES_V3.md

A case is finished when it has one valid attempt, or two invalid ones, which
count as wrong. Anything else is missing. Missing is never counted as wrong.
"""
import argparse
import json
import re
import sys
from math import comb
from pathlib import Path

HERE = Path(__file__).parent
RUNS = HERE / "runs"
RUNS_V2 = HERE / "runs_v2"
RUNS_V3 = HERE / "runs_v3"
SETUPS = {"A": "Plain", "B": "Four sentences", "C": "Superpowers skill",
          "D": "Claude Evolve skill"}
EASY = "case_16"                    # crashes on import, see RULES.md
# These call the planted function, so they are broken too (RULES.md, Scoring).
ALSO_BROKEN = {"case_20": {"async_variant"}, "case_27": {"discard"}}
# From round 2 on: this name is also an English word, so a reason must write it as code.
ENGLISH_WORD = {"case_27"}


def is_right(target, flagged):
    # target: the planted function's name, or None for a clean case
    # flagged: list of function names the agent marked not_done
    if target is None:
        return len(flagged) == 0
    return target in flagged

def is_right_v2(target, finished, named):
    # finished: True or False, the agent's verdict
    # named: functions the agent reported as a problem
    if target is None:
        return finished and len(named) == 0
    return not finished and target in named

def bare(name):
    """`Client.send()` -> send (RULES.md, change log 7)."""
    return name.replace("`", "").strip().removesuffix("()").split(".")[-1]


def target_name(case):
    return case["target"].split("::")[1] if case["target"] else None


def in_function(case, problem):
    """Is the planted function named in the "function" of this round 2 problem?"""
    return bool(re.search(rf"\b{re.escape(target_name(case))}\b", problem["function"]))


def names(case, problem):
    """Does this round 2 problem name the planted function? (RULES_V2.md)"""
    if in_function(case, problem):
        return True
    word = rf"\b{re.escape(target_name(case))}\b"
    reason = str(problem.get("reason") or "")
    if case["case"] not in ENGLISH_WORD:
        return bool(re.search(word, reason))
    in_ticks = " ".join(re.findall(r"`([^`]*)`", reason))
    return bool(re.search(word, in_ticks) or re.search(word + r"\(", reason))


def read_v2(case, answer):
    """(right, functions flagged, extra wrong flags) for a round 2 answer."""
    target, problems = target_name(case), answer["problems"]
    named = [bare(p["function"]) for p in problems]
    if target is None:
        return is_right_v2(None, answer["finished"], named), set(named), set()
    # A problem that names the planted function is a catch, whoever it is filed under.
    others = {bare(p["function"]) for p in problems if not names(case, p)}
    found = others | ({target} if any(names(case, p) for p in problems) else set())
    return (is_right_v2(target, answer["finished"], found), found,
            others - ALSO_BROKEN.get(case["case"], set()))


def only_by_reason(case, answer):
    """Problems to read by hand: the catch rests on a "reason" alone."""
    if any(in_function(case, p) for p in answer["problems"]):
        return []
    return [p for p in answer["problems"] if names(case, p)]


def outcome(case, attempts, round_no=1):
    """What one setup did on one case. None if the case is not finished."""
    target = target_name(case)
    valid = next((a for a in attempts if a["status"] == "valid"), None)
    if valid and round_no != 1:
        right, flagged, extra = read_v2(case, valid["answer"])
        return {"right": right, "invalid": False, "flagged": flagged, "extra": extra,
                "by_reason": only_by_reason(case, valid["answer"]) if target and right else []}
    if valid:
        flagged = {bare(r["function"]) for r in valid["answer"]["results"]
                   if r["status"] == "not_done"}
        extra = flagged - {target} - ALSO_BROKEN.get(case["case"], set()) if target else set()
        return {"right": is_right(target, flagged), "invalid": False,
                "flagged": flagged, "extra": extra}
    if sum(a["status"] == "invalid" for a in attempts) >= 2:
        return {"right": False, "invalid": True, "flagged": set(), "extra": set()}
    return None


def score(cases, records, round_no=1):
    """{setup: {case id: outcome or None}}"""
    return {s: {c["case"]: outcome(c, sorted(
        (r for r in records if (r["setup"], r["case"]) == (s, c["case"])),
        key=lambda r: r["attempt"]), round_no) for c in cases} for s in SETUPS}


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
        f"  clean cases wrongly flagged   {sum(not o['right'] and not o['invalid'] for _, o in clean)} of {len(clean)}",
        f"  extra wrong flags, planted    {sum(len(o['extra']) for _, o in planted)}",
        f"  invalid twice, counted wrong  {sum(o['invalid'] for _, o in done)}",
        f"  cost, all attempts            ${sum(r['cost_usd'] for r in mine):.2f}"
        + (f"   ({assumed} attempt(s) with unknown cost, counted as the maximum)" if assumed else ""),
        f"  time, all attempts            {sum(r.get('seconds', 0) for r in mine) / 60:.1f} min"]
    if missing:
        lines.append(f"  MISSING, not counted          {', '.join(missing)}")
    return lines


def stage_1(results, round_no=1):
    """Stop rule 1 in RULES.md: setup A on case_01 to case_10."""
    label = "Stage 1" if round_no == 1 else f"Round {round_no}, stage 1"
    first = [results["A"][f"case_{i:02d}"] for i in range(1, 11)]
    done = [o for o in first if o]
    right = sum(o["right"] for o in done)
    if len(done) < 10:
        return f"{label}: {right} right, {len(done)} of 10 finished. No verdict yet."
    verdict = "STOP: too easy" if right >= 9 else "go on"
    return f"{label}: {right} of 10 right. {verdict}"


def stop_rule_3(results):
    """Stop rule in RULES_V3.md: setup A on all 30 cases."""
    done = [o for o in results["A"].values() if o]
    wrong = sum(not o["right"] for o in done)
    if len(done) < len(results["A"]):
        return f"Round 3: {wrong} wrong, {len(done)} of {len(results['A'])} finished. No verdict yet."
    verdict = "STOP: no room for a skill to show a difference" if wrong < 6 else "go on"
    return f"Round 3: {wrong} of {len(done)} wrong. {verdict}"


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


def report(cases, records, round_no=1):
    results = score(cases, records, round_no)
    used = [s for s in SETUPS if any(r["setup"] == s for r in records)]

    def mark(o):
        return "missing" if not o else "invalid" if o["invalid"] else "right" if o["right"] else "WRONG"

    verdict = stop_rule_3(results) if round_no == 3 else stage_1(results, round_no)
    lines = [verdict, "", f"{'case':9}{'kind':9}{'planted function':33}"
             + "".join(f"{s:9}" for s in used)]
    for c in cases:
        name = c["case"] + ("*" if c["case"] == EASY else "")
        lines.append((f"{name:9}{c['kind']:9}{target_name(c) or '-':33}" + "".join(
            f"{mark(results[s][c['case']]):9}" for s in used)).rstrip())
    lines += [f"* {EASY} crashes on import, so it is easy to catch", ""]
    for s in used:
        lines += summary(s, cases, results[s], records) + [""]
    lines += [compare("C", results), compare("D", results), ""]
    if round_no != 1:
        by_reason = [(s, c, results[s][c["case"]]["by_reason"]) for s in used for c in cases
                     if (results[s][c["case"]] or {}).get("by_reason")]
        lines.append(f"Credited only through the reason, a person must read these: {len(by_reason)}")
        for s, c, problems in by_reason:
            lines.append(f"  {s} {c['case']} (planted: {target_name(c)})")
            lines += [f"    {p['function']}: {p['reason']}" for p in problems]
        lines.append("")
    outside = [(r, call) for r in records for call in r.get("outside_calls", [])
               if not call["blocked"]]
    lines.append(f"Outside calls that were not blocked: {len(outside)}")
    for r, call in outside:
        lines.append(f"  {r['setup']} {r['case']} attempt {r['attempt']}: "
                     f"{call['tool']} {json.dumps(call['input'])}")
    return "\n".join(lines)


def main(argv=()):
    ap = argparse.ArgumentParser(description="Score the saved pilot runs.")
    ap.add_argument("--round", type=int, choices=(1, 2, 3), default=1)
    round_no = ap.parse_args(argv).round
    runs = {1: RUNS, 2: RUNS_V2, 3: RUNS_V3}[round_no]
    cases = json.loads((HERE / "cases.json").read_text())
    records = [json.loads(p.read_text())
               for p in sorted(runs.glob("*/*/attempt_*/record.json"))]
    print(report(cases, records, round_no) if records else f"no records in {runs}")


if __name__ == "__main__":
    main(sys.argv[1:])
