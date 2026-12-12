"""Clone + push to main with the factory's own identity (local bare remote), factory-logs/ and FACTORY.md."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from orchestrator import gitops
from orchestrator.handin import factory_md_section, redact, update_factory_md, write_factory_logs
from orchestrator.reporter import Run

FAKE_LLM = "llm_" + "0" * 40  # obviously fake, matches the token shape only
FAKE_FLOOR = "ft_" + "a" * 48
FAKE_GH = "ghp_" + "b" * 36


def _sh(cwd: Path, *args: str) -> str:
    return subprocess.run(args, cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def remote(tmp_path: Path) -> Path:
    seed = tmp_path / "seed"
    seed.mkdir()
    _sh(seed, "git", "init", "-q", "-b", "main")
    (seed / "app.txt").write_text("v1\n")
    _sh(seed, "git", "add", "-A")
    _sh(seed, "git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
    bare = tmp_path / "remote.git"
    _sh(tmp_path, "git", "clone", "-q", "--bare", str(seed), str(bare))
    return bare


def test_clone_commit_push_uses_factory_identity(remote: Path, tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("FACTORY_GIT_NAME", "Bedrock Factory")
    monkeypatch.setenv("FACTORY_GIT_EMAIL", "factory@example.test")
    work = tmp_path / "work"
    gitops.clone_or_update(f"file://{remote}", work, "main", "")
    (work / "app.txt").write_text("v2\n")
    gitops.commit_all(work, "feat: v2")
    sha = gitops.push(work, "main", "")
    assert _sh(remote, "git", "rev-parse", "main") == sha
    assert _sh(remote, "git", "log", "-1", "--format=%an <%ae> %s", "main") == "Bedrock Factory <factory@example.test> feat: v2"


def test_push_rebases_once_on_a_concurrent_commit(remote: Path, tmp_path: Path) -> None:
    a, b = tmp_path / "a", tmp_path / "b"
    gitops.clone_or_update(f"file://{remote}", a, "main", "")
    gitops.clone_or_update(f"file://{remote}", b, "main", "")
    (b / "other.txt").write_text("x\n")
    gitops.commit_all(b, "feat: other")
    gitops.push(b, "main", "")
    (a / "mine.txt").write_text("y\n")
    gitops.commit_all(a, "feat: mine")
    gitops.push(a, "main", "")  # non-fast-forward -> rebase -> push
    assert _sh(remote, "git", "log", "--format=%s", "main").splitlines()[:2] == ["feat: mine", "feat: other"]


def test_clone_or_update_resets_an_existing_clone(remote: Path, tmp_path: Path) -> None:
    work = tmp_path / "w"
    gitops.clone_or_update(f"file://{remote}", work, "main", "")
    (work / "junk.txt").write_text("left over")
    gitops.clone_or_update(f"file://{remote}", work, "main", "")
    assert not (work / "junk.txt").exists()


def test_token_goes_in_a_header_never_in_the_url() -> None:
    args = gitops.auth_args(FAKE_GH)
    assert args[0] == "-c" and args[1].startswith("http.https://github.com/.extraheader=AUTHORIZATION: basic ")
    assert FAKE_GH not in args[1]
    assert gitops.github_url("acme/shop") == "https://github.com/acme/shop.git"
    with pytest.raises(ValueError):
        gitops.github_url("not a repo")


def test_factory_logs_are_redacted_and_factory_md_appends(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / ".factory").mkdir(parents=True)
    (repo / ".factory" / "PLAN.md").write_text("# Add x\n## Assumptions\n- A1: pagination size 20\n## Design\nroutes\n")
    run = Run.create(tmp_path / "runs", "r1", "f", repo, "event/m")
    (run.dir / "agents" / "01-plan-planner.prompt.txt").write_text(f"use key {FAKE_LLM} please")
    run.event("tool", stage="code", agent="coder", detail=f"curl -H 'Authorization: Bearer {FAKE_FLOOR}' x")
    dest = write_factory_logs(run, repo)
    text = (dest / "agents" / "01-plan-planner.prompt.txt").read_text() + (dest / "events.jsonl").read_text()
    assert FAKE_LLM not in text and FAKE_FLOOR not in text and "[REDACTED]" in text
    update_factory_md(repo, factory_md_section(run, repo, "add x", [(True, "Full test suite green")]))
    update_factory_md(repo, factory_md_section(run, repo, "add y", []))
    md = (repo / "FACTORY.md").read_text()
    assert md.startswith("# FACTORY.md") and md.count("## How the factory works") == 1
    assert "## Run r1: add x" in md and "## Run r1: add y" in md
    assert "pagination size 20" in md and "[x] Full test suite green" in md
    assert redact("plain text stays") == "plain text stays"
