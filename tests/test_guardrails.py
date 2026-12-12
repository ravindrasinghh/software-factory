"""The factory's own tests: guardrails, arbitration and the gate parser (no model calls)."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from orchestrator import gitops
from orchestrator.config import load_settings
from orchestrator.factory import Factory, count_items
from orchestrator.gate import parse_counts
from orchestrator.reporter import Run


def _sh(repo: Path, *args: str) -> None:
    subprocess.run(args, cwd=repo, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "repo"
    r.mkdir()
    _sh(r, "git", "init", "-q")
    (r / "src.py").write_text("x = 1\n")
    (r / "test_x.py").write_text("assert True  # wrong\n")
    _sh(r, "git", "add", "-A")
    _sh(r, "git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
    gitops.exclude_factory_dirs(r)
    (r / ".factory").mkdir()
    return r


@pytest.fixture
def factory(repo: Path, tmp_path: Path) -> Factory:
    run = Run.create(tmp_path, "t1", "demo feature", repo, "test-model")
    run.state.update(test_files=["test_x.py"], test_commit=gitops.git(repo, "rev-parse", "HEAD"),
                     test_hashes=gitops.hash_files(repo, ["test_x.py"]))
    return Factory(run, load_settings())


def test_readonly_guardrail_reverts_everything_outside_factory_dir(repo: Path) -> None:
    (repo / "src.py").write_text("hacked\n")
    (repo / "junk.txt").write_text("junk")
    (repo / ".factory" / "PLAN.md").write_text("plan")
    reverted = gitops.revert_outside_factory(repo)
    assert sorted(reverted) == ["junk.txt", "src.py"]
    assert (repo / "src.py").read_text() == "x = 1\n"
    assert not (repo / "junk.txt").exists()
    assert (repo / ".factory" / "PLAN.md").exists()


def test_changed_paths_keeps_first_character_of_first_entry(repo: Path) -> None:
    (repo / "src.py").write_text("changed\n")
    assert gitops.changed_paths(repo) == ["src.py"]


def test_test_lock_restores_tampered_tests(factory: Factory, repo: Path) -> None:
    (repo / "test_x.py").write_text("assert True  # weakened by coder\n")
    assert factory.enforce_test_lock() == ["test_x.py"]
    assert (repo / "test_x.py").read_text() == "assert True  # wrong\n"


def test_arbitration_commits_only_tests_and_preserves_coder_work(factory: Factory, repo: Path) -> None:
    (repo / "src.py").write_text("x = 2  # coder work in progress\n")

    def fake_qa(name: str, task: str, stage: str) -> None:
        (repo / "test_x.py").write_text("assert 1 == 1  # corrected by QA\n")
        (repo / "src.py").write_text("x = 999  # QA may not touch source\n")
        (repo / "new_src.py").write_text("y = 1\n")

    factory.agent = fake_qa  # type: ignore[method-assign]
    assert factory.arbitrate("DISPUTES.md", "verify") is True
    assert (repo / "src.py").read_text() == "x = 2  # coder work in progress\n"
    assert not (repo / "new_src.py").exists()
    assert gitops.git(repo, "show", "--name-only", "--format=", "HEAD") == "test_x.py"
    # the corrected test is the new locked version
    assert factory.enforce_test_lock() == []


def test_arbitration_without_test_changes_upholds(factory: Factory) -> None:
    factory.agent = lambda name, task, stage: None  # type: ignore[method-assign]
    assert factory.arbitrate("DISPUTES.md", "verify") is False


@pytest.mark.parametrize(("output", "expected"), [
    ("===== 3 failed, 990 passed, 1 error in 2.1s =====", {"passed": 990, "failed": 3, "errors": 1, "skipped": 0}),
    ("Tests:       2 failed, 40 passed, 42 total", {"passed": 40, "failed": 2, "errors": 0, "skipped": 0}),
    ("  323 passing (323ms)\n  2 failing", {"passed": 323, "failed": 2, "errors": 0, "skipped": 0}),
    ("Tests run: 12, Failures: 1, Errors: 0, Skipped: 2", {"passed": 9, "failed": 1, "errors": 0, "skipped": 2}),
    ("no summary here", None),
])
def test_parse_counts(output: str, expected: dict | None) -> None:
    assert parse_counts(output) == expected


def test_count_items_fallback() -> None:
    md = "## Acceptance criteria\n1. a\n2. b\n   - detail\n## Edge cases\n- AC-less\n"
    assert count_items(md, "Acceptance criteria") == 2
    assert count_items(md, "Edge cases") == 1


def test_gate_blocks_on_a_type_check_or_build_that_was_clean_at_baseline(tmp_path: Path) -> None:
    from orchestrator.gate import run_gate
    cfg = {"test_cmd": "echo '3 passed'", "typecheck_cmd": "exit 1", "build_cmd": "true"}
    clean_base = {"exit_code": 0, "typecheck_ok": True, "build_ok": True}
    broken = run_gate(cfg, tmp_path, 30, clean_base)
    assert broken.typecheck_ok is False and broken.build_ok is True and broken.gate_passed is False
    assert "TYPE CHECK / BUILD OUTPUT" in broken.failure_report()
    # Already broken before the factory started: pre-existing debt never blocks the feature.
    assert run_gate(cfg, tmp_path, 30, {"exit_code": 0, "typecheck_ok": False}).gate_passed is True
    # The baseline run itself records the state without blocking.
    assert run_gate(cfg, tmp_path, 30, None).gate_passed is True


def test_ui_rules_are_found_generically_and_written_for_agents(tmp_path: Path) -> None:
    from orchestrator.uirules import write_ui_rules
    pkg = tmp_path / "apps" / "web" / "node_modules" / "@acme" / "kit"
    (pkg / "agents" / "components").mkdir(parents=True)
    (pkg / "llms.txt").write_text("- Components cannot be restyled; never pass className.\n")
    (pkg / "agents" / "rules.md").write_text("# rules\n- Everything inside KitProvider.\n")
    (pkg / "agents" / "components" / "button.md").write_text("button docs")
    (tmp_path / "node_modules" / "plain").mkdir(parents=True)  # no llms.txt: ignored
    out = write_ui_rules(tmp_path)
    assert out is not None and out.name == "UI_RULES.md"
    text = out.read_text()
    assert "never pass className" in text and "KitProvider" in text and "Components with docs (1): button" in text
    assert write_ui_rules(tmp_path / "empty") is None
