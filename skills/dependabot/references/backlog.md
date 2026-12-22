# Backlog: serial merges or one consolidated PR

Disclosed reference for [`SKILL.md`](../SKILL.md) Step 7.

## Choose

| Situation | Strategy |
|---|---|
| Routine patch and minor PRs, including lock-only ones | **Serial** (Step 8). The hunks rarely collide; Dependabot rebases the one that goes stale |
| More than ~5 open PRs on one lockfile, a direct pin a major or more behind, or a PR a human has to fix anyway | **Consolidated**: one branch that makes the small PRs obsolete |

Consolidated is a proposal: it edits manifests, so make it only when the user
asks (majors still need their explicit authorization, Step 0).

## Consolidated PR

| Ecosystem | Upgrade |
|---|---|
| uv | `uv lock --upgrade`, raise direct pins in `pyproject.toml` (`uv tree --outdated --depth 1` lists them), `uv lock`, `uv sync`, run the tests |
| npm | `npm update`, majors from `npm outdated` with `npm install <pkg>@latest`, then `npm ci`, lint, test, build |

- A green suite is not enough for a major whose calls the tests mock: add a
  smoke check that imports the package and touches the API the project uses.
- Hold back what cannot move (a peer range excludes it) and file a
  `dependency-cap` issue ([version-caps.md](version-caps.md)).
- It is your own PR, not a Dependabot PR: land it through `finish-work`.

Afterwards, compare the base branch's lockfile with each open PR's target.
Dependabot closes the obsolete ones, some only at its next scan. Do not close
them by hand unless they stay stale: a manual close makes Dependabot ignore
that version.

## A pass is never final

Dependabot's open-PR limit holds updates back, so new PRs can appear right
after a merge round. Say so in the report, and recommend `groups:` in
`.github/dependabot.yml` (one grouped minor/patch PR per ecosystem). Watch the
base-branch run of one round before merging the next.

## Reading the check rollup

- CI on both `push` and `pull_request` lists every check twice in
  `statusCheckRollup`. Judge each entry; never compare counts.
- Required checks with `strict: false` let a `BEHIND` PR merge. Only `DIRTY`
  needs `@dependabot rebase`.
