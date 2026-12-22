"""Print unit-to-unit import edges and cycles for a Python source tree.

Usage: python py_import_graph.py <source_root> [depth]
       python py_import_graph.py --self-test

A unit is the first `depth` path segments below <source_root> (default 1); a
package's __init__.py belongs to the package. Only absolute imports that resolve
to another unit inside the tree are counted, so third-party and stdlib imports
never appear; skipped relative imports are reported as a count.

Each edge count is split by kind:
  runtime    module-level import
  local      inside a function: a real dependency, not executed at import time
  type-only  under `if TYPE_CHECKING:`: never executed
Cycles are found over runtime and local imports; type-only imports are left out.

Static imports only: dynamic imports, importlib, plugin registries and
string-based wiring are invisible.
"""
import ast
import collections
import pathlib
import sys
import tempfile

SKIP = {".venv", "venv", "node_modules", "__pycache__", "tests", "test", "migrations"}


def is_type_checking(test):
    return (isinstance(test, ast.Name) and test.id == "TYPE_CHECKING") or (
        isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING"
    )


def imports(node, kind="runtime"):
    """Yield (import node, kind) for every import below `node`."""
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.Import, ast.ImportFrom)):
            yield child, kind
        elif isinstance(child, ast.If) and is_type_checking(child.test):
            for stmt in child.body:
                yield from imports(ast.Module(body=[stmt], type_ignores=[]), "type-only")
            yield from imports(ast.Module(body=child.orelse, type_ignores=[]), kind)
        elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) and kind == "runtime":
            yield from imports(child, "local")
        else:
            yield from imports(child, kind)


def graph(root, depth=1):
    """Return ({(src, dst): Counter(kind)}, number of relative imports skipped)."""
    files = [p for p in root.rglob("*.py") if not SKIP & set(p.relative_to(root).parts)]

    def unit_of_path(p):
        parts = p.relative_to(root).with_suffix("").parts
        if parts[-1] == "__init__":
            parts = parts[:-1] or (root.name,)
        return ".".join(parts[:depth])

    units = {unit_of_path(p) for p in files}

    def unit_of_import(dotted):
        parts = dotted.split(".")
        if parts[0] == root.name:  # `app.routes.chat` when root is .../app
            parts = parts[1:]
        cand = ".".join(parts[:depth])
        return cand if cand in units else None

    edges = collections.defaultdict(collections.Counter)
    relative = 0
    for p in files:
        src = unit_of_path(p)
        for node, kind in imports(ast.parse(p.read_text(encoding="utf-8-sig", errors="ignore"))):
            if isinstance(node, ast.ImportFrom):
                if node.level:
                    relative += 1
                    continue
                targets = [node.module]
            else:
                targets = [a.name for a in node.names]
            for t in targets:
                dst = unit_of_import(t)
                if dst and dst != src:
                    edges[(src, dst)][kind] += 1
    return edges, relative


def cycles(edges):
    """Strongly connected components with more than one unit, ignoring type-only edges."""
    nxt = collections.defaultdict(set)
    for (a, b), kinds in edges.items():
        if kinds["runtime"] or kinds["local"]:
            nxt[a].add(b)

    def reach(start):
        seen, todo = set(), [start]
        while todo:
            for n in nxt.get(todo.pop(), ()):
                if n not in seen:
                    seen.add(n)
                    todo.append(n)
        return seen

    reachable = {u: reach(u) for u in list(nxt)}
    found = set()
    for u, seen in reachable.items():
        group = frozenset(v for v in seen if u in reachable.get(v, ())) | {u}
        if len(group) > 1:
            found.add(group)
    return sorted(sorted(g) for g in found)


def report(edges, relative):
    lines = []
    for (a, b), kinds in sorted(edges.items()):
        detail = ", ".join(f"{kinds[k]} {k}" for k in ("local", "type-only") if kinds[k])
        lines.append(f"{a} -> {b}  x{sum(kinds.values())}" + (f"  ({detail})" if detail else ""))
    found = cycles(edges)
    lines.append("")
    lines += [f"cycle: {' <-> '.join(c)}" for c in found] or ["cycles: none"]
    lines.append(f"relative imports skipped: {relative}")
    return "\n".join(lines)


def self_test():
    tree = {
        "events/__init__.py": "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    from services import s\n",
        "services/__init__.py": "",
        "services/s.py": "import events\nfrom . import x\n",
        "api/routes.py": "def f():\n    from services.s import g\n",
        "core/a.py": "import api.routes\n",
        "api/back.py": "from core import a\n",
    }
    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp).resolve()
        for name, text in tree.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(text, encoding="utf-8")
        edges, relative = graph(root)
        assert edges[("events", "services")] == {"type-only": 1}, edges
        assert edges[("api", "services")] == {"local": 1}, edges
        assert cycles(edges) == [["api", "core"]], cycles(edges)
        assert relative == 1, relative
        deep, _ = graph(root, 2)
        assert not [u for pair in deep for u in pair if "__init__" in u], deep
    print("self-test passed")


if __name__ == "__main__":
    if sys.argv[1] == "--self-test":
        self_test()
    else:
        source = pathlib.Path(sys.argv[1]).resolve()
        print(report(*graph(source, int(sys.argv[2]) if len(sys.argv) > 2 else 1)))
