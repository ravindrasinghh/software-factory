"""Docs stage guardrails and the Definition of Done (no model calls: the agent is faked)."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from orchestrator import gitops
from orchestrator.config import load_settings
from orchestrator.factory import DOC_PATH, Factory
from orchestrator.gate import GateResult
from orchestrator.reporter import STAGES, Run


def _sh(repo: Path, *args: str) -> None:
    subprocess.run(args, cwd=repo, check=True, capture_output=True)


def _gate(passed: bool, n: int = 10) -> GateResult:
    return GateResult(exit_code=0 if passed else 1, passed=n, failed=0 if passed else 1, errors=0, skipped=0,
                      counts_found=True, lint_ok=None, gate_passed=passed, seconds=0.1, output_tail="", lint_tail="")


@pytest.fixture
def factory(tmp_path: Path) -> Factory:
    r = tmp_path / "repo"
    r.mkdir()
    _sh(r, "git", "init", "-q")
    (r / "src.py").write_text("x = 1\n")
    (r / "test_x.py").write_text("assert True\n")
    (r / "README.md").write_text("# demo\n")
    _sh(r, "git", "add", "-A")
    _sh(r, "git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
    gitops.exclude_factory_dirs(r)
    (r / ".factory").mkdir()
    (r / ".factory" / "PLAN.md").write_text("# Add demo\n## Acceptance criteria\n- AC1: a\n- AC2: b\n")
    head = gitops.git(r, "rev-parse", "HEAD")
    run = Run.create(tmp_path, "t1", "demo feature", r, "test-model")
    run.state.update(base_commit=head, last_green_commit=head, test_files=["test_x.py"])
    run.state["stages"]["verify"]["status"] = "done"
    return Factory(run, load_settings())


@pytest.mark.parametrize("path,ok", [
    ("README.md", True), ("CHANGELOG.md", True), ("docs/adr/0001-x.md", True), ("docs/guide.rst", True),
    ("src/app.py", False), ("package.json", False), ("docs/conf.py", False), ("Makefile", False),
])
def test_doc_path_allowlist(path: str, ok: bool) -> None:
    assert bool(DOC_PATH.search(path)) is ok


def test_docs_stage_commits_docs_and_reverts_code(factory: Factory, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = factory.repo

    def fake_docs(name: str, task: str, stage: str) -> None:
        assert name == "docs" and stage == "docs"
        (repo / "CHANGELOG.md").write_text("## [Unreleased]\n### Added\n- demo\n")
        (repo / "docs" / "adr").mkdir(parents=True)
        (repo / "docs" / "adr" / "0001-demo.md").write_text("# 1. Demo\n")
        (repo / "src.py").write_text("x = 2  # docs agent must not change code\n")
        (repo / "test_x.py").write_text("assert False  # nor tests\n")

    monkeypatch.setattr(factory, "agent", fake_docs)
    monkeypatch.setattr(factory, "gate", lambda label: _gate(True))
    summary = factory.st_docs()

    assert "2 doc file(s)" in summary
    assert (repo / "src.py").read_text() == "x = 1\n"
    assert (repo / "test_x.py").read_text() == "assert True\n"
    assert sorted(factory.run.state["docs_files"]) == ["CHANGELOG.md", "docs/adr/0001-demo.md"]
    assert factory.run.state["guardrail_reverts"] == 2
    assert gitops.git(repo, "log", "-1", "--format=%s").startswith("docs: ")
    assert gitops.changed_paths(repo) == []


def test_docs_stage_rolls_back_if_docs_break_the_gate(factory: Factory, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = factory.repo
    green = factory.run.state["last_green_commit"]
    monkeypatch.setattr(factory, "agent", lambda *a: (repo / "README.md").write_text("# broken doctest\n"))
    monkeypatch.setattr(factory, "gate", lambda label: _gate(False))
    assert "rolled back" in factory.st_docs()
    assert gitops.git(repo, "rev-parse", "HEAD") == green
    assert (repo / "README.md").read_text() == "# demo\n"


def test_docs_stage_skipped_when_gate_not_green(factory: Factory, monkeypatch: pytest.MonkeyPatch) -> None:
    factory.run.state["stages"]["verify"]["status"] = "failed"
    monkeypatch.setattr(factory, "agent", lambda *a: pytest.fail("docs agent must not run"))
    assert factory.st_docs().startswith("skipped")


def test_definition_of_done_is_computed_from_run_data(factory: Factory) -> None:
    s = factory.run.state
    s.update(baseline=_gate(True, 10).to_dict(), red=_gate(False, 10).to_dict(), latest_gate=_gate(True, 12).to_dict(),
             review_verdict="APPROVE", docs_files=["CHANGELOG.md"],
             commits=[{"sha": "a", "message": "test: add demo tests"}, {"sha": "b", "message": "feat: add demo"}])
    dod = dict((text.split(" (")[0], ok) for ok, text in factory.definition_of_done())
    assert all(dod.values()), dod
    s["review_verdict"] = "CHANGES_REQUESTED"
    s["commits"].append({"sha": "c", "message": "wip stuff"})
    failed = [text for ok, text in factory.definition_of_done() if not ok]
    assert any("review" in t.lower() for t in failed) and any("Conventional" in t for t in failed)


def test_resume_adds_stages_missing_from_old_runs(tmp_path: Path) -> None:
    run = Run.create(tmp_path, "old", "f", tmp_path, "m")
    del run.state["stages"]["docs"]
    run.save()
    assert list(Run.load(tmp_path, "old").state["stages"]) == STAGES
