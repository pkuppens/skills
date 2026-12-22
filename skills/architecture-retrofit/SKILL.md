---
name: architecture-retrofit
description: >
  Reverse engineer an as-is architecture baseline from the code of a repository
  whose architecture documentation is missing or stale. Builds the component inventory and
  dependency graph from re-runnable evidence, tags every claim Observed,
  Assumed or Unknown, and writes a small docs/architecture/ baseline. Use when
  asked what the architecture of an existing code base is, to retrofit or
  document an architecture, or before refactoring code nobody can explain.
---

# Architecture retrofit

**Invoke:** `/architecture-retrofit`
**Use when:** a repository has code but no architecture, or its architecture
docs are stale, and you need an honest **as-is baseline** before you change,
own, or review anything.
**Not for:** choosing a target architecture ([architecture-pattern-selector](../architecture-pattern-selector/SKILL.md)),
or keeping the baseline true later ([architecture-drift](../architecture-drift/SKILL.md)).

An **as-is baseline** is what the code does today, written down with evidence.
It is not what the README says and not what the team wishes. The terms
[as-is baseline and architecture unit](../../CONTEXT.md#language-architecture) have one definition
for this library.

## Rules

1. **Evidence first.** Do not ask "what is this project about" before reading
   the repo. Ask only when the evidence cannot answer, and then log it (rule 4).
2. **Tag every claim.** **Observed** = you ran a command or read a file and can
   cite it (`path:line` or the command). **Assumed** = a reasonable inference,
   say from what. **Unknown** = no evidence.
3. **Code beats docs.** When the README and the code disagree, record both and
   state the code's version as the baseline.
4. **Unknowns become open issues,** not questions mid-run. Each gets 2-4
   options. Keep them in the open-issues file (step 5).
5. **Say what you cannot see.** Static analysis misses dynamic dispatch,
   reflection, dependency injection by config, plugin registries, and
   string-built imports. List which of these this repo uses.

## Confidence

| Level | Earned by |
| --- | --- |
| High | A tool output you re-ran (import graph, `git log`) **and** a file you read agree |
| Medium | One of the two, or two tool outputs that do not overlap |
| Low | Naming, directory layout, or README only |

## Procedure

### 1. Orient (minutes, not hours)

Read `README*`, manifests (`pyproject.toml`, `package.json`, `*.csproj`,
`pom.xml`), `Dockerfile`/`docker-compose*`, CI files, and find the entrypoints
(`main.py`, `app.py`, `index.ts`, `Program.cs`, `__main__`). Write the system's
purpose in one sentence and mark it Observed or Assumed.

**Inventory existing docs** (`docs/**`, ADRs, `CLAUDE.md`). Treat every
statement in them as a claim to verify, and list the stale ones. **Harvest the
stated rules** ("routes go through services") and check each against the import
graph in step 3; keeping them true is [architecture-drift](../architecture-drift/SKILL.md).

### 2. Choose the architecture unit

Pick the unit that the repo really uses, and **say which one and why**. Default
to the **component** (C4 level 3: a group of files with one responsibility,
smaller than a deployable container, larger than a file). Switch when the
evidence says otherwise:

| Evidence | Unit |
| --- | --- |
| Top-level dirs are `routes/`, `services/`, `models/` | **Layers**: report them, then look inside each for components |
| One dir per feature or domain term | **Bounded contexts / feature modules** |
| Several deployables (Dockerfiles, `apps/*`, workspaces) | **Containers**, then components per container |
| Monorepo of libraries | **Packages** |

### 3. Build the evidence (re-runnable)

Run these and keep the output. Put the commands in the baseline so the next
run repeats them.

- **Import graph.** Python: `python scripts/py_import_graph.py <src_root> 1`
  (this skill ships it; static, absolute imports only). It splits edges into
  runtime, local and type-only, lists cycles, and counts the relative imports it
  skipped (put that count under **Cannot see**). TypeScript:
  `npx madge --extensions ts,tsx --ts-config tsconfig.json --exclude '^(\.next|node_modules)' --json <src>`
  (add `--circular` for cycles) or `npx dependency-cruiser`. Roll madge's file
  graph up to units by piping the `--json` output into:

  ```bash
  python -c 'import sys,json,collections
  c=collections.Counter((f.split("/")[0],d.split("/")[0]) for f,ds in json.load(sys.stdin).items() for d in ds)
  [print(f"{a} -> {b}  x{n}") for (a,b),n in sorted(c.items()) if a!=b]'
  ```

  Other stacks: `rg` for the import or `using` keyword, grouped by unit, and
  say that it is a text search with no soundness (see
  [call-site-exhaustiveness](../call-site-exhaustiveness/SKILL.md)).
- **Activity.** `git log --since=6.months --name-only --pretty=format: -- <src> | grep -v '^$' | cut -d/ -f<N> | sort | uniq -c | sort -rn`.
  Churn shows which units are alive. Files that change together across units
  (`git log --name-only`, count pairs) show coupling the imports do not.
- **Size and tests.** File count and lines per unit; which units have tests.
- **Optional.** If `understand-anything:understand` is installed, its layer
  map is one more evidence source. Treat its output as Medium, not High.

### 4. Write the baseline

Create or update, with small additive diffs. Where the repo already has
architecture docs, follow their naming and numbering: append to the existing
open-issues file (say `99-open-issues.md`) and link the baseline from the
existing index instead of adding a second set. Otherwise:

```text
docs/architecture/
  baseline.md       # purpose, unit chosen, component table, graph, what cannot be seen
  open-issues.md    # every Unknown, with options
```

`baseline.md` holds: the one-sentence purpose; the unit and why; a table of
units (`name | responsibility | evidence | depends on | confidence`); the
dependency graph as a Mermaid or ASCII diagram; the commit it describes; the
commands that produced it; and a **Cannot see** section (rule 5). Cite
evidence as "Observed from `path/file.py:123`" or "Observed from
`py_import_graph.py` at `<sha>`".

### 5. Raise findings, do not fix them

The default is to change no code. File one issue per finding, with its evidence
and checkable acceptance criteria, and one task for the baseline itself. Search
for an existing issue first. Fix code only when the user asks.

### 6. Report

Return: purpose, unit chosen, the component table, the **three findings that
matter most** (cycles, layer skips, units with no tests and high churn,
README/code conflicts), and the open issues. Do not list everything you saw.

## Hand-offs

- Vocabulary and decisions found: `domain-modeling` (glossary, ADRs).
- A target architecture or seam to deepen: `codebase-design`.
- Before editing anything the baseline marks risky:
  [oracle-first-refactor](../oracle-first-refactor/SKILL.md).
- Staying honest later: [architecture-drift](../architecture-drift/SKILL.md).
- Ownership by component: the `codeowners` skill, once it exists (#72), reads
  the component table.

## Examples

Real run, `babblr` (FastAPI + React, 542 commits, no architecture docs).
Unit: layers (top level of `backend/app` is `routes/ services/ models/ database/`).

```text
python scripts/py_import_graph.py backend/app 1
routes -> models x21    routes -> services x12    routes -> database x9
services -> config x10  models -> database x1     database -> models x1
```

Observed: 9 of 11 route modules import `database` directly instead of going
through a service, and `models` and `database` import each other (a cycle).
Assumed: `database` is the session/engine module, so those are session
dependencies rather than repository calls; Unknown until `routes/chat.py` is
read. Churn over 6 months: `services` 3, `routes` 2: the logic lives in
`services`. Assumed: that is where a component split would start. Cannot see:
FastAPI `Depends(...)` wiring, which the import graph does not follow.
