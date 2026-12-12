"""Quota / rate-limit handling: fallback models, then pause (never burn fix attempts on a refusing model)."""
from __future__ import annotations

from pathlib import Path

import pytest

from orchestrator import factory as factory_mod
from orchestrator.config import load_settings
from orchestrator.factory import Factory, ModelsExhausted
from orchestrator.reporter import STAGES, Run
from orchestrator.runner import AgentResult, is_quota_error

FREE_LIMIT = {"type": "error", "error": {"type": "provider.free-limit", "message": "Free usage limit reached.", "status": 429}}


def _result(model: str, quota: bool) -> AgentResult:
    return AgentResult(agent="coder", ok=not quota, timed_out=False, exit_code=0, seconds=1.0, text="",
                       tool_calls=0, model=model, quota_exhausted=quota)


@pytest.fixture
def fac(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Factory:
    monkeypatch.setenv("FACTORY_MODEL", "m/primary")
    monkeypatch.setenv("FACTORY_FALLBACK_MODELS", "m/backup, m/last")
    monkeypatch.delenv("FACTORY_MODEL_CODER", raising=False)
    run = Run.create(tmp_path, "q1", "f", tmp_path, "m/primary")
    return Factory(run, load_settings())


@pytest.mark.parametrize("ev,expected", [
    (FREE_LIMIT, True),
    ({"type": "error", "error": {"status": 429}}, True),
    ({"type": "error", "error": {"message": "Rate limit exceeded, retry later"}}, True),
    ({"type": "error", "error": {"message": "tool failed: file not found"}}, False),
])
def test_is_quota_error(ev: dict, expected: bool) -> None:
    assert is_quota_error(ev) is expected


def test_switches_to_fallback_and_remembers_exhausted_model(fac: Factory, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    def fake(run, s, agent, task, repo, stage, model=None):
        calls.append(model)
        return _result(model, quota=(model == "m/primary"))

    monkeypatch.setattr(factory_mod, "run_agent", fake)
    assert fac.agent("coder", "t", "code").model == "m/backup"
    assert fac.agent("coder", "t", "verify").model == "m/backup"  # primary is not retried in this run
    assert calls == ["m/primary", "m/backup", "m/backup"]
    assert fac.run.state["exhausted_models"] == ["m/primary"]


def test_all_models_exhausted_raises(fac: Factory, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(factory_mod, "run_agent", lambda *a, model=None: _result(model, quota=True))
    with pytest.raises(ModelsExhausted, match="make resume RUN=q1"):
        fac.agent("coder", "t", "code")


def test_execute_pauses_instead_of_failing(fac: Factory, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in STAGES[:5]:
        fac.run.state["stages"][name]["status"] = "done"

    def code_stage() -> str:
        raise ModelsExhausted("all models hit their quota")

    monkeypatch.setattr(fac, "st_code", code_stage)
    monkeypatch.setattr(fac, "st_verify", lambda: pytest.fail("must not continue after a pause"))
    assert fac.execute() == 3
    s = fac.run.state
    assert s["state"] == "paused" and s["stages"]["code"]["status"] == "pending"
    assert s["stages"]["verify"]["status"] == "pending"
