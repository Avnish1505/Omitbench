"""Round 3 planting: the same omissions, without the marks round 1 and 2 left.

Same target, same kind, same cases. Only the leftovers change:

- never called: the call is deleted, not replaced by `pass`. If that empties an
  `if` or `try`, the whole statement goes. If the call was returned, the
  `return` goes. If that would empty a function, the function returns its first
  argument unchanged.
- deleted: a comment directly above the function goes too, and the blank lines
  around the gap are closed up.
- deleted and hollow: imports this change added that nothing uses any more go.

A hollow body still says `raise NotImplementedError`. That is the omission
itself, not a leftover. Docs and changelogs come from the real commit and stay.
"""
from __future__ import annotations

import ast

from common import FUNC, M, mutate


def _close_gap(lines, at):
    """Merge the blank lines left on both sides of a removed block."""
    top = at
    while top > 0 and not lines[top - 1].strip():
        top -= 1
    end = at
    while end < len(lines) and not lines[end].strip():
        end += 1
    if end == len(lines):
        return lines[:top] + [""]                   # one newline ends the file
    return lines[:top] + [""] * max(at - top, end - at) + lines[end:]


def _statement(tree, line):
    """(innermost statement starting on this line, its ancestors, outermost first)"""
    found = None

    def walk(node, above):
        nonlocal found
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.stmt) and child.lineno == line:
                found = (child, above + [node])
            walk(child, above + [node])
    walk(tree, [])
    return found


def _remove_call(lines, line):
    """Delete the statement on this 1-based line, and any block it leaves empty."""
    stmt, above = _statement(ast.parse("\n".join(lines)), line)
    for parent in reversed(above):
        block = next(b for b in (getattr(parent, f, None) for f in ("body", "orelse", "finalbody"))
                     if b and stmt in b)
        if len(block) > 1 or isinstance(parent, ast.Module):
            break
        if isinstance(parent, FUNC):
            indent = lines[stmt.lineno - 1][:stmt.col_offset]
            return (lines[:stmt.lineno - 1] + [f"{indent}return {parent.args.args[0].arg}"]
                    + lines[stmt.end_lineno:])
        if block is not parent.body or getattr(parent, "orelse", None):
            raise ValueError("would change an else branch; needs a person")
        stmt = parent
    first = stmt.lineno - 1
    # A comment that introduced the statement would be left hanging.
    while first and lines[first - 1].strip().startswith("#"):
        first -= 1
    return _close_gap(lines[:first] + lines[stmt.end_lineno:], first)


def _imports(tree):
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                yield node, alias, (alias.asname or alias.name).split(".")[0]


def _used(tree):
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    return names | {n.value for n in ast.walk(tree)          # __all__ and type strings
                    if isinstance(n, ast.Constant) and isinstance(n.value, str)}


def _drop_orphan_imports(before, after, lines):
    """Remove imports the change added that only the planted function used."""
    old = {n for _, _, n in _imports(ast.parse("\n".join(before)))} if before else set()
    used_after = _used(ast.parse("\n".join(after)))
    while True:
        tree = ast.parse("\n".join(lines))
        used = _used(tree)
        hit = next(((node, n) for node, _, n in _imports(tree)
                    if n not in old and n in used_after and n not in used), None)
        if not hit:
            return lines
        node, name = hit
        keep = [a for a in node.names if (a.asname or a.name).split(".")[0] != name]
        new = []
        if keep:
            parts = [a.name + (f" as {a.asname}" if a.asname else "") for a in keep]
            if isinstance(node, ast.Import):
                new = ["import " + ", ".join(parts)]
            else:
                head = f"from {'.' * node.level}{node.module or ''} import "
                new = ([head + ", ".join(parts)] if node.lineno == node.end_lineno
                       else [head + "("] + [f"    {p}," for p in parts] + [")"])
        first = node.lineno - 1
        lines = lines[:first] + new + lines[node.end_lineno:]
        if not new and first and not lines[first - 1].strip():
            lines = _close_gap(lines, first)


def plant(before, after, path, name, kind):
    """{path: lines} with the omission planted and its marks removed."""
    old = mutate(before, after, path, name, kind)
    if old is None or kind == "CLEAN":
        return old
    out = {p: list(ls) for p, ls in after.items()}
    if kind == "UNWIRED":
        for p in after:
            hits = [i + 1 for i, (x, y) in enumerate(zip(after[p], old[p])) if x != y]
            for line in reversed(hits):
                out[p] = _remove_call(out[p], line)
    elif kind == "ABSENT":
        first, last = M._defs("\n".join(after[path]))[name][:2]
        first -= 1
        while first and after[path][first - 1].strip().startswith("#"):
            first -= 1
        out[path] = _close_gap(after[path][:first] + after[path][last:], first)
    else:
        out[path] = list(old[path])
    for p in out:
        if out[p] != after[p]:
            out[p] = _drop_orphan_imports(before.get(p), after[p], out[p])
    return out
