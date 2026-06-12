#!/usr/bin/env python3
"""Create a disposable fork PR so GitHub Actions can validate an upstream PR."""

from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
import sys
from datetime import datetime
from pathlib import Path


def run(cmd, cwd=None, capture=False, env=None, check=True):
    where = f" (cwd={cwd})" if cwd else ""
    print(f"$ {shlex.join(cmd)}{where}")
    result = subprocess.run(
        cmd,
        cwd=cwd,
        env=env,
        text=True,
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.PIPE if capture else None,
    )
    if check and result.returncode:
        if capture:
            sys.stderr.write(result.stdout or "")
            sys.stderr.write(result.stderr or "")
        raise SystemExit(result.returncode)
    return result.stdout.strip() if capture else ""


def push_env():
    env = os.environ.copy()
    env.pop("GH_TOKEN", None)
    return env


def parse_repo(value: str) -> tuple[str, str]:
    if "/" not in value:
        raise SystemExit(f"repo must be owner/name, got {value!r}")
    owner, name = value.split("/", 1)
    return owner, name


def gh_api_json(path: str):
    return json.loads(run(["gh", "api", path], capture=True))


def detect_pr_number(worktree: Path, upstream_repo: str) -> int:
    out = run(
        ["gh", "pr", "view", "--repo", upstream_repo, "--json", "number", "--jq", ".number"],
        cwd=worktree,
        capture=True,
        check=False,
    )
    if not out:
        raise SystemExit("Could not detect PR number. Pass --pr explicitly.")
    return int(out)


def ensure_clean_worktree(path: Path, allow_dirty: bool):
    status = run(["git", "status", "--porcelain"], cwd=path, capture=True)
    if status and not allow_dirty:
        raise SystemExit(
            "Source worktree has uncommitted changes. Commit/stash them or pass --allow-dirty."
        )


def remote_exists(repo_dir: Path, name: str) -> bool:
    result = subprocess.run(
        ["git", "remote", "get-url", name],
        cwd=repo_dir,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return result.returncode == 0


def branch_exists(repo_dir: Path, branch: str) -> bool:
    result = subprocess.run(
        ["git", "rev-parse", "--verify", f"refs/heads/{branch}"],
        cwd=repo_dir,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return result.returncode == 0


def remote_branch_exists(repo_dir: Path, branch: str) -> bool:
    result = subprocess.run(
        ["git", "ls-remote", "--exit-code", "--heads", "origin", branch],
        cwd=repo_dir,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return result.returncode == 0


def pick_branch(repo_dir: Path, requested: str | None, default: str) -> str:
    branch = requested or default
    if requested:
        return branch
    if branch_exists(repo_dir, branch) or remote_branch_exists(repo_dir, branch):
        stamp = datetime.now().strftime("%Y%m%d%H%M")
        branch = f"{default}-{stamp}"
    return branch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worktree", default=".", help="local upstream PR worktree")
    parser.add_argument("--pr", type=int, help="upstream PR number")
    parser.add_argument("--fork-repo", default="wasimysaid/unsloth")
    parser.add_argument("--upstream-repo", default="unslothai/unsloth")
    parser.add_argument("--base", default="main")
    parser.add_argument("--branch", help="staging branch name")
    parser.add_argument("--clone-dir", help="fork clone directory")
    parser.add_argument("--reuse", action="store_true", help="reuse an existing clean clone")
    parser.add_argument("--allow-dirty", action="store_true", help="allow dirty source worktree")
    parser.add_argument("--dry-run", action="store_true", help="show metadata and exit before mutation")
    args = parser.parse_args()

    worktree = Path(args.worktree).expanduser().resolve()
    if not worktree.exists():
        raise SystemExit(f"worktree does not exist: {worktree}")

    ensure_clean_worktree(worktree, args.allow_dirty)
    run(["git", "branch", "-vv"], cwd=worktree)
    run(["git", "remote", "-v"], cwd=worktree)

    pr_number = args.pr or detect_pr_number(worktree, args.upstream_repo)
    upstream_owner, upstream_name = parse_repo(args.upstream_repo)
    fork_owner, fork_name = parse_repo(args.fork_repo)

    pr = gh_api_json(f"repos/{upstream_owner}/{upstream_name}/pulls/{pr_number}")
    head_repo = pr["head"]["repo"]["full_name"]
    head_ref = pr["head"]["ref"]
    head_sha = pr["head"]["sha"]
    default_branch = f"pr-{pr_number}-ci"
    clone_dir = (
        Path(args.clone_dir).expanduser().resolve()
        if args.clone_dir
        else worktree.parent / f"{fork_name}-pr{pr_number}-staging-ci"
    )

    print(f"upstream PR: {args.upstream_repo}#{pr_number}")
    print(f"head: {head_repo}:{head_ref} @ {head_sha}")
    print(f"fork: {args.fork_repo}")
    print(f"clone: {clone_dir}")
    if args.dry_run:
        print("dry-run: stopping before clone, branch, push, or PR creation")
        return

    if clone_dir.exists():
        if not args.reuse:
            raise SystemExit(f"clone dir exists. Pass --reuse or choose --clone-dir: {clone_dir}")
        ensure_clean_worktree(clone_dir, allow_dirty=False)
    else:
        run(["gh", "repo", "clone", args.fork_repo, str(clone_dir)])

    if not remote_exists(clone_dir, "upstream"):
        run(["git", "remote", "add", "upstream", f"https://github.com/{args.upstream_repo}.git"], cwd=clone_dir)

    run(["git", "fetch", "origin", args.base], cwd=clone_dir)
    run(["git", "fetch", "upstream", args.base], cwd=clone_dir)

    counts = run(
        ["git", "rev-list", "--left-right", "--count", f"origin/{args.base}...upstream/{args.base}"],
        cwd=clone_dir,
        capture=True,
    )
    fork_unique, upstream_unique = [int(x) for x in counts.split()]
    if fork_unique:
        raise SystemExit(
            f"Stop: fork {args.base} has {fork_unique} commit(s) not in upstream {args.base}."
        )

    run(["git", "checkout", args.base], cwd=clone_dir)
    if upstream_unique:
        run(["git", "merge", "--ff-only", f"upstream/{args.base}"], cwd=clone_dir)
        run(["git", "push", "origin", args.base], cwd=clone_dir, env=push_env())

    branch = pick_branch(clone_dir, args.branch, default_branch)
    if branch_exists(clone_dir, branch):
        raise SystemExit(f"local branch exists: {branch}")
    run(["git", "checkout", "-b", branch], cwd=clone_dir)

    run(["git", "fetch", f"https://github.com/{head_repo}.git", head_ref], cwd=clone_dir)
    run(["git", "merge", "--no-edit", "FETCH_HEAD"], cwd=clone_dir)
    run(["git", "push", "-u", "origin", branch], cwd=clone_dir, env=push_env())

    title = f"PR #{pr_number} staging CI"
    body = (
        f"Staging-only CI validation for {args.upstream_repo}#{pr_number}.\n\n"
        "This PR exists only to run fork GitHub Actions checks and should be closed after validation."
    )
    pr_url = run(
        [
            "gh",
            "pr",
            "create",
            "-R",
            args.fork_repo,
            "--base",
            args.base,
            "--head",
            f"{fork_owner}:{branch}",
            "--title",
            title,
            "--body",
            body,
        ],
        cwd=clone_dir,
        capture=True,
    )
    print(pr_url)
    run(["gh", "run", "list", "-R", args.fork_repo, "-b", branch, "--limit", "10"], cwd=clone_dir)


if __name__ == "__main__":
    main()
