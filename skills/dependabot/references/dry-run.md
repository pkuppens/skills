# Dry-run mode: verdicts as comments, no approval, no merge

Use when the invocation asks for verdicts without merging ("as comments, no
merging", "dry run", "just tell me what you would do"). Without such a request
the normal flow applies.

## What changes

| Step | Normal | Dry run |
|---|---|---|
| 2-6 | classify, CI, rebase, review checks, decide | unchanged: the verdict is computed the same way |
| 7 | plan table, then proceed | print the table; the action column says `would approve and merge` instead of `merge` |
| 8 | `--approve` (Template A) then merge | `gh pr review <n> --comment` only; never `--approve`, never `gh pr merge` |
| 9 | babysit the base branch | skipped: nothing merged |
| 11 | report merges | report the verdicts and what would have merged |

A comment review is still a formal review, so it counts as a review contribution.
`--approve` is excluded on purpose: an approval can satisfy branch protection or
trigger auto-merge, and the person asked for neither.

## Comment shape

Use the Template A body, with the first line changed to:

`**Verdict:** would approve and merge ({severity}, CI green, rebase clean). Not merging by request.`

Keep the Packages and Evidence tables, and drop the "Merging by {squash | rebase}" line.
Held PRs use Templates B-D unchanged.

## After the dry run

Say which PRs would merge, so the person can answer "go" for exactly that list.
Do not repeat the checks when they do: re-run only Steps 3-4 (CI and rebase can
change in between) and `--match-head-commit` at merge time catches new pushes.
