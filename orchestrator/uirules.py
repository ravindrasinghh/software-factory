"""Find the company UI library's agent rules inside the target's installed packages and hand them to every agent.

UI libraries can ship agent-facing docs in the package (an `llms.txt` at the package root, often with an `agents/`
folder: `rules.md`, one file per component). After install, the factory copies the essentials into
`.factory/UI_RULES.md`, which opencode loads as instructions for every agent. Nothing is hardcoded: any package with
an `llms.txt` and an `agents/` folder qualifies.
"""
from __future__ import annotations

from pathlib import Path

MAX_CHARS = 40_000


def find_ui_packages(repo: Path) -> list[Path]:
    """Package dirs under node_modules (root or workspace apps) that ship llms.txt + agents/."""
    found: list[Path] = []
    roots = [repo / "node_modules"] + sorted(repo.glob("*/*/node_modules")) + sorted(repo.glob("*/node_modules"))
    for nm in roots:
        if not nm.is_dir():
            continue
        for llms in sorted(nm.glob("@*/*/llms.txt")) + sorted(nm.glob("*/llms.txt")):
            pkg = llms.parent.resolve()
            if (pkg / "agents").is_dir() and pkg not in found:
                found.append(pkg)
    return found


def write_ui_rules(repo: Path) -> Path | None:
    pkgs = find_ui_packages(repo)
    if not pkgs:
        return None
    parts = ["# UI component library rules (from the installed package)\n",
             "Follow these exactly for every screen. Before using a component, read its file in the package's "
             "`agents/components/<name>.md`. The full reference is `llms-full.txt` next to `llms.txt` (large: search it, "
             "do not read it whole).\n"]
    for pkg in pkgs:
        rel = pkg.relative_to(repo.resolve()) if pkg.is_relative_to(repo.resolve()) else pkg
        parts.append(f"\n## Package at `{rel}`\n")
        comps = sorted(p.stem for p in (pkg / "agents" / "components").glob("*.md")) \
            if (pkg / "agents" / "components").is_dir() else []
        if comps:
            parts.append(f"Components with docs ({len(comps)}): {', '.join(comps)}\n")
        for name in ("llms.txt", "agents/rules.md", "agents/setup.md"):
            f = pkg / name
            if f.is_file():
                parts.append(f"\n### {name}\n\n{f.read_text(errors='replace')}\n")
    text = "".join(parts)
    if len(text) > MAX_CHARS:
        text = text[:MAX_CHARS] + "\n\n[truncated: read the package files above for the rest]\n"
    out = repo / ".factory" / "UI_RULES.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text(text)
    return out
