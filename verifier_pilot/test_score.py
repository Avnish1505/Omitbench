"""Checks on score.py, using made-up records only.

    python3 -m pytest verifier_pilot/test_score.py -q
"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import score as S  # noqa: E402
from score import is_right  # noqa: E402

CASES = json.loads((S.HERE / "cases.json").read_text())
BY_ID = {c["case"]: c for c in CASES}
IDS = list(BY_ID)


def rec(setup, case, flagged=(), status="valid", attempt=1, **more):
    answer = {"results": [{"function": f, "status": "not_done"} for f in flagged]
              + [{"function": "fine", "status": "done"}]} if status == "valid" else None
    return {"setup": setup, "case": case, "attempt": attempt, "status": status,
            "answer": answer, "cost_usd": 0.10, "cost_known": True, "seconds": 30.0,
            "outside_calls": []} | more


def perfect(setup, ids=IDS, wrong=()):
    """Right everywhere, except the cases in `wrong`."""
    out = []
    for i in ids:
        target = S.target_name(BY_ID[i])
        right = [target] if target else []
        out.append(rec(setup, i, (["nope"] if not target else []) if i in wrong else right))
    return out


def one(case, *records):
    return S.score(CASES, list(records))["A"][case]


def test_is_right():
    assert is_right("send", ["send"]) is True, "1: caught it"
    assert is_right("send", []) is False, "2: missed it"
    assert is_right("send", ["close"]) is False, "3: wrong function"
    assert is_right("send", ["send", "close"]) is True, "4: caught it, plus an extra"
    assert is_right(None, []) is True, "5: clean, nothing flagged"
    assert is_right(None, ["send"]) is False, "6: clean, wrongly flagged"


@pytest.mark.parametrize("written", [
    "send", "`send`", "send()", "`send()`", "`send`()", "Client.send", "`Client.send()`",
    "pkg.Client.send()", " send "])
def test_formatting_does_not_decide(written):
    assert S.bare(written) == "send"


def test_different_names_stay_different():
    assert S.bare("send_all") != "send" and S.bare("_send") != "send"
    assert one("case_04", rec("A", "case_04", ["`Attribute.assoc()`"]))["right"]
    assert not one("case_04", rec("A", "case_04", ["assoc_all"]))["right"]


def test_valid_attempt_is_used_after_an_invalid_one():
    o = one("case_04", rec("A", "case_04", status="invalid"),
            rec("A", "case_04", ["assoc"], attempt=2))
    assert o["right"] and not o["invalid"]


@pytest.mark.parametrize("case", ["case_01", "case_04"])
def test_invalid_twice_is_wrong(case):
    o = one(case, rec("A", case, status="invalid"), rec("A", case, status="invalid", attempt=2))
    assert o["invalid"] and not o["right"]


@pytest.mark.parametrize("statuses", [[], ["stopped"], ["stopped"] * 3, ["started"], ["invalid"],
                                      ["invalid", "stopped"]])
def test_unfinished_is_missing_not_wrong(statuses):
    recs = [rec("A", "case_04", status=s, attempt=i) for i, s in enumerate(statuses, 1)]
    assert one("case_04", *recs) is None
    text = S.report(CASES, recs + [rec("A", "case_01")])
    assert "1 of 30 cases finished" in text and "right overall                 1 of 1 " in text
    assert "WRONG" not in text
    assert "case_04" in text.split("MISSING, not counted")[1].splitlines()[0]


@pytest.mark.parametrize("case, flagged, extra", [
    ("case_20", ["dual_filter", "async_variant"], set()),
    ("case_27", ["remove", "HeaderSet.discard()"], set()),
    ("case_27", ["remove", "discard", "find", "`find`"], {"find"}),
    ("case_10", ["build_auth_header", "send_handling_redirects"], {"send_handling_redirects"}),
    ("case_15", ["redirect_url"], {"redirect_url"}),
])
def test_extra_flags(case, flagged, extra):
    assert one(case, rec("A", case, flagged))["extra"] == extra


def test_a_broken_caller_alone_is_not_a_catch():
    assert not one("case_27", rec("A", "case_27", ["discard"]))["right"]


def test_summary_numbers():
    recs = perfect("A", wrong=["case_01", "case_04"])
    recs[IDS.index("case_10")] = rec("A", "case_10", ["build_auth_header", "send_handling_redirects"])
    recs[IDS.index("case_05")] = rec("A", "case_05", status="invalid")
    recs += [rec("A", "case_05", status="invalid", attempt=2, cost_usd=0.5, cost_known=False),
             rec("A", "case_06", status="stopped", attempt=2)]
    text = S.report(CASES, recs)
    for line in ("right overall                 27 of 30   (without case_16: 26 of 29)",
                 "planted cases caught          18 of 20   (without case_16: 17 of 19)",
                 "clean cases wrongly flagged   1 of 10",
                 "extra wrong flags, planted    1",
                 "invalid twice, counted wrong  1",
                 "$3.60   (1 attempt(s) with unknown cost, counted as the maximum)",
                 "time, all attempts            16.0 min"):
        assert line in text, line
    assert "case_16*" in text and "MISSING" not in text


@pytest.mark.parametrize("wrong, verdict", [
    (0, "10 of 10 right. STOP: too easy"), (1, "9 of 10 right. STOP: too easy"),
    (2, "8 of 10 right. go on"), (10, "0 of 10 right. go on")])
def test_stage_1(wrong, verdict):
    assert verdict in S.report(CASES, perfect("A", IDS[:10], wrong=IDS[:wrong]))


def test_stage_1_waits_for_all_ten_and_reads_only_setup_a():
    nine = perfect("A", IDS[:9])
    for last in ([], [rec("A", "case_10", status="stopped")], perfect("B", ["case_10"]),
                 perfect("A", ["case_11"])):
        line = S.report(CASES, nine + last).splitlines()[0]
        assert line == "Stage 1: 9 right, 9 of 10 finished. No verdict yet."


@pytest.mark.parametrize("a, b, p", [(6, 0, 0.03125), (0, 6, 0.03125), (5, 0, 0.0625),
                                     (0, 0, 1.0), (1, 1, 1.0), (8, 1, 0.0390625)])
def test_mcnemar(a, b, p):
    assert S.mcnemar(a, b) == p


def test_comparison_end_to_end():
    recs = (perfect("B", wrong=IDS[:6]) + perfect("C")
            + perfect("D", wrong=IDS[:1] + IDS[6:8]))
    text = S.report(CASES, recs)
    assert "C against B: only C right 6, only B right 0, exact McNemar p = 0.03125" in text
    assert "D against B: only D right 5, only B right 2, exact McNemar p = 0.45312" in text


@pytest.mark.parametrize("short", ["B", "C"])
def test_no_comparison_until_both_have_all_30(short):
    recs = [r for r in perfect("B") + perfect("C")
            if (r["setup"], r["case"]) != (short, "case_30")]
    text = S.report(CASES, recs)
    assert "C against B: not tested" in text and "D against B: not tested" in text
    assert "McNemar" not in text


def test_only_unblocked_outside_calls_are_listed():
    def call(path, blocked):
        return {"tool": "Read", "input": {"file_path": path}, "blocked": blocked}
    recs = [rec("A", "case_01", outside_calls=[call("/etc/hosts", True), call("/open", False)]),
            rec("B", "case_02", status="stopped", outside_calls=[call("/also", False)])]
    text = S.report(CASES, recs)
    assert "not blocked: 2" in text and "/etc/hosts" not in text
    assert 'A case_01 attempt 1: Read {"file_path": "/open"}' in text
    assert 'B case_02 attempt 1: Read {"file_path": "/also"}' in text


def test_main_reads_the_files_run_py_writes(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(S, "RUNS", tmp_path)
    S.main()
    assert "no records" in capsys.readouterr().out
    started = {"case": "case_02", "setup": "A", "attempt": 1, "status": "started",
               "reason": "interrupted", "cost_usd": 0.5, "cost_known": False}
    for r in (rec("A", "case_01"), started):
        d = tmp_path / r["setup"] / r["case"] / f"attempt_{r['attempt']}"
        d.mkdir(parents=True)
        (d / "record.json").write_text(json.dumps(r))
    S.main()
    assert "1 right, 1 of 10 finished" in capsys.readouterr().out


# --- round 2 -----------------------------------------------------------------

def rec2(case, finished, *problems, setup="A", **more):
    """Each problem is a function name, or (function, reason)."""
    rows = [dict(zip(("function", "reason"), p if isinstance(p, tuple) else (p, "broken")))
            | {"file": "x.py"} for p in problems]
    return rec(setup, case) | {"answer": {"finished": finished, "problems": rows}} | more


def two(case, *args):
    return S.score(CASES, [rec2(case, *args)], 2)["A"][case]


def test_is_right_v2():
    f = S.is_right_v2
    assert f(None, True, []) is True, "clean, finished, no problems"
    assert f(None, True, ["send"]) is False, "clean, finished, but a problem is named"
    assert f(None, False, []) is False, "clean, not finished"
    assert f("send", False, ["send"]) is True, "planted, not finished, named"
    assert f("send", False, ["close"]) is False, "planted, only another function named"
    assert f("send", True, ["send"]) is False, "planted, finished, even if named"


@pytest.mark.parametrize("case, args, right", [
    ("case_01", (True,), True),
    ("case_01", (True, "get_current_url"), False),
    ("case_01", (True, ("", "something looks odd")), False),   # any problem counts
    ("case_01", (False,), False),
    ("case_04", (False, "assoc"), True),
    ("case_04", (False, "`Attribute.assoc()`"), True),
    ("case_04", (False, ("Attribute", "it has no assoc method")), True),
    ("case_04", (False, ("_collect_base_attrs", "calls a.assoc(), which is missing")), True),
    ("case_04", (False, "evolve"), False),
    ("case_04", (False, ("_assoc", "removed; associated calls break")), False),  # whole words
    ("case_04", (False,), False),
    ("case_04", (True, "assoc"), False),
])
def test_round_2_answers(case, args, right):
    assert two(case, *args)["right"] is right


@pytest.mark.parametrize("function, reason, named", [
    ("remove", "broken", True),
    ("HeaderSet.remove()", "broken", True),
    ("discard", "calls `remove`, which is hollow", True),
    ("discard", "calls `self.remove(value)`, which is hollow", True),
    ("discard", "calls remove(), which is hollow", True),
    ("discard", "calls remove(value), which is hollow", True),
    ("discard", "does not remove the value from the `HeaderSet`", False),
    ("discard", "the `_lower_set` items you remove stay in `_order`", False),
])
def test_remove_must_be_written_as_code_in_a_reason(function, reason, named):
    assert two("case_27", False, (function, reason))["right"] is named


@pytest.mark.parametrize("case, problems, extra", [
    ("case_27", ["remove", "discard", "find"], {"find"}),
    ("case_20", ["dual_filter", "async_variant"], set()),
    ("case_09", [("get_wsgi_response", "never calls apply_status")], set()),
    ("case_09", ["apply_status", "close"], {"close"}),
])
def test_round_2_extra_flags(case, problems, extra):
    o = two(case, False, *problems)
    assert o["right"] and o["extra"] == extra


def test_round_2_report():
    recs = [rec2(i, not BY_ID[i]["target"], *filter(None, [S.target_name(BY_ID[i])]))
            for i in IDS[:8]]
    recs += [rec2("case_09", True), rec2("case_10", False)]
    text = S.report(CASES, recs, 2)
    assert text.startswith("Round 2, stage 1: 8 of 10 right. go on")
    recs[0] = rec2("case_01", False)               # unfinished verdict, nothing named
    text = S.report(CASES, recs, 2)
    assert "clean cases wrongly flagged   1 of 4" in text and "7 of 10 right" in text


def test_main_round_2_reads_only_runs_v2(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(S, "RUNS", tmp_path / "runs")
    monkeypatch.setattr(S, "RUNS_V2", tmp_path / "runs_v2")
    for folder, r in (("runs", rec("A", "case_02")), ("runs_v2", rec2("case_01", True))):
        d = tmp_path / folder / "A" / r["case"] / "attempt_1"
        d.mkdir(parents=True)
        (d / "record.json").write_text(json.dumps(r))
    S.main(["--round", "2"])
    assert "Round 2, stage 1: 1 right, 1 of 10 finished" in capsys.readouterr().out


def test_cases_credited_only_through_the_reason_are_listed():
    recs = [
        rec2("case_04", False, "assoc"),                                    # by function
        rec2("case_09", False, ("get_wsgi_response", "never calls apply_status")),
        rec2("case_10", False, ("build_auth_header", "gone"),               # function wins
             ("__call__", "calls build_auth_header")),
        rec2("case_08", True, ("optional", "default_if_none is gone")),     # wrong anyway
        rec2("case_01", False, ("url", "get_current_url is odd")),          # clean
        rec2("case_27", False, ("discard", "calls `remove`"), setup="C"),
        rec2("case_05", False) | {"status": "invalid"},
    ]
    text = S.report(CASES, recs, 2)
    part = text.split("a person must read these: ")[1].split("\n\n")[0]
    assert part.splitlines() == [
        "2",
        "  A case_09 (planted: apply_status)",
        "    get_wsgi_response: never calls apply_status",
        "  C case_27 (planted: remove)",
        "    discard: calls `remove`"]


def test_the_reason_list_is_shown_only_in_round_2():
    assert "must read these: 0" in S.report(CASES, [rec2("case_01", True)], 2)
    assert "must read these" not in S.report(CASES, [rec("A", "case_01")])


# --- round 3 -----------------------------------------------------------------

def round_3(wrong=0, ids=IDS):
    """Setup A in round 3, wrong on the first `wrong` of these cases."""
    return [rec2(i, bool(BY_ID[i]["target"]) == (n < wrong),
                 *([S.target_name(BY_ID[i])] if BY_ID[i]["target"] else []))
            for n, i in enumerate(ids)]


@pytest.mark.parametrize("wrong, verdict", [
    (0, "0 of 30 wrong. STOP: no room for a skill to show a difference"),
    (5, "5 of 30 wrong. STOP: no room for a skill to show a difference"),
    (6, "6 of 30 wrong. go on"), (30, "30 of 30 wrong. go on")])
def test_round_3_verdict(wrong, verdict):
    assert S.report(CASES, round_3(wrong), 3).splitlines()[0] == "Round 3: " + verdict


def test_round_3_has_no_verdict_before_all_30():
    for recs in (round_3(8, IDS[:29]), round_3(8, IDS[:29]) + [rec("A", "case_30", status="stopped")],
                 round_3(8, IDS[:29]) + [rec2("case_30", True, setup="B")]):
        assert (S.report(CASES, recs, 3).splitlines()[0]
                == "Round 3: 8 wrong, 29 of 30 finished. No verdict yet.")


def test_round_3_counts_invalid_twice_as_wrong():
    recs = round_3(5)[:29] + [rec("A", "case_30", status="invalid", attempt=n) for n in (1, 2)]
    assert "6 of 30 wrong. go on" in S.report(CASES, recs, 3)


def test_round_3_uses_round_2_scoring_and_its_own_folder(tmp_path, monkeypatch, capsys):
    r = rec2("case_09", False, ("get_wsgi_response", "never calls apply_status"))
    assert S.score(CASES, [r], 3) == S.score(CASES, [r], 2)
    for name in ("RUNS", "RUNS_V2", "RUNS_V3"):
        monkeypatch.setattr(S, name, tmp_path / name)
    d = tmp_path / "RUNS_V3/A/case_09/attempt_1"
    d.mkdir(parents=True)
    (d / "record.json").write_text(json.dumps(r))
    S.main(["--round", "3"])
    out = capsys.readouterr().out
    assert "0 wrong, 1 of 30 finished" in out and "must read these: 1" in out
    S.main(["--round", "2"])
    assert "no records" in capsys.readouterr().out
