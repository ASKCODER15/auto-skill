"""Self-Learning Experience Distiller (AutoSkill + CoEvoSkills, 2026).

Stores concise user corrections/lessons in `~/.auto-skill/lessons.jsonl` and
distills them into proposed SKILL.md rule additions + CoEvoSkills-style
surrogate pass/fail verification checklists.

Human-in-the-loop: NEVER silently overwrites an installed SKILL.md.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

DEFAULT_STATE_DIR = Path.home() / ".auto-skill"
LESSONS_FILE = DEFAULT_STATE_DIR / "lessons.jsonl"


def _ensure_lessons_file(path: Path | None = None) -> Path:
    target = path or LESSONS_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


def record_lesson(
    lesson: str,
    *,
    domain: str = "general",
    skill_slug: str = "",
    kind: str = "correction",
    lessons_path: Path | None = None,
) -> dict[str, Any]:
    """Append a structured experience lesson to lessons.jsonl."""
    clean = " ".join((lesson or "").strip().split())
    if not clean:
        raise ValueError("Lesson text cannot be empty.")
    entry = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "kind": kind,
        "domain": (domain or "general").strip().lower(),
        "skill_slug": (skill_slug or "").strip().lower(),
        "lesson": clean,
    }
    target = _ensure_lessons_file(lessons_path)
    with target.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def load_lessons(*, lessons_path: Path | None = None) -> list[dict[str, Any]]:
    target = lessons_path or LESSONS_FILE
    if not target.is_file():
        return []
    out: list[dict[str, Any]] = []
    for line in target.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            if isinstance(obj, dict) and obj.get("lesson"):
                out.append(obj)
        except json.JSONDecodeError:
            continue
    return out


def distill_proposals(
    *,
    domain: str | None = None,
    lessons_path: Path | None = None,
) -> dict[str, Any]:
    """Group captured lessons into proposed SKILL.md rules + surrogate verifier checks."""
    lessons = load_lessons(lessons_path=lessons_path)
    if domain:
        dom = domain.strip().lower()
        lessons = [l for l in lessons if str(l.get("domain", "")).lower() == dom]

    grouped: dict[str, list[dict[str, Any]]] = {}
    for entry in lessons:
        key = str(entry.get("skill_slug") or f"domain:{entry.get('domain', 'general')}")
        grouped.setdefault(key, []).append(entry)

    proposals: list[dict[str, Any]] = []
    for target, items in sorted(grouped.items()):
        seen_text: set[str] = set()
        rules: list[str] = []
        checks: list[str] = []
        for it in items:
            txt = str(it.get("lesson", "")).strip()
            norm = txt.lower()
            if not txt or norm in seen_text:
                continue
            seen_text.add(norm)
            rules.append(f"- {txt}")
            checks.append(f"- [ ] Verify: {txt}")
        proposals.append({
            "target": target,
            "lesson_count": len(rules),
            "proposed_rules_md": "\n".join(rules),
            "surrogate_checks_md": "\n".join(checks),
        })

    return {
        "total_lessons": len(lessons),
        "group_count": len(proposals),
        "proposals": proposals,
    }
