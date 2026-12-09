---
name: architecture-drift
description: >
  Check a documented architecture baseline against the code and report where
  they differ, then turn the dependency rules that matter into executable
  checks (import-linter, dependency-cruiser, or an AST test) and run them. Use
  when architecture docs may be stale, before a release or review, after a
  large merge, or when asked whether the code still follows its architecture.
---

# Architecture drift

**Invoke:** `/architecture-drift`
**Use when:** a baseline exists (from [architecture-retrofit](../architecture-retrofit/SKILL.md)
or hand-written) and you must know whether the code still matches it.
**Needs:** a `docs/architecture/` that names units and, ideally, dependency
rules. With none, run `architecture-retrofit` first.

**Architecture drift** is any difference between the documented architecture
and the code, in either direction. See
[the definition](../../CONTEXT.md#language-architecture). Drift is a finding, not a verdict:
the code may be wrong, or the doc may be stale.

## Rules

1. **Run it or do not claim it.** A rule holds only if a check ran and passed.
   "Looks fine" is not a result. Say which rules you could not turn into a
   check, and why.
2. **Code wins over docs** for what *is*. The doc wins for what *should be*,
   only where it states a rule on purpose (an ADR, a "must not import").
3. **Minimal doc edits.** Propose the smallest change that restores honesty.
   Never rewrite the baseline wholesale.
4. **Report the few findings that matter,** with evidence paths. Not a dump.

## Procedure

### 1. Anchor

Read the baseline and the commit it describes. If it names none, use the last
commit that touched `docs/architecture/` (`git log -1 --format=%h -- docs/architecture`).

### 2. Re-run the evidence

Repeat the baseline's own commands (it lists them). Then diff by unit since the
anchor: `git diff --stat <sha>..HEAD -- <unit>` per unit. Report:

- **New** units with no entry in the baseline.
- **Removed or moved** units the baseline still lists.
- **New dependencies** between units (compare the import graph to the table).
- **New cycles** between units.

### 3. Classify each finding

| Class | Meaning | Usual fix |
| --- | --- | --- |
| Undocumented | Code has it, doc does not | Add a row to the baseline |
| Violation | Breaks a rule the doc states on purpose | Fix the code, or write an ADR that changes the rule |
| Stale | Doc says something the code no longer does | Edit the doc |

If you cannot tell Violation from Stale, it is neither: log an open issue.

### 4. Turn rules into checks

For each stated dependency rule ("routes must not import database"), write the
check in the tool that fits the stack, run it, and keep the config.

| Stack | Tool | Rule type |
| --- | --- | --- |
| Python | `import-linter` (`uvx --from import-linter lint-imports`) | `forbidden`, `layers`, `independence` contracts |
| TypeScript/JS | `dependency-cruiser` or `madge --circular` | forbidden paths, cycles |
| Any | an AST or `rg` test in the repo's own test suite | fallback; say it is a text check |

The check must **fail on the current code if the rule is broken**. Run it once
and read the failure: a rule that cannot fail proves nothing.

Offer, do not install: wiring the check into CI or pre-commit.

### 5. Report

Findings (class, evidence path, proposed doc edit), checks run with
pass/fail, rules with no check and why, and what static analysis cannot see
here (see the baseline's **Cannot see** section).

## Examples

Real run, `babblr`, rule taken from its `CLAUDE.md` ("never Route → Repository
directly", read as: routes go through services, not the database module).
Check, `uvx --from import-linter lint-imports` with this contract:

```ini
[importlinter:contract:routes-not-database]
type = forbidden
source_modules = app.routes
forbidden_modules = app.database
```

Result: **broken**, 10 imports: 9 route modules import `app.database.db`
directly (e.g. `app.routes.chat -> app.database.db (l.9)`), and
`app.routes.vocabulary` also reaches it through `app.models.models`. Class:
Violation if the rule is meant literally. Stale if `database.db` is only the
session factory, which a route may legitimately take. Not decided by the tool;
logged as an open issue for the owner.
