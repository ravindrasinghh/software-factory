"""The factory workflow: prepare → explore → baseline → plan → test → code → verify → review → docs → deploy → publish.

Usage:
    python -m orchestrator.factory --repo PATH --feature "text"      # or --feature-file FILE
    python -m orchestrator.factory --resume RUN_ID                   # continue after a crash
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path
from typing import Any

from . import gitops
from .config import FACTORY_HOME, RUNS_DIR, SKILLS_PACK_DIR, TEMPLATE_DIR, Settings, load_settings
from .gate import GateResult, run_cmd, run_gate
from .reporter import STAGES, Run, StatusTicker
from .deploy import deploy_and_smoke, plan_deploy
from .floor import FactoryFloor, FloorTicker
from .handin import factory_md_section, update_factory_md, write_factory_logs
from .uirules import write_ui_rules
from .runner import run_agent
from .tickets import JiraAdapter, MultiReporter, TicketReporter, ticket_title


TEST_PATH = re.compile(r"(^|/)(tests?|spec|__tests__)/|test|spec|conftest|fixtures", re.I)
# What the docs agent may change: documentation files only, never code or tests.
DOC_PATH = re.compile(r"(^|/)(docs?|adr)/.*\.(md|mdx|rst|adoc|txt)$|(^|/)(README|CHANGELOG|HISTORY|CONTRIBUTING)[^/]*$|\.(md|mdx|rst|adoc)$", re.I)


class StageFailed(Exception):
    pass


class ModelsExhausted(Exception):
    """Every configured model refused (quota / rate limit). The run pauses; `--resume` continues the stage."""


class Factory:
    def __init__(self, run: Run, settings: Settings):
        self.run = run
        self.s = settings
        self.repo = Path(run.state["repo"])
        self.fdir = self.repo / ".factory"
        self.ticket: TicketReporter | MultiReporter | None = None  # optional trackers (GitHub issue, Jira), best-effort

    # ------------------------------------------------------------------ helpers
    def agent(self, name: str, task: str, stage: str):
        """Run an agent; on a quota/rate-limit refusal switch to the next fallback model, or pause the run."""
        exhausted = set(self.run.state.setdefault("exhausted_models", []))
        chain = [self.s.model_for(name)] + [m for m in self.s.fallback_models if m != self.s.model_for(name)]
        for model in chain:
            if model in exhausted:
                continue
            result = run_agent(self.run, self.s, name, task, self.repo, stage, model=model)
            if not result.quota_exhausted:
                return result
            exhausted.add(model)
            self.run.state["exhausted_models"] = sorted(exhausted)
            self.run.save()
            self.run.event("model_switch", stage=stage, agent=name,
                           message=f"{model} hit its quota/rate limit; trying the next fallback model")
        raise ModelsExhausted(f"all models hit their quota ({', '.join(sorted(exhausted))}); "
                              f"resume later with: make resume RUN={self.run.state['run_id']}")

    def guard_readonly(self, stage: str) -> None:
        reverted = gitops.revert_outside_factory(self.repo)
        if reverted:
            self.run.state["guardrail_reverts"] += len(reverted)
            self.run.save()
            self.run.event("guardrail", stage=stage, message=f"reverted changes by read-only agent: {reverted[:10]}")

    def gate(self, label: str) -> GateResult:
        result = run_gate(self.cfg, self.repo, self.s.gate_timeout, self.run.state.get("baseline"), self.s.lint_blocking)
        (self.run.dir / f"gate-{label}.log").write_text(result.output_tail + "\n\n--- LINT ---\n" + result.lint_tail
                                                       + "\n\n--- TYPE CHECK / BUILD ---\n" + result.checks_tail)
        self.run.event("gate", stage=label, message=(
            f"{'PASS' if result.gate_passed else 'FAIL'} exit={result.exit_code} passed={result.passed} "
            f"failed={result.failed} errors={result.errors} lint_ok={result.lint_ok} "
            f"typecheck_ok={result.typecheck_ok} build_ok={result.build_ok}"))
        return result

    def commit(self, message: str) -> str | None:
        sha = gitops.commit_all(self.repo, message)
        if sha:
            self.run.state["commits"].append({"sha": sha, "message": message})
            self.run.save()
            self.run.event("commit", message=f"{sha[:8]} {message}")
        return sha

    def push(self, why: str) -> None:
        """Push mode only: publish the current green state to the target branch. Failures are loud, not fatal."""
        target = self.run.state.get("target_branch")
        if not target:
            return
        try:
            sha = gitops.push(self.repo, target, gitops.github_token())
        except Exception as exc:  # noqa: BLE001 - keep working; the next push retries
            self.run.event("error", stage="push", message=f"push to {target} failed ({why}): {exc}")
            return
        self.run.state["pushed_to"] = target
        self.run.state["pushed_sha"] = sha
        self.run.save()
        self.run.event("push", message=f"{sha[:8]} pushed to origin/{target} ({why})")

    @property
    def cfg(self) -> dict:
        return self.run.state["config"]

    def feature_title(self) -> str:
        plan = self.fdir / "PLAN.md"
        if plan.exists():
            head = plan.read_text().lstrip().splitlines()[0] if plan.read_text().strip() else ""
            title = head.lstrip("#").strip()
            if head.startswith("# ") and 0 < len(title) <= 72 and not title.lower().startswith("summary"):
                return title[0].lower() + title[1:] if title[:2] != title[:2].upper() else title
        first = self.run.state["feature"].strip().splitlines()[0]
        return (first[:68] + "…") if len(first) > 70 else first

    def arbitrate(self, source: str, stage: str) -> bool:
        """QA (test-writer) settles a dispute about the locked tests, with PLAN.md as the source of truth.

        Only test files may change; any other file QA touches is put back exactly as it was (the coder's
        uncommitted work is preserved). Corrected tests are committed and re-locked. Returns True if tests changed.
        """
        before_paths = gitops.changed_paths(self.repo)
        before_hashes = gitops.hash_files(self.repo, before_paths)
        saved = {p: (self.repo / p).read_bytes() for p in before_paths
                 if not TEST_PATH.search(p) and (self.repo / p).is_file()}
        test_hashes_before = gitops.hash_files(self.repo, self.run.state["test_files"])

        self.run.event("arbitration", stage=stage, message=f"QA arbitrating dispute in {source}")
        self.agent("test-writer", f"ARBITRATION MODE. Read .factory/{source} and arbitrate every disputed test "
                   "against .factory/PLAN.md as your instructions say. Write .factory/ARBITRATION.md.", stage)

        after_paths = gitops.changed_paths(self.repo)
        after_hashes = gitops.hash_files(self.repo, after_paths)
        touched = [p for p in after_paths if after_hashes[p] != before_hashes.get(p)]
        touched += [p for p in before_paths if p not in after_paths]  # reverted to HEAD by QA
        not_tests = [p for p in touched if not TEST_PATH.search(p)]
        for p in not_tests:  # restore the pre-arbitration state of non-test files
            if p in saved:
                (self.repo / p).write_bytes(saved[p])
            elif (self.repo / p).is_file():
                (self.repo / p).unlink()
        if not_tests:
            self.run.state["guardrail_reverts"] += len(not_tests)
            self.run.event("guardrail", stage=stage, message=f"QA touched non-test files during arbitration, restored: {not_tests}")

        tests = [p for p in touched if TEST_PATH.search(p)]
        if not tests:
            self.run.event("arbitration", stage=stage, message="QA upheld the tests (no test changes)")
            self.run.save()
            return False
        sha = gitops.commit_paths(self.repo, tests, f"test: correct disputed tests for {self.feature_title()}")
        files = sorted(set(self.run.state["test_files"]) | set(tests))
        self.run.state.update(test_files=files, test_commit=sha or self.run.state["test_commit"],
                              test_hashes=gitops.hash_files(self.repo, files))
        if sha:
            self.run.state["commits"].append({"sha": sha, "message": f"test: correct disputed tests ({stage})"})
        self.run.save()
        changed = [p for p in tests if test_hashes_before.get(p) != self.run.state["test_hashes"].get(p)]
        self.run.event("arbitration", stage=stage, message=f"QA corrected tests: {changed or tests}")
        return True

    def enforce_test_lock(self) -> list[str]:
        locked = self.run.state["test_files"]
        if not locked:
            return []
        current = gitops.hash_files(self.repo, locked)
        tampered = [p for p in locked if current[p] != self.run.state["test_hashes"].get(p)]
        if tampered:
            gitops.restore_files(self.repo, self.run.state["test_commit"], tampered)
            self.run.state["guardrail_reverts"] += len(tampered)
            self.run.save()
            self.run.event("guardrail", stage="verify", message=f"locked tests were modified, restored: {tampered}")
        return tampered

    # ------------------------------------------------------------------ stages
    def st_prepare(self) -> str:
        repo = self.repo
        if not gitops.is_repo(repo):
            raise StageFailed(f"{repo} is not a git repository")
        dirty = gitops.tracked_changes(repo)
        if dirty:
            raise StageFailed(f"repository has uncommitted changes: {dirty[:5]}")
        gitops.exclude_factory_dirs(repo)

        # Install the harness config (agents, skills, permissions) into the target repo.
        target = repo / ".opencode"
        for sub in ("agents", "skills"):
            shutil.copytree(TEMPLATE_DIR / sub, target / sub, dirs_exist_ok=True)
        if not (target / "opencode.json").exists():
            shutil.copy2(TEMPLATE_DIR / "opencode.json", target / "opencode.json")
        self._configure_provider(target / "opencode.json")
        self._ensure_instructions(target / "opencode.json")
        self._harden_permissions(target / "opencode.json")
        # Drop-in company skills pack - each subfolder is a skill.
        pack = [p for p in SKILLS_PACK_DIR.iterdir() if p.is_dir()] if SKILLS_PACK_DIR.exists() else []
        for skill in pack:
            shutil.copytree(skill, target / "skills" / skill.name, dirs_exist_ok=True)

        self.fdir.mkdir(exist_ok=True)
        (self.fdir / "FEATURE.md").write_text("# Feature request\n\n" + self.run.state["feature"] + "\n")

        base = gitops.git(repo, "rev-parse", "HEAD")
        target = self.run.state.get("target_branch")
        if target:  # push mode: commit straight onto the target branch (main) and push after each green step
            branch = target
            if gitops.git(repo, "rev-parse", "--abbrev-ref", "HEAD") != target:
                gitops.git(repo, "checkout", "-q", target)
            base = gitops.git(repo, "rev-parse", "HEAD")
        else:
            slug = re.sub(r"[^a-z0-9]+", "-", self.feature_title().lower()).strip("-")[:40] or "feature"
            branch = f"factory/{slug}-{self.run.state['run_id'][-6:]}"
            gitops.git(repo, "checkout", "-q", "-b", branch)
        self.run.state.update(branch=branch, base_commit=base, last_green_commit=None)
        self.run.save()
        return f"branch {branch} from {base[:8]}; skills pack: {len(pack)}"

    def _configure_provider(self, path: Path) -> None:
        """If an event endpoint is configured, register it as the 'event' OpenAI-compatible provider."""
        if not (self.s.base_url and self.s.model_id):
            return
        conf = json.loads(path.read_text())
        conf.setdefault("providers", {})["event"] = {
            "name": "Event models",
            "env": ["FACTORY_API_KEY"],
            "package": "@opencode/ai/providers/openai-compatible",
            "settings": {"baseURL": self.s.base_url},
            "models": {self.s.model_id: {"name": self.s.model_id}},
        }
        path.write_text(json.dumps(conf, indent=2))

    def _ensure_instructions(self, path: Path) -> None:
        """An opencode.json left from an earlier run must still load every instruction file the template lists."""
        try:
            conf = json.loads(path.read_text())
            wanted = json.loads((TEMPLATE_DIR / "opencode.json").read_text()).get("instructions", [])
        except (OSError, json.JSONDecodeError):
            return
        have = conf.setdefault("instructions", [])
        have.extend(i for i in wanted if i not in have)
        path.write_text(json.dumps(conf, indent=2))

    def _harden_permissions(self, path: Path) -> None:
        """Agents must never inspect the factory itself (its code, runs and logs) - not even via the shell."""
        try:
            conf = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            self.run.event("warning", stage="prepare", message=f"could not harden {path} (not plain JSON)")
            return
        rules = conf.setdefault("permissions", [])
        for resource in (f"*{FACTORY_HOME}*", f"*{FACTORY_HOME.name}/orchestrator*", f"*{FACTORY_HOME.name}/runs*"):
            rule = {"action": "shell", "resource": resource, "effect": "deny"}
            if rule not in rules:
                rules.append(rule)
        path.write_text(json.dumps(conf, indent=2))

    def st_explore(self) -> str:
        res = self.agent("explorer", "Explore this repository and write .factory/CODEBASE_MAP.md, "
                         ".factory/RULES.md and .factory/config.json as your instructions say.", "explore")
        self.guard_readonly("explore")
        self._load_config()
        if not (self.fdir / "CODEBASE_MAP.md").exists():
            raise StageFailed("explorer did not write CODEBASE_MAP.md" + ("" if res.ok else f" (agent exit {res.exit_code})"))
        return f"language={self.cfg.get('language')} test_cmd={self.cfg['test_cmd']!r}"

    def _load_config(self) -> None:
        cfg: dict = {}
        path = self.fdir / "config.json"
        if path.exists():
            try:
                cfg = json.loads(path.read_text())
            except json.JSONDecodeError as exc:
                self.run.event("warning", stage="explore", message=f"config.json invalid: {exc}")
        cfg = {k: (v or "") if isinstance(v, str) or v is None else v for k, v in cfg.items()}
        if not cfg.get("test_cmd"):
            cfg.update({k: v for k, v in detect_commands(self.repo).items() if not cfg.get(k)})
        cfg.update(self.s.overrides)  # human-provided commands always win
        if not cfg.get("test_cmd"):
            raise StageFailed("no test command found; set FACTORY_TEST_CMD")
        self.run.state["config"] = cfg
        self.run.save()

    def st_baseline(self) -> str:
        if self.cfg.get("setup_cmd"):
            setup = run_cmd(self.cfg["setup_cmd"], self.repo, self.s.setup_timeout)
            (self.run.dir / "setup.log").write_text(setup.output)
            self.run.event("setup", stage="baseline", message=f"exit={setup.exit_code} in {setup.seconds}s")
        ui_rules = write_ui_rules(self.repo)  # after install: the UI library's agent rules, for every agent
        if ui_rules:
            self.run.event("setup", stage="baseline", message=f"UI library rules written to {ui_rules.name}")
        result = self.gate("baseline")
        if result.exit_code != 0 and not result.counts_found:
            # The test command could not even run: let the explorer repair the commands once.
            self.run.event("warning", stage="baseline", message="test command did not run; asking explorer to fix config")
            self.agent("explorer", "The test command in .factory/config.json does not run. Output:\n\n"
                       f"{result.output_tail[-4000:]}\n\nFix setup_cmd/test_cmd in .factory/config.json and verify "
                       "by running them.", "baseline")
            self.guard_readonly("baseline")
            self._load_config()
            if self.cfg.get("setup_cmd"):
                run_cmd(self.cfg["setup_cmd"], self.repo, self.s.setup_timeout)
            result = self.gate("baseline")
        self.run.state["baseline"] = result.to_dict()
        self.run.save()
        return f"exit={result.exit_code} passed={result.passed} failed={result.failed} errors={result.errors}"

    def st_plan(self) -> str:
        for attempt in range(2):
            self.agent("planner", "Plan the feature in .factory/FEATURE.md. Write .factory/PLAN.md as your "
                       "instructions say." + (" Your previous attempt did not produce .factory/PLAN.md." if attempt else ""),
                       "plan")
            self.guard_readonly("plan")
            plan = self.fdir / "PLAN.md"
            if plan.exists() and "Acceptance criteria" in plan.read_text():
                text = plan.read_text()
                acs, ecs = set(re.findall(r"AC\d+", text)), set(re.findall(r"EC\d+", text))
                n_ac = len(acs) or count_items(text, "Acceptance criteria")
                n_ec = len(ecs) or count_items(text, "Edge cases")
                return f"{n_ac} acceptance criteria, {n_ec} edge cases"
        raise StageFailed("planner did not produce a valid PLAN.md")

    def st_test(self) -> str:
        new_files: list[str] = []
        for attempt in range(2):
            self.agent("test-writer", "Write the tests for .factory/PLAN.md as your instructions say."
                       + (" Your previous attempt created no test files." if attempt else ""), "test")
            changed = gitops.changed_paths(self.repo)
            not_tests = [p for p in changed if not TEST_PATH.search(p)]
            if not_tests:  # QA may only add tests: undo anything else it touched
                gitops.discard_paths(self.repo, not_tests)
                self.run.state["guardrail_reverts"] += len(not_tests)
                self.run.event("guardrail", stage="test", message=f"test-writer changed non-test files, reverted: {not_tests}")
            new_files = [p for p in changed if TEST_PATH.search(p)]
            if new_files:
                break
        if not new_files:
            raise StageFailed("test-writer produced no test files")
        red = self.gate("red")
        self.run.state["red"] = red.to_dict()
        sha = self.commit(f"test: add tests for {self.feature_title()}")
        self.run.state.update(test_files=new_files, test_commit=sha,
                              test_hashes=gitops.hash_files(self.repo, new_files))
        self.run.save()
        return f"{len(new_files)} test files; red run: failed={red.failed} errors={red.errors} (expected)"

    def st_code(self) -> str:
        res = self.agent("coder", "Implement the feature described in .factory/PLAN.md so that the whole test "
                         "suite passes, following your instructions. Tests to satisfy are listed in .factory/TESTS.md "
                         f"and live in: {', '.join(self.run.state['test_files'])}.", "code")
        return f"coder finished ok={res.ok} in {res.seconds}s, {res.tool_calls} tool calls"

    def st_verify(self) -> str:
        notes = ""
        for attempt in range(self.s.max_fix_attempts + 1):
            tampered = self.enforce_test_lock()
            result = self.gate(f"verify-{attempt}")
            self.run.state["latest_gate"] = result.to_dict()
            self.run.save()
            if result.gate_passed and not tampered:
                sha = self.commit(f"feat: {self.feature_title()}")
                self.run.state["last_green_commit"] = sha or gitops.git(self.repo, "rev-parse", "HEAD")
                self.run.save()
                self.push("gate green")
                return f"green after {attempt} fix attempt(s): passed={result.passed}"
            if attempt == self.s.max_fix_attempts:
                break
            self.run.state["fix_attempts"] += 1
            self.run.save()
            notes = ""
            disputes = self.fdir / "DISPUTES.md"
            if disputes.exists() and disputes.read_text().strip():
                corrected = self.arbitrate("DISPUTES.md", "verify")
                disputes.rename(self.run.dir / f"DISPUTES-{attempt}.md")
                if corrected:
                    continue  # tests changed: re-run the gate before asking the coder for more
                notes = "QA reviewed your dispute and UPHELD the tests (see .factory/ARBITRATION.md). Satisfy them.\n\n"
            if tampered:
                notes += (f"WARNING: you modified locked test files {tampered}; they were restored. "
                          "Do not touch them again.\n\n")
            self.agent("coder", f"{notes}The quality gate failed (attempt {attempt + 1}/{self.s.max_fix_attempts}). "
                       "Load the fix-failing-tests skill and fix the root cause.\n\n" + result.failure_report(), "verify")
        # Out of attempts: keep the best effort, clearly labelled.
        self.commit(f"feat(wip): {self.feature_title()} - gate not green")
        raise StageFailed(f"gate still failing after {self.s.max_fix_attempts} fix attempts")

    def st_review(self) -> str:
        green = self.run.state.get("last_green_commit")
        (self.fdir / "DIFF.patch").write_text(gitops.diff_since(self.repo, self.run.state["base_commit"]))
        verdict = "NONE"
        for attempt in range(2):  # retry once if the reviewer times out or writes no verdict
            self.agent("reviewer", "Review the change in .factory/DIFF.patch and write .factory/REVIEW.md."
                       + (" Your previous attempt produced no verdict: be brief and write REVIEW.md now." if attempt else ""),
                       "review")
            self.guard_readonly("review")
            review = (self.fdir / "REVIEW.md").read_text() if (self.fdir / "REVIEW.md").exists() else ""
            verdict = ("APPROVE" if "VERDICT: APPROVE" in review
                       else "CHANGES_REQUESTED" if "CHANGES_REQUESTED" in review else "NONE")
            if verdict != "NONE":
                break
        self.run.state["review_verdict"] = verdict
        self.run.save()
        if verdict != "CHANGES_REQUESTED" or not green:
            return f"verdict={verdict}"

        # One review-fix round, protected by the gate; roll back to the last green commit if it breaks anything.
        corrected = False
        if re.search(r"TESTS_WRONG:\s*yes", review, re.I):
            corrected = self.arbitrate("REVIEW.md", "review")
        self.agent("coder", "The reviewer requested changes. Address every blocker/major finding in "
                   ".factory/REVIEW.md without touching the locked tests, then run the test suite."
                   + (" QA has corrected the disputed tests (see .factory/ARBITRATION.md); make the code satisfy "
                      "the corrected tests and PLAN.md." if corrected else ""), "review")
        tampered = self.enforce_test_lock()
        result = self.gate("review-fix")
        if result.gate_passed and not tampered:
            self.commit(f"refactor: address review findings for {self.feature_title()}")
            self.run.state["last_green_commit"] = gitops.git(self.repo, "rev-parse", "HEAD")
            self.run.state["latest_gate"] = result.to_dict()
            self.run.save()
            self.push("review fixes green")
            return "verdict=CHANGES_REQUESTED → fixed, gate green"
        gitops.reset_hard(self.repo, green)
        self.run.event("rollback", stage="review", message=f"review fix broke the gate; reset to {green[:8]}")
        return "verdict=CHANGES_REQUESTED → fix broke gate, rolled back to last green commit"

    def st_docs(self) -> str:
        """Docs agent: CHANGELOG entry, an ADR for the design decision, README/API docs. Documentation files only."""
        s = self.run.state
        if s["stages"]["verify"]["status"] != "done":
            return "skipped: gate not green, nothing to document"
        green = s.get("last_green_commit") or gitops.git(self.repo, "rev-parse", "HEAD")
        (self.fdir / "DIFF.patch").write_text(gitops.diff_since(self.repo, s["base_commit"]))
        self.agent("docs", "Document the change in .factory/DIFF.patch as your instructions say: CHANGELOG entry, "
                   "an ADR, and README/API docs if the public interface changed. Then write .factory/DOCS.md.", "docs")
        changed = gitops.changed_paths(self.repo)
        docs = [p for p in changed if DOC_PATH.search(p) and not TEST_PATH.search(p)]
        other = [p for p in changed if p not in docs]
        if other:  # docs agent may only touch documentation
            gitops.discard_paths(self.repo, other)
            s["guardrail_reverts"] += len(other)
            self.run.save()
            self.run.event("guardrail", stage="docs", message=f"docs agent touched non-doc files, reverted: {other[:10]}")
        if not docs:
            return "no documentation changes"
        sha = gitops.commit_paths(self.repo, docs, f"docs: document {self.feature_title()}")
        result = self.gate("docs")  # docs must never break the build (doctests, md lint in the test run)
        if not result.gate_passed:
            gitops.reset_hard(self.repo, green)
            self.run.event("rollback", stage="docs", message=f"docs broke the gate; reset to {green[:8]}")
            return "docs broke the gate → rolled back"
        if sha:
            s["commits"].append({"sha": sha, "message": f"docs: document {self.feature_title()}"})
            s["last_green_commit"] = sha
            s["docs_files"] = docs
            self.run.save()
            self.push("docs")
            self.run.event("commit", stage="docs", message=f"{sha[:8]} docs: {', '.join(docs[:5])}")
        return f"{len(docs)} doc file(s): {', '.join(docs[:4])}"

    def st_deploy(self) -> str:
        """Start the app on a free port, wait for health, run smoke checks, stop it. Libraries are skipped."""
        s = self.run.state
        if s["stages"]["verify"]["status"] != "done":
            s["deploy"] = {"ok": None, "reason": "skipped: gate not green"}
            self.run.save()
            return "skipped: gate not green"
        plan = plan_deploy(self.cfg, self.repo)
        if plan is None:
            s["deploy"] = {"ok": None, "reason": "not deployable (no start command: library or CLI)"}
            self.run.save()
            return "skipped: not deployable (no start command)"
        self.run.event("deploy", stage="deploy", message=f"build: {plan['build_cmd'] or '-'} · start: {plan['start_cmd']}")
        result = deploy_and_smoke(plan, self.repo, self.run.dir / "deploy.log")
        s["deploy"] = result
        self.run.save()
        for c in result["checks"]:
            self.run.event("smoke", stage="deploy", status="ok" if c["ok"] else "failed",
                           message=f"{c['method']} {c['path']} → {c['status']} (expect {c['expect']})")
        self.run.event("deploy", stage="deploy", status="ok" if result["ok"] else "failed",
                       message=f"{'PASS' if result['ok'] else 'FAIL'} {result['reason']} in {result.get('seconds')}s")
        return f"{'✓' if result['ok'] else '✕'} {result['reason']}"

    def definition_of_done(self) -> list[tuple[bool, str]]:
        """Definition of Done, each item computed from the run's real data (never from an LLM's claim)."""
        s = self.run.state
        base, red, last = s.get("baseline") or {}, s.get("red") or {}, s.get("latest_gate") or {}
        plan = (self.fdir / "PLAN.md").read_text() if (self.fdir / "PLAN.md").exists() else ""
        n_ac = len(set(re.findall(r"AC\d+", plan))) or count_items(plan, "Acceptance criteria")
        conv = re.compile(r"^(feat|fix|test|docs|refactor|chore|perf|build|ci|style)(\([\w-]+\))?!?: .+")
        commits = [c["message"] for c in s.get("commits", [])]
        return [
            (n_ac > 0, f"Requirements captured as acceptance criteria ({n_ac} ACs in PLAN.md)"),
            (bool(s.get("test_files")) and red.get("gate_passed") is False,
             f"Tests written first and failing before code (red gate: {red.get('failed', 0) + red.get('errors', 0)} failing)"),
            (bool(last.get("gate_passed")), f"Full test suite green ({last.get('passed', '?')} passed)"),
            (bool(last) and last.get("passed", 0) >= base.get("passed", 0),
             f"No regressions vs baseline ({base.get('passed', '?')} → {last.get('passed', '?')})"),
            (last.get("lint_ok") is not False,
             "Lint clean" + (" (no lint command configured)" if last.get("lint_ok") is None else "")),
            (not self._locked_tests_tampered(), "Locked tests untouched by the coder (hash-checked before every gate)"),
            (s.get("review_verdict") == "APPROVE", f"Code review approved (verdict: {s.get('review_verdict')})"),
            (bool(s.get("docs_files")), "Docs updated: " + (", ".join(s.get("docs_files", [])[:4]) or "none")),
            (bool(commits) and all(conv.match(m) for m in commits), "Conventional commit messages"),
            ((s.get("deploy") or {}).get("ok") is not False,
             "App boots and passes smoke checks: " + str((s.get("deploy") or {}).get("reason") or "not run")),
        ]

    def _locked_tests_tampered(self) -> bool:
        log = self.run.dir / "events.jsonl"
        return log.exists() and "locked tests were modified" in log.read_text()

    def st_publish(self) -> str:
        s = self.run.state
        (self.fdir / "DIFF.patch").write_text(gitops.diff_since(self.repo, s["base_commit"]))
        files = gitops.git(self.repo, "diff", "--stat", s["base_commit"], "--", ".",
                           ":(exclude).factory", ":(exclude).opencode", check=False)
        dod = self.definition_of_done()
        dod_md = "\n".join(f"- [{'x' if ok else ' '}] {text}" for ok, text in dod)
        s["definition_of_done"] = [{"ok": ok, "item": text} for ok, text in dod]
        self.run.save()
        report = (self.run.render_status("Factory report") + f"\n## Definition of Done\n{dod_md}\n"
                  + "\n## Files changed\n```\n" + files + "\n```\n")
        for name in ("PLAN.md", "TESTS.md", "REVIEW.md", "DOCS.md"):
            p = self.fdir / name
            if p.exists():
                report += f"\n---\n\n<details><summary>{name}</summary>\n\n{p.read_text()}\n</details>\n"
        (self.fdir / "REPORT.md").write_text(report)
        (self.run.dir / "REPORT.md").write_text(report)
        pr = (f"## {self.feature_title()}\n\n{s['feature']}\n\n### Result\n"
              f"- Tests: {s['latest_gate']['passed'] if s.get('latest_gate') else '?'} passed "
              f"(baseline {s['baseline']['passed'] if s.get('baseline') else '?'})\n"
              f"- Review verdict: {s.get('review_verdict')}\n- Fix attempts: {s['fix_attempts']}\n"
              f"- Tokens: {s['tokens']['input'] + s['tokens']['output']:,}, cost ${s['cost']:.4f}\n\n"
              f"### Definition of Done\n{dod_md}\n\n### Files\n```\n{files}\n```\n")
        (self.fdir / "PR.md").write_text(pr)
        # Hand-in: the trail (factory-logs/) and FACTORY.md are committed to the repo itself.
        self.run.state["max_fix_attempts"] = self.s.max_fix_attempts
        update_factory_md(self.repo, factory_md_section(self.run, self.repo, self.feature_title(), dod))
        write_factory_logs(self.run, self.repo)
        sha = gitops.commit_paths(self.repo, ["FACTORY.md", "factory-logs"],
                                  f"docs: factory logs and FACTORY.md for {self.feature_title()}")
        if sha:
            s["commits"].append({"sha": sha, "message": "docs: factory logs and FACTORY.md"})
            self.run.save()
        self.push("ship")
        done = sum(ok for ok, _ in dod)
        return f"REPORT.md + PR.md written (DoD {done}/{len(dod)}); {len(s['commits'])} commits on {s['branch']}"

    # ------------------------------------------------------------------ driver
    def execute(self) -> int:
        handlers = {name: getattr(self, f"st_{name}") for name in STAGES}
        ticker = StatusTicker(self.run, self.repo, self.s.status_interval_min, self.s.status_at)
        ticker.start()
        self.run.snapshot_status("start")
        if self.ticket:
            self.ticket.started()
        floor = FactoryFloor(self.s.floor_url, self.s.floor_token, self.run)
        floor_ticker = FloorTicker(floor, self.s.floor_interval)
        if floor.enabled:
            self.run.state["floor_status"] = "working"
            floor.pipeline()
            floor_ticker.start()
        exit_code = 0
        try:
            for name in STAGES:
                if self.run.state["stages"][name]["status"] == "done":
                    continue  # checkpoint: resume skips finished stages
                self.run.stage_start(name)
                floor.stage_change()
                try:
                    summary = handlers[name]()
                    self.run.stage_end(name, "done", summary)
                    if self.ticket:
                        self.ticket.stage(name, "done", summary)
                except ModelsExhausted as exc:
                    self.run.stage_end(name, "pending", f"paused: {exc}")
                    self.run.state["state"] = "paused"
                    self.run.event("paused", stage=name, message=str(exc))
                    self.run.state["floor_status"] = "blocked"
                    self.run.state["now"] = f"paused: {exc}"[:200]
                    floor.stage_change()
                    if self.ticket:
                        self.ticket.stage(name, "paused", str(exc))
                    break
                except StageFailed as exc:
                    self.run.stage_end(name, "failed", str(exc))
                    if self.ticket:
                        self.ticket.stage(name, "failed", str(exc))
                    if name == "verify":  # still review/publish the best effort
                        continue
                    raise
            if self.run.state["state"] != "paused":
                self.run.state["state"] = "succeeded" if self.run.state["stages"]["verify"]["status"] == "done" else "incomplete"
        except Exception as exc:  # noqa: BLE001 - top-level: record and report every failure
            self.run.state["state"] = "failed"
            self.run.event("error", message=f"{type(exc).__name__}: {exc}")
            (self.run.dir / "error.log").write_text(traceback.format_exc())
            exit_code = 1
        finally:
            self.run.state["finished_at"] = datetime.now().isoformat(timespec="seconds")
            self.run.save()
            ticker.stop()
            floor_ticker.stop()
            self.run.write_status_md(self.repo)
            self.run.snapshot_status("final")
            self._report_floor_end(floor)
            if self.ticket:
                self.ticket.finished()
        if self.run.state["state"] == "paused":
            exit_code = exit_code or 3
        elif self.run.state["state"] != "succeeded":
            exit_code = exit_code or 2
        print(f"\nRun {self.run.state['run_id']} finished: {self.run.state['state']}  →  {self.run.dir / 'STATUS.md'}")
        return exit_code


    def _report_floor_end(self, floor: FactoryFloor) -> None:
        """Paused runs stay 'blocked' (they resume); every finished run sends the compulsory done."""
        s = self.run.state
        if not floor.enabled:
            return
        if s["state"] == "paused":
            floor.heartbeat()
            return
        gate = s.get("latest_gate") or {}
        passed, failed = int(gate.get("passed", 0)), int(gate.get("failed", 0)) + int(gate.get("errors", 0))
        dod = s.get("definition_of_done") or []
        msg = (f"{self.feature_title()}: {s['state']}, tests {passed}/{passed + failed} passing"
               + (f", DoD {sum(d['ok'] for d in dod)}/{len(dod)}" if dod else "")
               + (f", pushed to {s['pushed_to']}" if s.get("pushed_to") else ""))
        self.run.state["floor_status"] = "done"
        s["now"] = msg[:200]
        floor.done(msg)


def count_items(markdown: str, heading: str) -> int:
    """Count top-level list items under a '## heading' section (fallback when ids are missing)."""
    match = re.search(rf"^##\s+{re.escape(heading)}\s*$(.*?)(?=^##\s|\Z)", markdown, re.M | re.S | re.I)
    if not match:
        return 0
    return len(re.findall(r"^(?:\d+\.|[-*])\s+", match.group(1), re.M))


def detect_commands(repo: Path) -> dict[str, str]:
    """Fallback when the explorer did not produce a usable config."""
    if (repo / "pyproject.toml").exists() or (repo / "setup.py").exists() or (repo / "requirements.txt").exists():
        setup = "uv venv -q --allow-existing && "
        setup += "uv pip install -q -r requirements.txt" if (repo / "requirements.txt").exists() else "uv pip install -q -e ."
        return {"language": "python", "setup_cmd": setup + " pytest", "test_cmd": "uv run --no-sync pytest -q"}
    if (repo / "package.json").exists():
        return {"language": "javascript", "setup_cmd": "npm ci || npm install", "test_cmd": "CI=true npm test"}
    if (repo / "pom.xml").exists():
        return {"language": "java", "setup_cmd": "", "test_cmd": "mvn -q -B test"}
    if (repo / "gradlew").exists():
        return {"language": "java", "setup_cmd": "", "test_cmd": "./gradlew test --no-daemon"}
    if (repo / "go.mod").exists():
        return {"language": "go", "setup_cmd": "", "test_cmd": "go test ./..."}
    return {}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Autonomous software factory")
    ap.add_argument("--repo", type=Path)
    ap.add_argument("--feature")
    ap.add_argument("--feature-file", type=Path)
    ap.add_argument("--run-id")
    ap.add_argument("--resume", metavar="RUN_ID")
    ap.add_argument("--ticket", metavar="KEY", help="build a Jira ticket (feature = its title + description)")
    ap.add_argument("--github", metavar="OWNER/REPO",
                    help="clone this (private) GitHub repo, work on FACTORY_TARGET_BRANCH (default main) and push")
    ap.add_argument("--issue", metavar="N", help="with --github: build GitHub issue N (feature = its title + body)")
    ap.add_argument("--create-issue", action="store_true", help="with --github: open a GitHub issue to track this run")
    ap.add_argument("--create-jira", action="store_true", help="open a Jira ticket (JIRA_* settings) to track this run")
    args = ap.parse_args(argv)
    settings = load_settings()
    RUNS_DIR.mkdir(exist_ok=True)

    target_branch, repo_url = None, None
    if args.github and not args.resume:
        import os  # local: only the CLI needs the workdir settings
        target_branch = os.environ.get("FACTORY_TARGET_BRANCH", "").strip() or "main"
        repo_url = gitops.github_url(args.github)
        workdir = Path(os.environ.get("FACTORY_WORKDIR", "").strip() or Path.home() / "factory-work").expanduser()
        # Neutral folder name: models "fix" unusual repo names in absolute paths and then miss every file.
        import hashlib
        dest = workdir / hashlib.sha1(repo_url.encode()).hexdigest()[:8] / "app"
        # One clone, one run at a time: a second request for the same repo queues until the first one finishes,
        # then starts from the updated main (which already holds the first run's pushed work).
        from .github_issues import _busy
        waited = 0
        while _busy(args.github):
            if waited % 300 == 0:
                print(f"another run on {args.github} is in progress; queued (waited {waited}s)", flush=True)
            time.sleep(15)
            waited += 15
        print(f"cloning {repo_url} ({target_branch}) into {dest}", flush=True)
        gitops.clone_or_update(repo_url, dest, target_branch, gitops.github_token())
        args.repo = dest
    adapter: Any = None
    if args.issue:
        if not args.github:
            ap.error("--issue needs --github OWNER/REPO")
        from .github_issues import GitHubIssuesAdapter
        adapter = GitHubIssuesAdapter.from_env(args.github)
        issue = adapter.get(args.issue)
        args.feature, args.ticket = issue.as_feature(), issue.key
        issue_url = issue.url
    elif args.ticket:
        adapter = JiraAdapter.from_env()
        if adapter is None:
            ap.error("--ticket needs JIRA_BASE_URL, JIRA_EMAIL, JIRA_API_TOKEN, JIRA_PROJECT in .env")
        args.feature = adapter.get(args.ticket).as_feature()

    if args.resume:
        run = Run.load(RUNS_DIR, args.resume)
        run.state["state"] = "running"
        run.state["finished_at"] = None
        run.state["exhausted_models"] = []  # quotas may have reset since the pause
        run.event("resume", message=f"resuming at stage {run.state['current_stage']}")
    else:
        if not args.repo or not (args.feature or args.feature_file):
            ap.error("--repo and --feature/--feature-file are required (or --resume RUN_ID)")
        feature = args.feature or args.feature_file.read_text()
        run_id = args.run_id or datetime.now().strftime("%Y%m%d-%H%M%S")
        run = Run.create(RUNS_DIR, run_id, feature.strip(), args.repo.resolve(), settings.model)
        if target_branch:
            run.state.update(target_branch=target_branch, repo_url=repo_url.removesuffix(".git"))
            run.save()
        if args.ticket and adapter:
            url = issue_url if args.issue else f"{adapter.base}/browse/{args.ticket}"
            run.state["ticket"] = {"system": adapter.system, "key": args.ticket, "url": url}
            if args.issue:
                run.state["ticket"]["repo"] = args.github
            run.save()
        created = _create_trackers(run, args)
        if created:
            run.state.setdefault("tickets", []).extend(created)
            run.state.setdefault("ticket", created[0])
            run.save()
    factory = Factory(run, settings)
    ticket = run.state.get("ticket")
    trackers = run.state.get("tickets") or ([ticket] if ticket else [])
    reporters = [r for t in trackers if (r := _reporter_for(t, run, adapter if t is ticket else None))]
    if reporters:
        factory.ticket = MultiReporter(reporters)
    return factory.execute()


def _create_trackers(run: Run, args: argparse.Namespace) -> list[dict]:
    """Open a GitHub issue and/or a Jira ticket for a prompt-started run. Best-effort: a tracker error never stops it."""
    out: list[dict] = []
    title, body = ticket_title(run.state["feature"]), run.state["feature"]
    note = "\n\n---\nOpened by the software factory for run " + run.state["run_id"] + "; it reports progress here."
    if args.create_issue and args.github:
        try:
            from .github_issues import GitHubIssuesAdapter
            t = GitHubIssuesAdapter.from_env(args.github).create(title, body + note)
            out.append({"system": "github", "key": t.key, "url": t.url, "repo": args.github})
            run.event("ticket", message=f"opened GitHub issue {t.key} {t.url}")
        except Exception as exc:  # noqa: BLE001
            run.event("warning", message=f"could not open a GitHub issue: {exc}")
    if args.create_jira:
        try:
            jira = JiraAdapter.from_env()
            if jira is None:
                raise RuntimeError("JIRA_BASE_URL, JIRA_EMAIL, JIRA_API_TOKEN and JIRA_PROJECT are not all set")
            t = jira.create(title, body + note)
            out.append({"system": "jira", "key": t.key, "url": t.url})
            run.event("ticket", message=f"opened Jira ticket {t.key} {t.url}")
        except Exception as exc:  # noqa: BLE001
            run.event("warning", message=f"could not open a Jira ticket: {exc}")
    return out


def _reporter_for(t: dict, run: Run, adapter: Any = None) -> TicketReporter | None:
    try:
        if adapter is None:
            if t.get("system") == "github":
                from .github_issues import GitHubIssuesAdapter
                adapter = GitHubIssuesAdapter.from_env(t["repo"])
            else:
                adapter = JiraAdapter.from_env()
        return TicketReporter(adapter, t["key"], run) if adapter is not None else None
    except Exception as exc:  # noqa: BLE001
        run.event("warning", message=f"tracker {t.get('key')}: {exc}")
        return None


if __name__ == "__main__":
    sys.exit(main())
