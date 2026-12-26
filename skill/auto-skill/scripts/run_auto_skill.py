#!/usr/bin/env python3
"""Zero-restart self-locating bridge for the portable auto-skill package.

Resolves the Auto Skill engine repository whether invoked via symlink, junction,
copied skill folder (via ~/.auto-skill/engine_root.txt), or AUTO_SKILL_REPO env var.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


def _locate_engine_root() -> Path:
    # 1. Explicit environment override
    env_repo = os.environ.get("AUTO_SKILL_REPO")
    if env_repo:
        p = Path(env_repo).expanduser().resolve()
        if (p / "auto_skill.py").is_file():
            return p

    # 2. Relative walk from resolved script target (works for symlinks & NTFS junctions)
    here = Path(__file__).resolve()
    for anc in (here.parent.parent.parent, here.parent.parent.parent.parent):
        if (anc / "auto_skill.py").is_file():
            return anc

    # 3. Pointer file written by install.ps1 / install.sh (works for copied folders)
    home_state = Path(os.environ.get("AUTO_SKILL_HOME", str(Path.home() / ".auto-skill"))).expanduser()
    ptr = home_state / "engine_root.txt"
    if ptr.is_file():
        recorded = Path(ptr.read_text(encoding="utf-8").strip()).expanduser()
        if (recorded / "auto_skill.py").is_file():
            return recorded.resolve()

    raise FileNotFoundError(
        "Could not locate Auto Skill engine root. Re-run installers/install.ps1 (Windows) or installers/install.sh (macOS/Linux)."
    )


def main() -> int:
    root = _locate_engine_root()
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    from engine.cli import main as cli_main

    return cli_main()


if __name__ == "__main__":
    raise SystemExit(main())
