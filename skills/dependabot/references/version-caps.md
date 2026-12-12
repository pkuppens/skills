# Bumps that cannot merge as is, and version caps

Disclosed reference for [`SKILL.md`](../SKILL.md) Steps 6 and 10. A
[version cap](../../../CONTEXT.md#language) is any rule that keeps a
dependency below a newer release.

Newest is not the goal. A working, safe project that stays upgradable is.

## Choose the way forward

First find what breaks (failing log, release notes, R4 usage). Then take the
first row that applies. "Matters" and "small" are defined below.

| Situation | Way forward |
|---|---|
| Nothing the project uses changed, checks pass | Merge (SKILL.md Step 6; a major still needs authorization) |
| The change is small and mechanical | **Adapt** |
| The change is large, and the new version matters | **Plan a rewrite**, with a temporary cap |
| Anything else: upstream bug, peer not ready, large change for little value | **Cap** |

**Matters:** it fixes an advisory the project is exposed to; it fixes a bug or
adds a feature the project needs; the current line or runtime is at end of
life; or staying blocks other updates.

**Small** (a default, the project may set its own): about 50 changed lines or
fewer in at most 3 files, each change named in the migration notes, and an
existing or added test exercises it.

A security fix is never only capped. When a cap is unavoidable (no working
upgrade yet), record the exposure and any mitigation, and make it due in 30
days.

## Apply (only when the user asks)

Each is your own PR, not a Dependabot PR: it goes through the normal review
gate (the `finish-work` skill where available).

- **Adapt:** branch from the base branch, bump and fix the code together, and
  link the Dependabot PR. Let Dependabot close its PR after the merge. Pushing
  to the Dependabot branch instead stops Dependabot from updating it.
- **Plan a rewrite:** open an issue with the value, the breaking changes that
  are used, and an effort estimate. Cap until it is done, and link the cap to
  the issue.
- **Cap:** add both, because either alone can fail:
  - an upper bound in the manifest (`>=2.31,<3`, `~=2.31`, `~2.3.0`), which
    stops installs from drifting up. Dependabot can raise it
    (`versioning-strategy` `widen` or `increase`);
  - an `ignore` entry in `.github/dependabot.yml`, as narrow as possible
    (`versions: [">=3"]`, not the whole package). Prefer it to
    `@dependabot ignore ...` comments, which leave no trace in the repo.

  Assume an `ignore` can also suppress the security update for that package:
  revalidation checks advisories itself.

## Record

One issue per cap, label `dependency-cap`, assigned to the user:

```markdown
**Package:** {name} ({ecosystem}), capped at {specifier}
**Where:** {manifest line}, {dependabot.yml entry}
**Why:** {failing test or log line, release note, upstream issue link}
**Lift when:** {concrete condition, e.g. "plugin-x supports 3.x"}
**Revalidate by:** {YYYY-MM-DD}
**History:** {date: capped | renewed, evidence}
```

Beside the cap, where the file format allows comments:
`# cap #{issue}, revalidate by {YYYY-MM-DD}`.

Default interval: **90 days**; 30 days with an open advisory. The project may
set its own.

## Revalidate

Due when any holds: the date passed; an advisory affects the capped version
(`gh api repos/<o>/<r>/dependabot/alerts --jq '.[] | select(.state=="open")'`,
and https://osv.dev for packages under an `ignore`); the "lift when" condition
is met; or a newer release claims to fix the blocker.

In a throwaway worktree, remove the cap, install the latest version (`uv lock
--upgrade-package <pkg>`, or `npm install <pkg>@latest`), and run what CI
runs. Run it as isolated as SKILL.md Step 5a requires, and do not commit it.
Then:

| Result | Outcome | Action |
|---|---|---|
| Passes | **Lift** | Recommend a PR that removes both the bound and the `ignore`, and closes the issue |
| Fails, same blocker | **Renew** | Comment the evidence, set the next date |
| Fails, a small change would fix it | **Adapt** | As above |
| It would be the third renewal, or an advisory with no way forward | **Escalate** | Put it first in the report: rewrite, replace the dependency, or accept the risk in writing |

Without permission to write issues, report the outcome instead.
