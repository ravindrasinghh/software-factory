"""PreToolUse guard for Claude Code sessions in this repo.

Blocks (exit 2, message goes back to Claude):
  - edits to secret files (.env, .env.*; .env.example is allowed) and run output under runs/
  - force pushes and --no-verify commits
Anything unexpected in the payload is allowed through: this guard must never break a session.
"""
import json
import re
import sys
from pathlib import PurePath


def blocked_path(path: str) -> str | None:
    p = PurePath(path.replace("\\", "/"))
    name = p.name
    if name == ".env" or (name.startswith(".env.") and name != ".env.example"):
        return f"{name} holds secrets and is never edited or committed; change .env.example instead"
    if "runs" in p.parts[:-1]:
        return "runs/ is generated run output; it is git-ignored and never edited by hand"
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
            reason = blocked_path(args.get("file_path", "") or "")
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
