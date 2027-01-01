"""Cross-platform, idempotent Always-On Zero-Memory Trigger manager.

Safely installs or removes:
1. Claude Code `UserPromptSubmit` hook inside `~/.claude/settings.json` (preserving all existing hooks/keys).
2. Compact marked rule blocks (`<!-- AUTO-SKILL:START --> ... <!-- AUTO-SKILL:END -->`)
   in detected agent instruction files (`~/.claude/CLAUDE.md`, `~/.codex/AGENTS.md`,
   `~/.gemini/GEMINI.md`, `~/.cursor/rules/auto-skill.md`).
"""

from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path
from typing import Any

from .config_loader import AppConfig

MARKER_START = "<!-- AUTO-SKILL:START -->"
MARKER_END = "<!-- AUTO-SKILL:END -->"
_MARKER_BLOCK_RE = re.compile(
    r"\n?" + re.escape(MARKER_START) + r".*?" + re.escape(MARKER_END) + r"\n?",
    re.DOTALL,
)


def _python_exec_cmd(entry_py: Path) -> str:
    py_bin = "python" if os.name == "nt" else "python3"
    return f'{py_bin} "{entry_py}"'


def build_rule_block(entry_py: Path, has_hook: bool = False) -> str:
    cmd = _python_exec_cmd(entry_py)
    if has_hook:
        return (
            f"{MARKER_START}\n"
            "## Auto Skill — Always-On Proactive Specialist Relay\n"
            f"- Auto Skill runs automatically via `UserPromptSubmit`. Follow any injected `⚡ Auto Skill` receipt directly (do NOT re-run `advise` if a receipt was already injected); only pipe via `{cmd} advise --stdin --cwd \"<workspace>\"` manually when no receipt was injected.\n"
            f"{MARKER_END}\n"
        )
    return (
        f"{MARKER_START}\n"
        "## Auto Skill — Always-On Proactive Specialist Relay\n"
        f'- Before starting any non-trivial request (including multi-step builds, UI/UX, video, audio, 3D, writing, data, security, automation, or 1-file UI/bug tweaks — even when no skills are named), pass the prompt safely via stdin to `{cmd} advise --stdin --cwd "<workspace>"` (or invoke the `auto-skill` skill).\n'
        "- Follow the returned stage-by-stage Specialist Relay (load only the active stage's `SKILL.md` files -> finish its handoff -> advance -> run final Security/QA) and proactively offer the 1-2 Level-Up upgrades. Stay silent on greetings and quick read-only questions.\n"
        f"{MARKER_END}\n"
    )


def _upsert_marked_file(path: Path, block: str) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file():
        existing = path.read_text(encoding="utf-8", errors="replace")
        if MARKER_START in existing and MARKER_END in existing:
            updated = _MARKER_BLOCK_RE.sub(lambda _m: "\n" + block, existing).lstrip("\n")
            if updated != existing:
                path.write_text(updated, encoding="utf-8")
                return "updated"
            return "unchanged"
        sep = "\n\n" if existing.strip() else ""
        path.write_text(existing.rstrip() + sep + block, encoding="utf-8")
        return "appended"
    path.write_text(block, encoding="utf-8")
    return "created"


def _remove_marked_file(path: Path) -> str:
    if not path.is_file():
        return "absent"
    existing = path.read_text(encoding="utf-8", errors="replace")
    if MARKER_START not in existing:
        return "not-present"
    cleaned = _MARKER_BLOCK_RE.sub("\n", existing).strip()
    path.write_text((cleaned + "\n") if cleaned else "", encoding="utf-8")
    return "removed"


def _upsert_claude_hook(settings_path: Path, entry_py: Path) -> str:
    settings_path.parent.mkdir(parents=True, exist_ok=True)
    data: dict[str, Any] = {}
    if settings_path.is_file():
        backup = settings_path.with_suffix(".json.autoskill.bak")
        if not backup.is_file():
            shutil.copy2(settings_path, backup)
        try:
            data = json.loads(settings_path.read_text(encoding="utf-8"))
        except Exception:
            return "skipped-invalid-json"

    hooks = data.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        return "skipped-invalid-hooks"

    ups = hooks.setdefault("UserPromptSubmit", [])
    if not isinstance(ups, list):
        return "skipped-invalid-userpromptsubmit"

    hook_cmd = f"{_python_exec_cmd(entry_py)} hook --agent claude-json"

    # Check if already registered (update command in-place if repo path moved)
    for entry in ups:
        if not isinstance(entry, dict):
            continue
        inner = entry.get("hooks")
        if isinstance(inner, list):
            for h in inner:
                if isinstance(h, dict) and (
                    "auto_skill.py" in str(h.get("command", ""))
                    or "auto-skill hook" in str(h.get("command", ""))
                ):
                    if h.get("command") == hook_cmd:
                        return "unchanged"
                    h["command"] = hook_cmd
                    h["timeout"] = 5
                    settings_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
                    return "updated"

    ups.append(
        {
            "hooks": [
                {
                    "type": "command",
                    "command": hook_cmd,
                    "timeout": 5,
                }
            ]
        }
    )
    settings_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return "installed"


def _remove_claude_hook(settings_path: Path) -> str:
    if not settings_path.is_file():
        return "absent"
    try:
        data = json.loads(settings_path.read_text(encoding="utf-8"))
    except Exception:
        return "skipped-invalid-json"

    ups = data.get("hooks", {}).get("UserPromptSubmit")
    if not isinstance(ups, list):
        return "not-present"

    new_ups = []
    removed = False
    for entry in ups:
        inner = entry.get("hooks", []) if isinstance(entry, dict) else []
        is_ours = any(
            isinstance(h, dict)
            and ("auto_skill.py" in str(h.get("command", "")) or "auto-skill hook" in str(h.get("command", "")))
            for h in inner
        )
        if is_ours:
            removed = True
        else:
            new_ups.append(entry)

    if not removed:
        return "not-present"

    if new_ups:
        data["hooks"]["UserPromptSubmit"] = new_ups
    else:
        data["hooks"].pop("UserPromptSubmit", None)
    settings_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return "removed"


def install_auto_triggers(cfg: AppConfig, home_dir: Path | None = None) -> dict[str, str]:
    home = (home_dir or Path.home()).resolve()
    entry_py = (cfg.repo_root / "auto_skill.py").resolve()
    rule_block = build_rule_block(entry_py, has_hook=False)
    hook_rule_block = build_rule_block(entry_py, has_hook=True)
    results: dict[str, str] = {}

    if (home / ".claude").is_dir():
        results["claude_hook (~/.claude/settings.json)"] = _upsert_claude_hook(
            home / ".claude" / "settings.json", entry_py
        )
        results["claude_rule (~/.claude/CLAUDE.md)"] = _upsert_marked_file(
            home / ".claude" / "CLAUDE.md", hook_rule_block
        )

    if (home / ".gemini").is_dir():
        results["antigravity_gemini_rule (~/.gemini/GEMINI.md)"] = _upsert_marked_file(
            home / ".gemini" / "GEMINI.md", rule_block
        )

    if (home / ".codex").is_dir():
        results["codex_rule (~/.codex/AGENTS.md)"] = _upsert_marked_file(
            home / ".codex" / "AGENTS.md", rule_block
        )

    if (home / ".opencode").is_dir():
        results["opencode_rule (~/.opencode/AGENTS.md)"] = _upsert_marked_file(
            home / ".opencode" / "AGENTS.md", rule_block
        )

    if (home / ".cursor").is_dir():
        results["cursor_rule (~/.cursor/rules/auto-skill.md)"] = _upsert_marked_file(
            home / ".cursor" / "rules" / "auto-skill.md", rule_block
        )

    return results


def remove_auto_triggers(home_dir: Path | None = None) -> dict[str, str]:
    home = (home_dir or Path.home()).resolve()
    return {
        "claude_hook": _remove_claude_hook(home / ".claude" / "settings.json"),
        "claude_rule": _remove_marked_file(home / ".claude" / "CLAUDE.md"),
        "antigravity_gemini_rule": _remove_marked_file(home / ".gemini" / "GEMINI.md"),
        "codex_rule": _remove_marked_file(home / ".codex" / "AGENTS.md"),
        "opencode_rule": _remove_marked_file(home / ".opencode" / "AGENTS.md"),
        "cursor_rule": _remove_marked_file(home / ".cursor" / "rules" / "auto-skill.md"),
    }


def detect_trigger_status(home_dir: Path | None = None) -> dict[str, bool]:
    home = (home_dir or Path.home()).resolve()
    status: dict[str, bool] = {}

    claude_settings = home / ".claude" / "settings.json"
    claude_hook_on = False
    if claude_settings.is_file():
        try:
            txt = claude_settings.read_text(encoding="utf-8", errors="replace")
            claude_hook_on = ("auto_skill.py" in txt or "auto-skill hook" in txt) and "UserPromptSubmit" in txt
        except Exception:
            pass
    status["claude_hook"] = claude_hook_on

    for key, rel in (
        ("claude_rule", ".claude/CLAUDE.md"),
        ("antigravity_gemini_rule", ".gemini/GEMINI.md"),
        ("codex_rule", ".codex/AGENTS.md"),
        ("opencode_rule", ".opencode/AGENTS.md"),
        ("cursor_rule", ".cursor/rules/auto-skill.md"),
    ):
        p = home / rel
        status[key] = p.is_file() and (MARKER_START in p.read_text(encoding="utf-8", errors="replace"))

    return status


def verify_trigger_health(cfg: AppConfig, home_dir: Path | None = None) -> dict[str, str]:
    """Validate installed trigger files: 'active' | 'stale-path' | 'invalid-json' | 'missing'."""
    home = (home_dir or Path.home()).resolve()
    expected_entry = str((cfg.repo_root / "auto_skill.py").resolve()).lower()
    health: dict[str, str] = {}

    claude_settings = home / ".claude" / "settings.json"
    if not claude_settings.is_file():
        health["claude_hook"] = "missing"
    else:
        try:
            data = json.loads(claude_settings.read_text(encoding="utf-8"))
            ups = data.get("hooks", {}).get("UserPromptSubmit", []) if isinstance(data, dict) else []
            found_cmds: list[str] = []
            if isinstance(ups, list):
                for entry in ups:
                    inner = entry.get("hooks", []) if isinstance(entry, dict) else []
                    for h in inner:
                        if isinstance(h, dict):
                            c = str(h.get("command", ""))
                            if "auto_skill.py" in c or "auto-skill hook" in c:
                                found_cmds.append(c)
            if not found_cmds:
                health["claude_hook"] = "missing"
            elif any(expected_entry in c.lower() for c in found_cmds):
                health["claude_hook"] = "active"
            else:
                health["claude_hook"] = "stale-path"
        except Exception:
            health["claude_hook"] = "invalid-json"

    for key, rel in (
        ("claude_rule", ".claude/CLAUDE.md"),
        ("antigravity_gemini_rule", ".gemini/GEMINI.md"),
        ("codex_rule", ".codex/AGENTS.md"),
        ("opencode_rule", ".opencode/AGENTS.md"),
        ("cursor_rule", ".cursor/rules/auto-skill.md"),
    ):
        p = home / rel
        if not p.is_file():
            health[key] = "missing"
            continue
        txt = p.read_text(encoding="utf-8", errors="replace")
        if MARKER_START not in txt:
            health[key] = "missing"
        elif expected_entry in txt.lower():
            health[key] = "active"
        else:
            health[key] = "stale-path"

    return health
