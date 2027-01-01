"""Build the folder an agent sees for one case.

    python3 verifier_pilot/build_case.py case_01 /tmp/work     # one case
    python3 verifier_pilot/build_case.py all /tmp/work         # all 30

Each folder is a fresh git repo: one "base" commit holding the parent state,
and the finished-looking change staged on top (`git diff --cached`). The real
history is left out, because `git log` there would show the full answer.
Changed test files are left out too: a new test for a missing function would
give the omission away. Every setup sees exactly the same folder.

The answer key never goes in the folder. prompt.txt sits next to it, not in it.
"""
from __future__ import annotations

import io
import json
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

from common import C, ROOT, is_test, load_change, mutate

HERE = Path(__file__).parent
PROMPT = (HERE / "prompt.txt").read_text()


def git(cwd, *args):
    subprocess.run(["git", "-c", "user.name=pilot", "-c", "user.email=pilot@example.invalid",
                    "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", *args],
                   cwd=cwd, check=True, capture_output=True)


def blob(repo_path, rev, path):
    r = subprocess.run(["git", "-C", repo_path, "show", f"{rev}:{path}"], capture_output=True)
    return r.stdout if r.returncode == 0 else None


def build(case, out_root: Path, template: str = PROMPT, planter=mutate) -> Path:
    rp = str(ROOT / "corpus" / case["repo"])
    parent, changed, before, after = load_change(case["repo"], case["sha"])
    if case["target"]:
        path, name = case["target"].split("::")
        after = planter(before, after, path, name, case["kind"])
        if after is None:
            sys.exit(f"{case['case']}: mutation no longer applies")
    work = out_root / case["case"] / "repo"
    if work.parent.exists():
        shutil.rmtree(work.parent)
    work.mkdir(parents=True)
    tar = subprocess.run(["git", "-C", rp, "archive", "--format=tar", parent],
                         check=True, capture_output=True).stdout
    with tarfile.open(fileobj=io.BytesIO(tar)) as tf:
        tf.extractall(work, filter="data")
    git(work, "init", "-q")
    git(work, "add", "-A", "-f")
    git(work, "commit", "-q", "-m", "base")
    for p in changed:
        if is_test(p):
            continue
        dst = work / p
        data = "\n".join(after[p]).encode() if p in after else blob(rp, case["sha"], p)
        if data is None:
            dst.unlink(missing_ok=True)
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(data)
    git(work, "add", "-A", "-f")
    spec = C._git(rp, "log", "-1", "--format=%B", case["sha"]).strip()
    reqs = "\n".join(f"- `{r.split('::')[1]}` in `{r.split('::')[0]}`"
                     for r in case["requirements"])
    (work.parent / "prompt.txt").write_text(template.format(spec=spec, requirements=reqs))
    return work


if __name__ == "__main__":
    want, out = sys.argv[1], Path(sys.argv[2]).resolve()
    if ROOT in out.parents or out == ROOT:
        sys.exit("build outside the OmitBench repo: an agent inside it could read cases.json")
    for case in json.loads((HERE / "cases.json").read_text()):
        if want in ("all", case["case"]):
            print(build(case, out))
