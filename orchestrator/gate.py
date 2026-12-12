"""Deterministic quality gate: runs tests/lint and decides pass/fail. No LLM involved."""
from __future__ import annotations

import re
import subprocess
import time
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass
class CmdResult:
    exit_code: int
    output: str
    seconds: float


def run_cmd(cmd: str, cwd: Path, timeout: int) -> CmdResult:
    t0 = time.time()
    try:
        proc = subprocess.run(
            cmd, cwd=cwd, shell=True, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout,
        )
        out = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
        code = proc.returncode
    except subprocess.TimeoutExpired as exc:
        out = f"TIMEOUT after {timeout}s\n{exc.stdout or ''}{exc.stderr or ''}"
        code = 124
    return CmdResult(code, out, round(time.time() - t0, 1))


_SUMMARY_WORDS = re.compile(r"(\d+)\s+(passed|failed|errors?|skipped|xfailed|xpassed)", re.I)
_MOCHA = re.compile(r"^\s*(\d+)\s+(passing|failing|pending)\b", re.M)
_MAVEN = re.compile(r"Tests run:\s*(\d+),\s*Failures:\s*(\d+),\s*Errors:\s*(\d+)(?:,\s*Skipped:\s*(\d+))?")


def parse_counts(output: str) -> dict[str, int] | None:
    """Best-effort test counts for pytest / jest / vitest / mocha / maven / gradle style output."""
    mocha = {w: int(n) for n, w in _MOCHA.findall(output)}
    if "passing" in mocha or "failing" in mocha:
        return {"passed": mocha.get("passing", 0), "failed": mocha.get("failing", 0), "errors": 0,
                "skipped": mocha.get("pending", 0)}
    maven = _MAVEN.findall(output)
    if maven:
        run_, fail, err, skip = maven[-1]
        total, fail, err, skip = int(run_), int(fail), int(err), int(skip or 0)
        return {"passed": total - fail - err - skip, "failed": fail, "errors": err, "skipped": skip}
    for line in reversed(output.splitlines()):
        matches = _SUMMARY_WORDS.findall(line)
        if matches and any(w.lower() in ("passed", "failed") for _, w in matches):
            counts = {"passed": 0, "failed": 0, "errors": 0, "skipped": 0}
            for num, word in matches:
                word = word.lower()
                key = "errors" if word.startswith("error") else ("skipped" if word in ("skipped", "xfailed") else word)
                if key == "xpassed":
                    key = "passed"
                counts[key] = counts.get(key, 0) + int(num)
            return counts
    return None


@dataclass
class GateResult:
    exit_code: int
    passed: int
    failed: int
    errors: int
    skipped: int
    counts_found: bool
    lint_ok: bool | None
    gate_passed: bool
    seconds: float
    output_tail: str
    lint_tail: str
    typecheck_ok: bool | None = None  # None = no type-check command
    build_ok: bool | None = None      # None = no build command
    checks_tail: str = ""

    def to_dict(self) -> dict:
        d = asdict(self)
        for k in ("output_tail", "lint_tail", "checks_tail"):
            d.pop(k)
        return d

    def failure_report(self, limit: int = 6000) -> str:
        parts = []
        if not self.gate_passed:
            parts.append(f"TEST COMMAND exit={self.exit_code} passed={self.passed} failed={self.failed} errors={self.errors}")
            parts.append(self.output_tail[-limit:])
        if self.lint_ok is False:
            parts.append("LINT OUTPUT:")
            parts.append(self.lint_tail[-2000:])
        if self.typecheck_ok is False or self.build_ok is False:
            parts.append("TYPE CHECK / BUILD OUTPUT:")
            parts.append(self.checks_tail[-4000:])
        return "\n".join(parts)


def run_gate(cfg: dict, repo: Path, timeout: int, baseline: dict | None = None, lint_blocking: bool = False) -> GateResult:
    test = run_cmd(cfg["test_cmd"], repo, timeout)
    counts = parse_counts(test.output)
    c = counts or {"passed": 0, "failed": 0, "errors": 0, "skipped": 0}

    lint_ok, lint_tail = None, ""
    if cfg.get("lint_cmd"):
        lint = run_cmd(cfg["lint_cmd"], repo, timeout)
        lint_ok, lint_tail = lint.exit_code == 0, lint.output[-4000:]

    # Type check and build: they block when they were clean at baseline (or there is no baseline yet).
    checks: dict[str, bool | None] = {"typecheck_cmd": None, "build_cmd": None}
    checks_tail = ""
    for key in checks:
        if cfg.get(key):
            res = run_cmd(cfg[key], repo, timeout)
            checks[key] = res.exit_code == 0
            if res.exit_code != 0:
                checks_tail += f"$ {cfg[key]}  (exit {res.exit_code})\n{res.output[-3000:]}\n"
    base_ok = {"typecheck_cmd": (baseline or {}).get("typecheck_ok"), "build_cmd": (baseline or {}).get("build_ok")}
    checks_block = any(checks[k] is False and baseline is not None and base_ok[k] is not False for k in checks)

    if test.exit_code == 0:
        tests_ok = True
    elif baseline and baseline.get("exit_code", 0) != 0 and counts and baseline.get("counts_found"):
        # The suite was already red before we started: accept if we did not add failures and added passing tests.
        tests_ok = (c["failed"] + c["errors"]) <= (baseline["failed"] + baseline["errors"]) and c["passed"] > baseline["passed"]
    else:
        tests_ok = False

    # Lint blocks only when asked to AND it was clean at baseline (never block on pre-existing lint debt).
    lint_blocks = lint_blocking and lint_ok is False and bool(baseline) and baseline.get("lint_ok") is True
    return GateResult(
        exit_code=test.exit_code, passed=c["passed"], failed=c["failed"], errors=c["errors"], skipped=c["skipped"],
        counts_found=counts is not None, lint_ok=lint_ok, gate_passed=tests_ok and not lint_blocks and not checks_block,
        seconds=test.seconds, output_tail=test.output[-12000:], lint_tail=lint_tail,
        typecheck_ok=checks["typecheck_cmd"], build_ok=checks["build_cmd"], checks_tail=checks_tail,
    )
