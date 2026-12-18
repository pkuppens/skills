# ADR 006: One installed source of truth for personal skills, and versioning

**Status:** Proposed (questions, a recommendation and a spike; nothing is decided)
**Date:** 2026-12-17
**Context:** Issues [#110](https://github.com/pkuppens/skills/issues/110) and [#114](https://github.com/pkuppens/skills/issues/114), PRs [#113](https://github.com/pkuppens/skills/pull/113) and [#115](https://github.com/pkuppens/skills/pull/115) (both merged). Spike: [#116](https://github.com/pkuppens/skills/issues/116).

## Problem

#110 asked for "one copy, always the current one". #113/#115 answered with a PowerShell junction into the clone, and `-Mode Check` that reports when the linked skill differs from `origin/main`. A second clone that only holds `main` was tried in review and rejected by the owner as too much to ask (no worktrees either); linking to a feature branch is an explicit, valid choice, so the origin comparison ended as a `NOTE` (`-RequireOrigin` makes it `DRIFT`). That works for one person on Windows, but it only moves the problem: the source of truth is still *a git checkout that someone must keep pulled*, and the tooling is Windows-first PowerShell 7.

What was meant: one **installation** (not a clone) that is the source of truth for the skills a machine uses, updated deliberately, separate from the clone where skills are authored.

## Questions and findings

### 1. One installation instead of a checked-out clone

Split two roles that #115 mixes:

| Role | What it is | Branch state |
|------|------------|--------------|
| Authoring | the clone you edit skills in | any feature branch |
| Consumption | what Claude, Cursor and Codex load | released state only |

Today both roles share one folder, so an unmerged branch is live; #115 makes that visible with a note, not impossible. An installer separates the roles without a clone to babysit.

### 2. Can it be done properly and cross-platform?

`link-skill.ps1` is not the answer cross-platform: it needs PowerShell 7 and Windows junctions; the macOS/Linux `ln -s` path is documented but untested (#115 says so). Two native options exist; both are cross-platform by design:

| | Claude Code plugin marketplace | [APM](https://microsoft.github.io/apm/) (Microsoft Agent Package Manager) |
|---|---|---|
| Already in this repo | Yes: `.claude-plugin/marketplace.json` lists every skill | No: needs an `apm.yml` |
| Install | `/plugin marketplace add pkuppens/skills`, then `claude plugin install <skill>@pkuppens-skills` | `apm install -g pkuppens/skills --skill dependabot` (user scope) |
| Targets | Claude Code only | Claude, Copilot, Cursor, Codex, Gemini, others; writes `~/.claude/skills/` and `~/.agents/skills/` |
| Update | `claude plugin update`, or background auto-update switched on per user | `apm update` (consent prompt, `--dry-run`); `apm install --frozen` reproduces the lock |
| Pin / lock | `ref` or `sha` on the entry; `version` | `#tag`/SHA in `apm.yml`; `apm.lock.yaml` records commit and a SHA-256 per file |
| Drift check | not found in the docs | `apm audit` reports drift |
| Cost | Claude-only; skill names are probably prefixed by the plugin name (verify); the overlay trick for `disable-model-invocation` has no equivalent yet (verify) | young tool; files are copied, so editing a live skill in place no longer works (authoring happens in the clone) |

Sources: [host a marketplace](https://code.claude.com/docs/en/plugins/host-marketplace.md), [APM docs](https://microsoft.github.io/apm/llms-full.txt). Items marked *verify* were not tested.

**Recommendation:** spike both on `dependabot` + `improve-skill` (task list in the issue), then decide. Prefer the marketplace if Claude is the only harness that matters, APM if Cursor/Codex must get the same skills. `link-skill.ps1` stays as the authoring-side tool and a stopgap.

### 3. Semantic versioning: needed?

The consumption mechanisms decide this:

- Claude Code: with `version` omitted in `plugin.json` and the marketplace entry, **installs track commits**. If `version` is set and not bumped, users **silently stay on the old copy**. This repo's marketplace entries set none, which is the safe default.
- APM: tracks tags/SHAs; semver only matters if someone pins a tag.

So: **do not hand-maintain versions** while the only consumer is the owner. Introduce them when a consumer needs one: a skill that depends on another with a range (`dependencies` in `plugin.json` accept `~2.1.0`, resolved against `<plugin>--v<version>` tags), or a second person pinning. If introduced, derive the bump from the commit types (`feat` = minor, `fix` = patch) for the files under `skills/<name>/`, in CI, never by hand. [#8](https://github.com/pkuppens/skills/issues/8) (v1.0.0 tag) is the same decision for the repo as a whole.

On the installed side what matters is **drift**, not a number: "does what I run equal `origin/main` (or the lock)?". #115 answers that for junctions; `apm audit` or a plugin update answers it for the other two.

### 4. Does `dependabot` bootstrap its own versions?

Yes, and it is circular: the skill that judges updates is itself an update target.

- It can **warn** about itself: at the start of a run, compare the installed skill with the source (the same check as `-Mode Check`) and say so when behind. This is cheap and not circular.
- It should **not auto-merge updates to itself**. A bump to the skill that gates merges needs a human or a different reviewer.
- If callers (`contribute`) depend on it, declare that: plugin `dependencies` with a range, or an APM transitive dependency. A missing or too-old `dependabot` then fails at install, not at run time (the failure seen in #110: `contribute` could not invoke it).
- If skills are declared in `apm.yml`, Dependabot and Renovate can open PRs for those pins, and the `dependabot` skill can review them. The self-pin stays a manual merge.

### 5. A specialised skill/agent manager?

APM is that manager (manifest, lockfile, hashes, policy, update bots). It fits the "one installation" goal better than the junction. Open risks: project maturity, Windows behaviour, whether a local or private source works for unmerged testing, and the overlay gap above. These are the spike's questions.

## Owner direction (review of #115)

Preferred outcome: a skill manager that detects version updates in the repos that use the skills. That needs release management in this repo, which the owner accepts as professional. Treat it as the leading option in the spike; [#8](https://github.com/pkuppens/skills/issues/8) is the first release step.

## Proposed next steps

Tracked in the linked issue. #115 stays as the stopgap and is not extended further.

## Not decided here

- Marketplace vs APM.
- Whether to version at all, and if so per skill or per repo.
