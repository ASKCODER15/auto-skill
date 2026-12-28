"""Skill Lifecycle Governance & Report Card (SkillOS + Skillsvote, 2026).

Read-only audit that inspects installed canonical skills for:
1. Near-duplicate pairs (merge candidates — Jaccard similarity >= 0.72)
2. Oversized SKILL.md files (>500 lines — Anthropic progressive-disclosure limit)
3. Missing/weak trigger descriptions (hard for agents to auto-discover)

Never modifies or deletes any skill automatically — always human-in-the-loop.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

_TOKEN_RE = re.compile(r"[a-z0-9]{3,}")
_STOPWORDS = frozenset({
    "the", "and", "for", "with", "that", "this", "from", "when", "use", "used",
    "using", "your", "into", "over", "skill", "skills", "user", "asks", "should",
    "also", "can", "will", "not", "all", "any", "how", "more", "most", "make",
})


def _meaning_tokens(text: str) -> set[str]:
    return {t for t in _TOKEN_RE.findall((text or "").lower()) if t not in _STOPWORDS}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    if inter == 0:
        return 0.0
    return inter / len(a | b)


def audit_skill_lifecycle(
    skills: list[dict[str, Any]],
    *,
    dup_threshold: float = 0.72,
    max_lines: int = 500,
) -> dict[str, Any]:
    """Return a structured lifecycle report card over canonical skill dicts."""
    oversized: list[dict[str, Any]] = []
    weak_triggers: list[dict[str, Any]] = []
    token_sets: list[tuple[str, str, set[str]]] = []

    for s in skills:
        slug = str(s.get("slug") or "")
        desc = str(s.get("description") or "").strip()
        path_str = str(s.get("path") or "")
        line_count = 0
        if path_str:
            p = Path(path_str)
            if p.is_file():
                try:
                    line_count = len(p.read_text(encoding="utf-8", errors="ignore").splitlines())
                except OSError:
                    line_count = 0

        if line_count > max_lines:
            oversized.append({"slug": slug, "lines": line_count, "path": path_str})

        if len(desc) < 28:
            weak_triggers.append({"slug": slug, "desc_len": len(desc), "description": desc})

        toks = _meaning_tokens(f"{slug.replace('-', ' ')} {desc}")
        if len(toks) >= 3:
            token_sets.append((slug, str(s.get("domain") or ""), toks))

    duplicates: list[dict[str, Any]] = []
    n = len(token_sets)
    for i in range(n):
        s1, d1, t1 = token_sets[i]
        for j in range(i + 1, n):
            s2, d2, t2 = token_sets[j]
            sim = _jaccard(t1, t2)
            if sim >= dup_threshold:
                duplicates.append({
                    "a": s1,
                    "b": s2,
                    "similarity": round(sim, 3),
                    "same_domain": d1 == d2,
                })

    duplicates.sort(key=lambda x: x["similarity"], reverse=True)
    oversized.sort(key=lambda x: x["lines"], reverse=True)

    return {
        "total_checked": len(skills),
        "near_duplicates": duplicates[:25],
        "oversized_skills": oversized[:25],
        "weak_trigger_descriptions": weak_triggers[:25],
        "summary": {
            "duplicate_pairs": len(duplicates),
            "oversized_count": len(oversized),
            "weak_trigger_count": len(weak_triggers),
            "max_lines_budget": max_lines,
        },
    }
