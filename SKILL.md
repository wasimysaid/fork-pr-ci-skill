---
name: fork-pr-ci
description: Use this when an Unsloth PR is already checked out in a local worktree and you need to open a disposable pull request on a personal fork, usually wasimysaid/unsloth, so GitHub Actions can run official fork CI without waiting on the upstream unslothai/unsloth queue.
---

# Fork PR CI

## Overview

This skill stages an already-reviewed Unsloth PR on a fork PR so the fork's GitHub Actions checks can run independently from the busy upstream queue.

Use it for requests like:

- "Run CI for this PR on my fork."
- "Open a staging PR on wasimysaid/unsloth from this worktree."
- "Reuse official Unsloth CI on my fork for this upstream PR."

## Defaults

- Upstream repo: `unslothai/unsloth`
- Fork repo: `wasimysaid/unsloth`
- Base branch: `main`
- Staging branch: `pr-<PR_NUMBER>-ci`
- Staging PRs are never merged. Close them after validation.

## Workflow

1. Confirm the source worktree context:

```bash
git status --short
git branch -vv
git remote -v
gh pr view --json number,url,headRefName,headRepositoryOwner
```

2. Prefer the helper script for the staging setup:

```bash
python3 ~/.codex/skills/fork-pr-ci/scripts/stage_pr_ci.py \
  --worktree "$PWD" \
  --fork-repo wasimysaid/unsloth \
  --upstream-repo unslothai/unsloth \
  --reuse
```

3. Watch the resulting fork checks:

```bash
gh run list -R wasimysaid/unsloth -b pr-<PR_NUMBER>-ci --limit 10
gh run view <RUN_ID> -R wasimysaid/unsloth --log-failed
```

## Safety Rules

- Use the local PR worktree as the source of truth for review and fixes before staging CI.
- Reuse official workflows already present on the fork. Do not create or sweep workflow files unless explicitly asked.
- Sync fork `main` only by fast-forwarding from upstream `main`.
- Stop if fork `main` has commits not present on upstream `main`.
- Never force push `main`.
- Do not merge the fork staging PR.
- If a push fails because `GH_TOKEN` lacks `workflow` scope, retry only that push with `GH_TOKEN` removed from the command environment.
- Report the staging PR URL, branch, relevant run IDs, failures, and any checks that could not run.

## Helper Script Behavior

`scripts/stage_pr_ci.py` performs the standard flow:

- Detects the upstream PR number from the source worktree unless `--pr` is provided.
- Fetches PR metadata from `gh api repos/<upstream>/pulls/<PR>`.
- Clones or reuses the fork repo in a sibling staging directory.
- Adds the upstream remote if missing.
- Verifies fork `main` has no unique commits before fast-forwarding it.
- Creates a disposable staging branch from fork `main`.
- Fetches and merges the original PR head branch.
- Pushes the staging branch to the fork.
- Opens a fork PR against fork `main`.
- Lists recent workflow runs for the staging branch.

Use `--dry-run` when you only want the planned commands and metadata.

