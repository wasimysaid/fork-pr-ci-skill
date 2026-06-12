# Fork PR CI Skill

Skill for staging an upstream Unsloth PR on a personal fork so GitHub Actions can run without waiting on the main repository queue.

## Install

```bash
mkdir -p ~/.codex/skills
git clone https://github.com/wasimysaid/fork-pr-ci-skill.git ~/.codex/skills/fork-pr-ci
```

If the skill already exists locally:

```bash
cd ~/.codex/skills/fork-pr-ci
git pull --ff-only
```

## Use

From an Unsloth PR worktree:

```text
$fork-pr-ci run CI for this current Unsloth PR worktree on my fork
```

Or run the helper directly:

```bash
python3 ~/.codex/skills/fork-pr-ci/scripts/stage_pr_ci.py \
  --worktree "$PWD" \
  --fork-repo wasimysaid/unsloth \
  --upstream-repo unslothai/unsloth \
  --reuse
```

Use `--dry-run` first to inspect the detected PR metadata without cloning, branching, pushing, or opening a PR.

## Safety

- Fast-forwards fork `main` from upstream `main` only when the fork has no unique commits.
- Stops if fork `main` has commits not present upstream.
- Never force pushes `main`.
- Opens disposable fork PRs intended only for CI validation.
- Runs git pushes with `GH_TOKEN` removed from that command environment, which avoids token-scope failures when workflow files are involved.
