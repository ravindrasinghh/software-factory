"""The Claude Code guard hook: secrets, the forbidden word, force pushes. Offline, no model."""
from __future__ import annotations

import importlib.util
from pathlib import Path

SPEC = importlib.util.spec_from_file_location("guard", Path(__file__).parent.parent / ".claude" / "hooks" / "guard.py")
guard = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(guard)

WORD = bytes([67, 111, 100, 105, 116, 97, 115]).decode()  # the forbidden word, never written out in the repo


def test_company_name_is_blocked_in_any_form() -> None:
    for text in (WORD, WORD.upper(), WORD.lower(), " ".join(WORD), "-".join(WORD), f"owner@{WORD.lower()}.com"):
        assert guard.blocked_content("README.md", f"made by {text}"), text


def test_ordinary_text_is_allowed() -> None:
    assert guard.blocked_content("README.md", "an audit of the code, a codec and a dictionary") is None


def test_live_looking_tokens_are_blocked_but_placeholders_pass() -> None:
    assert guard.blocked_content("notes.md", "FACTORY_FLOOR_TOKEN=ft_" + "a1b2c3d4e5f6a7b8c9d0e1f2")
    assert guard.blocked_content("notes.md", "Authorization: llm_" + "0123456789abcdef0123456789abcdef")
    assert guard.blocked_content(".env.example", "FACTORY_FLOOR_TOKEN=ft_xxx") is None
    assert guard.blocked_content(".env.example", "GITHUB_TOKEN=") is None


def test_force_push_and_no_verify_stay_blocked() -> None:
    assert guard.blocked_command("git push --force origin main")
    assert guard.blocked_command("git commit -m x --no-verify")
    assert guard.blocked_command("git push origin feature") is None


def test_env_files_stay_protected() -> None:
    assert guard.blocked_path(".env")
    assert guard.blocked_path(".env.example") is None
