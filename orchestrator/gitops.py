"""Git helpers: branches, commits, guardrail reverts, test-file locking."""
from __future__ import annotations

import hashlib
import base64
import os
import re
import subprocess
from pathlib import Path

FACTORY_DIRS = (".factory/", ".opencode/")
# Dependency/cache dirs: ignored so guardrail cleanups never delete installed environments
# and they never end up in feature commits.
ENV_DIRS = (".venv/", "venv/", "node_modules/", "__pycache__/", "*.pyc", ".pytest_cache/", ".mypy_cache/",
            ".ruff_cache/", ".tox/", ".nox/", ".gradle/", ".coverage", "coverage/", ".eggs/", "*.egg-info/")


def git(repo: Path, *args: str, check: bool = True, strip: bool = True) -> str:
    proc = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True)
    if check and proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout.strip() if strip else proc.stdout


def is_repo(repo: Path) -> bool:
    return subprocess.run(["git", "rev-parse", "--git-dir"], cwd=repo, capture_output=True).returncode == 0


def tracked_changes(repo: Path) -> list[str]:
    out = git(repo, "status", "--porcelain", "--untracked-files=no", strip=False)
    return [line[3:] for line in out.splitlines() if line.strip()]


def exclude_factory_dirs(repo: Path) -> None:
    """Keep factory working files out of the product's commits without touching its .gitignore."""
    exclude = Path(git(repo, "rev-parse", "--git-path", "info/exclude"))
    if not exclude.is_absolute():
        exclude = repo / exclude
    exclude.parent.mkdir(parents=True, exist_ok=True)
    current = exclude.read_text() if exclude.exists() else ""
    missing = [d for d in FACTORY_DIRS + ENV_DIRS if d not in current.split()]
    if missing:
        exclude.write_text(current.rstrip("\n") + "\n# software factory\n" + "\n".join(missing) + "\n")


def changed_paths(repo: Path) -> list[str]:
    """Modified, added, deleted and untracked (non-ignored) paths relative to HEAD, excluding factory dirs."""
    out = git(repo, "status", "--porcelain", "--untracked-files=all", strip=False)
    paths = []
    for line in out.splitlines():
        path = line[3:].split(" -> ")[-1].strip().strip('"')
        if not path.startswith(FACTORY_DIRS):
            paths.append(path)
    return paths


def revert_outside_factory(repo: Path) -> list[str]:
    """Guardrail for read-only agents: undo every change outside .factory/ (they may bypass edit rules via shell)."""
    changed = changed_paths(repo)
    if changed:
        git(repo, "checkout", "--", ".", check=False)
        git(repo, "clean", "-fdq", check=False)  # untracked, non-ignored only; .factory/ is excluded
    return changed


def discard_paths(repo: Path, paths: list[str]) -> None:
    """Undo changes to specific paths: restore tracked files, delete untracked ones."""
    tracked = set(git(repo, "ls-files", "--", *paths, check=False).splitlines()) if paths else set()
    for p in paths:
        if p in tracked:
            git(repo, "checkout", "--", p, check=False)
        else:
            target = repo / p
            if target.is_file():
                target.unlink()


def commit_all(repo: Path, message: str) -> str | None:
    git(repo, "add", "-A")
    if not git(repo, "diff", "--cached", "--name-only"):
        return None
    git(repo, *identity_args(), "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def commit_paths(repo: Path, paths: list[str], message: str) -> str | None:
    """Commit only the given paths, leaving other working-tree changes uncommitted."""
    git(repo, "add", "-A", "--", *paths)
    if not git(repo, "diff", "--cached", "--name-only"):
        return None
    git(repo, *identity_args(),
        "commit", "-q", "-m", message, "--", *paths)
    return git(repo, "rev-parse", "HEAD")


def hash_files(repo: Path, paths: list[str]) -> dict[str, str]:
    hashes = {}
    for p in paths:
        f = repo / p
        hashes[p] = hashlib.sha256(f.read_bytes()).hexdigest() if f.exists() else "<deleted>"
    return hashes


def restore_files(repo: Path, commit: str, paths: list[str]) -> None:
    git(repo, "checkout", commit, "--", *paths)


def diff_since(repo: Path, base: str) -> str:
    return git(repo, "diff", base, "--", ".", ":(exclude).factory", ":(exclude).opencode", check=False)


def reset_hard(repo: Path, commit: str) -> None:
    git(repo, "reset", "--hard", "-q", commit)
    git(repo, "clean", "-fdq", check=False)


# ---------------------------------------------------------------- identity, clone, push
def identity_args() -> list[str]:
    """The factory's own git identity: only the factory commits, under its own name."""
    name = os.environ.get("FACTORY_GIT_NAME", "").strip() or "Software Factory"
    email = os.environ.get("FACTORY_GIT_EMAIL", "").strip() or "software-factory@users.noreply.github.com"
    return ["-c", f"user.name={name}", "-c", f"user.email={email}"]


def github_token() -> str:
    """GITHUB_TOKEN from the environment, else the GitHub CLI's login token. Never logged."""
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        return token
    try:
        out = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=10)
        return out.stdout.strip() if out.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def auth_args(token: str) -> list[str]:
    """Per-command auth header for github.com: the token never lands in a URL or .git/config."""
    if not token:
        return []
    basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
    return ["-c", f"http.https://github.com/.extraheader=AUTHORIZATION: basic {basic}"]


def github_url(repo: str) -> str:
    """'owner/repo' or a github URL -> clean https clone URL (no credentials in it)."""
    repo = repo.strip().removesuffix(".git")
    if repo.startswith(("https://", "http://", "file://", "/")):
        return repo if repo.startswith(("file://", "/")) else repo + ".git"
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
        raise ValueError(f"not a GitHub repository: {repo!r} (use owner/repo or a URL)")
    return f"https://github.com/{repo}.git"


def clone_or_update(url: str, dest: Path, branch: str, token: str) -> None:
    """Clone (full history, so pushing works) or bring an existing clone to the remote branch tip."""
    if (dest / ".git").exists():
        git(dest, *auth_args(token), "fetch", "-q", "origin")
        git(dest, "checkout", "-q", branch)
        git(dest, "reset", "-q", "--hard", f"origin/{branch}")
        git(dest, "clean", "-fdq")
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    out = subprocess.run(["git", *auth_args(token), "clone", "-q", "--branch", branch, url, str(dest)],
                         capture_output=True, text=True, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    if out.returncode != 0:  # stderr never contains the token (it is only in a -c header)
        raise RuntimeError(f"git clone failed: {out.stderr.strip()[:400]}")


def push(repo: Path, branch: str, token: str) -> str:
    """Push HEAD to origin/<branch>; on a non-fast-forward, rebase once and retry. Never forces."""
    def attempt() -> subprocess.CompletedProcess[str]:
        return subprocess.run(["git", *auth_args(token), "push", "-q", "origin", f"HEAD:{branch}"], cwd=repo,
                              capture_output=True, text=True, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    out = attempt()
    if out.returncode != 0:
        git(repo, *auth_args(token), *identity_args(), "pull", "-q", "--rebase", "origin", branch, check=False)
        out = attempt()
    if out.returncode != 0:
        raise RuntimeError(f"git push failed: {out.stderr.strip()[:400]}")
    return git(repo, "rev-parse", "HEAD")
