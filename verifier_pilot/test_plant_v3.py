"""Checks on the round 3 planting. Needs corpus/. Starts no model.

    python3 -m pytest verifier_pilot/test_plant_v3.py -q
"""
import ast
import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from common import M, load_change, mutate  # noqa: E402
from plant_v3 import _imports, _used, plant  # noqa: E402

CASES = json.loads((Path(__file__).parent / "cases.json").read_text())
PLANTED = [c for c in CASES if c["target"]]


def planted(case):
    _, _, before, after = load_change(case["repo"], case["sha"])
    path, name = case["target"].split("::")
    return before, after, path, name, plant(before, after, path, name, case["kind"])


@pytest.mark.parametrize("case", PLANTED, ids=lambda c: c["case"])
def test_label_still_true(case):
    before, after, path, name, out = planted(case)
    src = "\n".join(out[path])
    for lines in out.values():
        ast.parse("\n".join(lines))
    assert (name in M._defs(src)) == (case["kind"] != "ABSENT")
    if case["kind"] == "UNWIRED":
        for p, lines in out.items():
            s = "\n".join(lines)
            d = M._defs(s).get(name) if p == path else None
            assert not M.call_lines(s, name, d[:2] if d else None)
    if case["kind"] == "STUB":
        d = next(n for n in ast.walk(ast.parse(src))
                 if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name)
        assert isinstance(d.body[-1], ast.Raise)
    # Every other required function is still there.
    for req in case["requirements"]:
        if req != case["target"]:
            p, other = req.split("::")
            assert other in M._defs("\n".join(out[p]))


@pytest.mark.parametrize("case", PLANTED, ids=lambda c: c["case"])
def test_no_marks(case):
    before, after, path, name, out = planted(case)
    for p, lines in out.items():
        src, real = "\n".join(lines), "\n".join(after[p])
        if src == real:
            continue
        # No statement was invented, apart from the stub itself and case_20's return.
        added = [l.strip() for l in set(lines) - set(after[p]) - set(before.get(p, []))]
        assert all(l in ("raise NotImplementedError", "return f")
                   or l.startswith(("from ", "import ")) for l in added), added
        if case["kind"] == "UNWIRED":
            assert len(re.findall(r"^\s*pass$", src, re.M)) <= len(re.findall(r"^\s*pass$", real, re.M))
        old = {n for _, _, n in _imports(ast.parse("\n".join(before.get(p, []))))}
        used, used_real = _used(ast.parse(src)), _used(ast.parse(real))
        assert not [n for _, _, n in _imports(ast.parse(src))
                    if n not in old and n in used_real and n not in used]
        longest = lambda t: max(map(len, re.findall(r"\n+", t)))
        assert longest(src) <= longest(real)


@pytest.mark.parametrize("case", PLANTED, ids=lambda c: c["case"])
def test_only_removes_what_it_should(case):
    """Everything outside the planted spot is the real commit."""
    before, after, path, name, out = planted(case)
    old = mutate(before, after, path, name, case["kind"])
    assert {p for p in out if out[p] != after[p]} == {p for p in old if old[p] != after[p]}


def test_clean_cases_are_untouched():
    for case in CASES:
        if not case["target"]:
            _, _, before, after = load_change(case["repo"], case["sha"])
            assert plant(before, after, None, None, "CLEAN") == after
