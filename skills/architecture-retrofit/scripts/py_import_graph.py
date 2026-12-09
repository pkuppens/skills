"""Print unit-to-unit import edges for a Python source tree.

Usage: python py_import_graph.py <source_root> [depth]

A unit is the first `depth` path segments below <source_root> (default 1).
Only absolute imports that resolve to another unit inside the tree are counted
(relative imports are skipped), so
third-party and stdlib imports never appear. Static imports only: dynamic
imports, importlib, plugin registries and string-based wiring are invisible.
"""
import ast
import collections
import pathlib
import sys

root = pathlib.Path(sys.argv[1]).resolve()
depth = int(sys.argv[2]) if len(sys.argv) > 2 else 1
SKIP = {".venv", "venv", "node_modules", "__pycache__", "tests", "test", "migrations"}


def files():
    return [p for p in root.rglob("*.py") if not SKIP & set(p.relative_to(root).parts)]


def unit_of_path(p):
    parts = p.relative_to(root).with_suffix("").parts
    return ".".join(parts[:depth]) if len(parts) > depth else ".".join(parts)


units = {unit_of_path(p) for p in files()}


def unit_of_import(dotted):
    parts = dotted.split(".")
    if parts[0] == root.name:  # `app.routes.chat` when root is .../app
        parts = parts[1:]
    cand = ".".join(parts[:depth])
    return cand if cand in units else None


edges = collections.Counter()
for p in files():
    src = unit_of_path(p)
    for node in ast.walk(ast.parse(p.read_text(encoding="utf8", errors="ignore"))):
        if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            targets = [node.module]
        elif isinstance(node, ast.Import):
            targets = [a.name for a in node.names]
        else:
            continue
        for t in targets:
            dst = unit_of_import(t)
            if dst and dst != src:
                edges[(src, dst)] += 1

for (a, b), n in sorted(edges.items()):
    print(f"{a} -> {b}  x{n}")
