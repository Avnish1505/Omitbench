"""Shared helpers for the verifier pilot. Standard library + omitbench only."""
from __future__ import annotations

import ast
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from omitbench import corpus as C  # noqa: E402
from omitbench import mutate as M  # noqa: E402

import warnings  # noqa: E402
warnings.filterwarnings("ignore", category=SyntaxWarning)

FUNC = (ast.FunctionDef, ast.AsyncFunctionDef)
SKIP_DIRS = {"tests", "test", "docs", "examples", "typing-examples", "artwork", "scripts"}


def is_test(path: str) -> bool:
    parts = path.split("::")[0].split("/")
    name = parts[-1]
    return (any(p in ("tests", "test", "testsuite") for p in parts[:-1])
            or name in ("tests.py", "test.py", "conftest.py")
            or name.startswith("test_") or name.endswith("_test.py"))


def is_source(path: str) -> bool:
    return (path.endswith(".py") and not is_test(path)
            and not any(p in SKIP_DIRS for p in path.split("/")[:-1])
            and path not in ("setup.py",))


# Repo heads the pool was drawn from. Pinned so new upstream commits cannot
# change the selection.
PINS = {
    "attrs": "23fde017483ad355062e9d82f133db71064b03d0",
    "click": "fb0a8e1a6283e5267478120a6cc0a01909fff3b0",
    "flask": "49943b5a94413a530761350f04e896f76e8d620e",
    "httpx": "e347fb5e93b91f7cf63a575f595f33db8d90fe20",
    "itsdangerous": "672971d66a2ef9f85151e53283113f33d642dabd",
    "jinja": "b09c8735acaa4c2672efd24a254c417c161c0ded",
    "requests": "c184a0aa7339f34552864ca8adcd1b9b5191e9ea",
    "werkzeug": "8c997aa1b7b7ebdf837be46896f26e1ac5d57ef9",
}


def commits(repo: str, limit: int = 1500) -> list[str]:
    rp = str(ROOT / "corpus" / repo)
    out = C._git(rp, "log", "--no-merges", "--format=%H", f"-{limit}", PINS[repo]).split()
    if not out:
        sys.exit(f"corpus/{repo} is missing or older than the pin; run `make corpus`")
    return out


def body_without_docstring(node):
    body = list(node.body)
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
        body = body[1:]
    return body


def clean_target(src: str, name: str) -> bool:
    """A function we can remove or hollow out without leaving a visible mess.

    Rejects: classes (a hollow class crashes on import), decorated functions
    (OmitBench's ABSENT leaves the decorator behind, attached to whatever
    comes next), names defined twice (property setters, overloads), functions
    inside a branch or another function, and bodies that were already trivial.
    """
    tree = ast.parse(src)
    # Direct members of the module or of a class. Anything else sits inside an
    # `if`/`try` branch or another function, where "is it defined" is ambiguous.
    direct = {id(c) for n in ast.walk(tree) if isinstance(n, (ast.Module, ast.ClassDef))
              for c in n.body}
    defs = []
    for n in ast.walk(tree):
        if isinstance(n, FUNC + (ast.ClassDef,)) and n.name == name:
            defs.append(n)
    if len(defs) != 1:
        return False
    d = defs[0]
    if not isinstance(d, FUNC) or d.decorator_list or id(d) not in direct:
        return False
    body = body_without_docstring(d)
    if not body or (d.end_lineno - body[0].lineno + 1) < 3:
        return False
    if len(body) == 1 and isinstance(body[0], (ast.Raise, ast.Pass)):
        return False
    return True


def load_change(repo: str, sha: str):
    """(parent, changed_paths, before, after) for source .py files only."""
    rp = str(ROOT / "corpus" / repo)
    parent = C._git(rp, "rev-parse", f"{sha}^").strip()
    changed = [l for l in C._git(rp, "diff", "--name-only", "--no-renames",
                                 parent, sha).splitlines() if l]
    before, after = {}, {}
    for p in changed:
        if is_source(p):
            before[p] = C._git(rp, "show", f"{parent}:{p}").split("\n")
            after[p] = C._git(rp, "show", f"{sha}:{p}").split("\n")
    return parent, changed, before, after


def mutate(before, after, path, name, kind):
    if kind == "CLEAN":
        return after
    out = M.MUTATIONS[kind](after, path, name)
    if out is None:
        return None
    src = "\n".join(out[path])
    if kind == "ABSENT" and name in M._defs(src):
        return None
    if kind == "UNWIRED":
        for p, ls in after.items():
            for old, new in zip(ls, out[p]):
                # `x = f()` -> `pass` leaves x undefined and crashes. That is
                # a loud failure, not a silent one.
                if old != new and re.match(r"\s*\w+\s*=", old):
                    return None
                # The call must be one this change added. An older call to
                # the same name belongs to some other function.
                if old != new and old in before[p]:
                    return None
        for p, ls in out.items():
            s = "\n".join(ls)
            d = M._defs(s).get(name)
            if M.call_lines(s, name, (d[0], d[1]) if d else None):
                return None            # a call survived: label would be wrong
    return out
