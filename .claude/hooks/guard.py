"""PreToolUse guard for Claude Code sessions in this repo.

Blocks (exit 2, message goes back to Claude):
  - edits to secret files (.env, .env.*; .env.example is allowed) and run output under runs/
  - force pushes and --no-verify commits
  - writing a forbidden word (the event rule: the public repo must not contain the company name) or something
    that looks like a live credential into any file
Anything unexpected in the payload is allowed through: this guard must never break a session.
"""
import json
import re
import sys
from pathlib import PurePath

# The event rule: no mention of the company in the public factory repo, in any form (case, spacing, separators).
FORBIDDEN_WORD = re.compile(r"c[\W_]*o[\W_]*d[\W_]*i[\W_]*t[\W_]*a[\W_]*s", re.I)
# Live-looking credentials: known token prefixes followed by a long body (same families the hand-in redactor strips).
SECRET = re.compile(r"\b(?:llm|ft|ghp|gho|ghs|ghu|github_pat|sk|xox[abp])[_-][A-Za-z0-9_\-]{20,}")


def blocked_path(path: str) -> str | None:
    p = PurePath(path.replace("\\", "/"))
    name = p.name
    if name == ".env" or (name.startswith(".env.") and name != ".env.example"):
        return f"{name} holds secrets and is never edited or committed; change .env.example instead"
    if "runs" in p.parts[:-1]:
        return "runs/ is generated run output; it is git-ignored and never edited by hand"
    return None


def blocked_content(path: str, text: str) -> str | None:
    """Reject text that must never reach the public repo. Hook code itself is exempt from the word check."""
    if not text:
        return None
    if SECRET.search(text):
        return "that text contains something that looks like a live token; use a placeholder like ft_xxx"
    if FORBIDDEN_WORD.search(text) and not path.replace("\\", "/").endswith(".claude/hooks/guard.py"):
        return "the company name must not appear anywhere in this public repo (event rule); remove it"
    return None


def blocked_command(cmd: str) -> str | None:
    if re.search(r"\bgit\s+push\b.*(--force\b|--force-with-lease\b|\s-f\b)", cmd):
        return "force pushes are not allowed (README: the factory never force-pushes)"
    if re.search(r"\bgit\s+commit\b.*--no-verify\b", cmd):
        return "do not skip commit hooks"
    return None


def main() -> int:
    try:
        payload = json.load(sys.stdin)
        tool = payload.get("tool_name", "")
        args = payload.get("tool_input") or {}
        if tool in ("Edit", "Write", "NotebookEdit"):
            path = args.get("file_path", "") or ""
            reason = blocked_path(path) or blocked_content(
                path, args.get("content") or args.get("new_string") or args.get("new_source") or "")
        elif tool in ("Bash", "PowerShell"):
            reason = blocked_command(args.get("command", "") or "")
        else:
            reason = None
    except Exception:
        return 0
    if reason:
        print(f"Blocked by .claude/hooks/guard.py: {reason}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
