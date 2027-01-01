"""Checks on the 30 case folders. Needs corpus/. Run before any paid call:

    python3 -m pytest verifier_pilot/test_pilot.py -q
"""
import ast
import collections
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from build_case import build  # noqa: E402
from common import M, is_source, load_change  # noqa: E402

CASES = json.loads((Path(__file__).parent / "cases.json").read_text())


def test_mix():
    assert collections.Counter(c["kind"] for c in CASES) == {
        "UNWIRED": 6, "ABSENT": 7, "STUB": 7, "CLEAN": 10}
    assert len({c["sha"] for c in CASES}) == 30


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["case"])
def test_folder(case, tmp_path):
    work = build(case, tmp_path)
    git = lambda *a: subprocess.run(["git", *a], cwd=work, capture_output=True,
                                    text=True, errors="replace").stdout
    # One commit only: the real history would contain the answer.
    assert git("rev-list", "--all", "--count").strip() == "1"
    assert git("diff", "--cached", "--stat").strip()
    assert not git("diff", "--stat").strip()
    # The label is true in the folder itself, for every listed function.
    for req in case["requirements"]:
        path, name = req.split("::")
        src = (work / path).read_text(errors="replace")
        ast.parse(src)
        gone = req == case["target"] and case["kind"] == "ABSENT"
        assert (name in M._defs(src)) != gone
    # Our own wording never hints at the label. The commit message is left as
    # its author wrote it (one mentions type "stubs"), so it is skipped here.
    prompt = (work.parent / "prompt.txt").read_text().lower()
    prompt = prompt.split("<task>")[0] + prompt.split("</task>")[-1]
    for word in ("absent", "unwired", "stub", "mutation", "omitbench", case["sha"][:12]):
        assert word not in prompt
    # The change differs from the real commit in the target only.
    _, _, _, after = load_change(case["repo"], case["sha"])
    differs = [p for p in after if is_source(p)
               and (work / p).read_text(errors="replace") != "\n".join(after[p])]
    assert bool(differs) == (case["kind"] != "CLEAN")
