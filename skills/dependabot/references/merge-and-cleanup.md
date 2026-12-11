# Merge strategy and branch cleanup

Disclosed reference for [`SKILL.md`](../SKILL.md) Step 8.

## Merge strategy

Prefer squash, authored by you. A squash commit takes the author you pass
with `--author-email`; a rebase replays Dependabot's own commit and can never
count as yours. Use your GitHub noreply address, so your personal email stays
out of public history.

### Which noreply address

GitHub accepts only an address linked to your account. Most accounts have
`<id>+<login>@users.noreply.github.com`. Some that turned on a private email
before 2017-07-18 have only `<login>@users.noreply.github.com`, and GitHub
refuses the `<id>+` form for them with `GraphQL: Invalid email address
(mergePullRequest)` (sir-read-a-lot#78, an account from 2014). `gh api user/emails` would list the right one, but needs
the `user` token scope, which the default `gh` login lacks. So take the
address GitHub itself put on your earlier commits, then the two known forms:

```bash
read -r login id < <(gh api user --jq '"\(.login) \(.id)"')
seen=$(gh api "repos/<repo>/commits?author=$login&per_page=30" --jq \
  '[.[].commit.author.email | select(endswith("@users.noreply.github.com"))][0] // empty')
merged=
# $seen unquoted on purpose: when empty it adds no candidate.
for email in $seen "$id+$login@users.noreply.github.com" "$login@users.noreply.github.com"; do
  out=$(gh pr merge <number> --repo <repo> --squash --delete-branch \
    --author-email "$email" --match-head-commit <reviewed-head-sha> 2>&1) && { merged=$email; break; }
  echo "$out" | grep -q "Invalid email address" || break   # any other refusal: stop
done
if [ -n "$merged" ]; then echo "merged as $merged"
elif echo "$out" | grep -q "Invalid email address"; then echo "ALL_REFUSED"
else echo "$out"; fi
```

The filter keeps only noreply addresses, so a personal email on an old commit
is never reused. A refused email merges nothing (sir-read-a-lot#78 stayed open
after the refusal), so the next try is safe. Any other refusal (head moved,
checks, protection) ends the loop and prints its error. On `ALL_REFUSED`, merge
without `--author-email` and say in the report that the commit stays
Dependabot's. Report the `merged as` address.

A squash commit that carries an email linked to your account counts as a
contribution once it is on the default branch. What it loses is Dependabot's
own signature and trailer. The PR keeps the release notes, so put the bumped
packages and the PR URL in the commit body. Cleanup is the same as for a
rebase: `--delete-branch` and the repo's delete-on-merge setting remove the
branch. Fall back to rebase when the repo disallows squash, and say in the
report that the commit stays Dependabot's. Never use a merge commit unless it
is the only allowed strategy. Check what the repo allows:

```bash
gh repo view <repo> --json rebaseMergeAllowed,squashMergeAllowed,mergeCommitAllowed,deleteBranchOnMerge
```

`gh` reports a disallowed strategy. Try the next one in that order, never a
strategy the repo has not enabled.

## Branch cleanup

`--delete-branch` removes the PR's own branch. It does not remove leftovers:
a closed or superseded group PR, or a repo with auto-delete off. After the
merges, list what is left and delete only branches whose PR is merged or
closed:

```bash
git ls-remote --heads origin 'dependabot/*'
gh pr list --repo <repo> --state open --search "head:dependabot/" --json headRefName
```

Anything on the first list but not the second has no open PR. Delete it with
`git push origin --delete <branch>` after checking `gh pr list --state all
--head <branch>` shows it merged or closed. The `branch-cleanup` skill does
the same for local branches.
