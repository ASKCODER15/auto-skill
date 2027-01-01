"""Built-In Deterministic Skill-Forge & Official Agent Skills Spec Validator.

Completes the Voyager lifelong skill-library loop (arXiv:2305.16291) and enforces
the open Agent Skills (agentskills.io) progressive-disclosure specification:
- `name`: <=64 chars, lowercase [a-z0-9-], no leading/trailing hyphens, matches folder name
- `description`: 20..1024 chars, third-person trigger-rich with clear boundaries
- Progressive disclosure budget: <=500 lines in SKILL.md
- Secret hygiene & portability check (flags leaked keys or hardcoded user home paths)
- Live Confusability Check against local SQLite FTS5 registry to prevent routing overlap
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .config_loader import AppConfig
from .registry import SkillRegistryDB
from .scanner import normalize_slug, parse_frontmatter_and_body

_STRICT_NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{12,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9_\-]{18,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_\-]{20,}\b"),
    re.compile(r"\bghp_[0-9A-Za-z]{20,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
)
_HARDCODED_HOME_RE = re.compile(r"(?:[A-Za-z]:\\Users\\[^\\\s]+|/Users/[^/\s]+|/home/[^/\s]+)")

_STANDARD_FM_KEYS = frozenset({"name", "description", "license", "compatibility", "metadata", "allowed-tools"})


@dataclass
class ValidationReport:
    path: str
    slug: str
    valid: bool
    score: int
    line_count: int
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    confusable_skills: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def forge_create_skill(
    cfg: AppConfig,
    raw_name: str,
    summary: str,
    domain: str = "engineering",
    target: str = "global",
    cwd: Path | None = None,
    do_not_use_for: str = "",
    overwrite: bool = False,
) -> dict[str, Any]:
    if not raw_name or not re.search(r"[a-zA-Z0-9]", raw_name):
        raise ValueError(f"Invalid skill name '{raw_name}'. Must contain at least one alphanumeric character.")
    slug = normalize_slug(raw_name)[:64].strip("-")
    if not slug or not _STRICT_NAME_RE.match(slug):
        raise ValueError(f"Invalid skill name '{raw_name}'. Use lowercase letters, numbers, and hyphens.")

    if target == "project":
        base_dir = ((cwd or Path.cwd()).resolve() / ".agents" / "skills")
    else:
        base_dir = Path.home() / ".agents" / "skills"

    skill_dir = base_dir / slug
    skill_md = skill_dir / "SKILL.md"
    if skill_md.exists() and not overwrite:
        raise FileExistsError(f"Skill already exists at {skill_md}. Pass --overwrite to replace it.")

    skill_dir.mkdir(parents=True, exist_ok=True)

    clean_summary = " ".join(summary.strip().split())
    if not clean_summary:
        clean_summary = f"Structured {domain} workflow for {slug.replace('-', ' ')}."
    if not clean_summary.endswith("."):
        clean_summary += "."

    boundary = (
        f" Do not use for {do_not_use_for.strip().rstrip('.')}."
        if do_not_use_for.strip()
        else " Do not use for unrelated quick questions or single-line edits."
    )
    description = f"{clean_summary} Use when the user asks for {slug.replace('-', ' ')} or related {domain} tasks.{boundary}"
    if len(description) > 1000:
        description = description[:997] + "..."

    title = " ".join(w.capitalize() for w in slug.split("-"))
    content = f"""---
name: {slug}
description: >-
  {description}
---

# {title}

Concise specialist playbook for **{title}** (`{domain}`).

## When to Use
- {clean_summary}
- Keep scope focused strictly on this specialist stage; hand off clean artifacts to downstream stages.

## Step-by-Step Workflow
1. **Audit Inputs:** Inspect existing files, constraints, and environment prerequisites before editing.
2. **Execute Deterministically:** Apply clean, modular, verifiable changes without silent error swallowing or dead code.
3. **Prepare Handoff:** Produce a clear summary of outputs and any follow-up actions for the next stage.

## Verification & Proof
- Run the relevant automated check (build, unit test, linter, or media probe) and confirm exit code `0` before marking done.

## Boundaries (Do Not Use For)
- {do_not_use_for.strip() or 'Unrelated domains or trivial 1-line formatting edits.'}
"""

    skill_md.write_text(content, encoding="utf-8")

    # Immediately index into SQLite FTS5 so every coding agent sees it in <20 ms
    db = SkillRegistryDB(cfg)
    try:
        stats = db.sync(cwd=cwd or Path.cwd(), force=True)
    finally:
        db.close()

    report = validate_skill_path(cfg, skill_md, check_confusability=True)
    return {
        "ok": True,
        "slug": slug,
        "path": str(skill_md.resolve()),
        "target": target,
        "indexed_unique_skills": stats.unique_skills,
        "validation": report.to_dict(),
    }


def validate_skill_path(
    cfg: AppConfig,
    path: Path,
    check_confusability: bool = True,
) -> ValidationReport:
    target = path.resolve()
    if target.is_dir():
        target = target / "SKILL.md"

    errors: list[str] = []
    warnings: list[str] = []
    confusable: list[dict[str, Any]] = []

    if not target.is_file():
        return ValidationReport(
            path=str(target),
            slug="",
            valid=False,
            score=0,
            line_count=0,
            errors=[f"SKILL.md not found at: {target}"],
        )

    raw_text = target.read_text(encoding="utf-8", errors="replace")
    lines = raw_text.splitlines()
    line_count = len(lines)
    meta, body, has_fm = parse_frontmatter_and_body(raw_text)

    parent_slug = target.parent.name
    fm_name = meta.get("name", "").strip()
    fm_desc = meta.get("description", "").strip()
    slug = normalize_slug(fm_name or parent_slug)

    score = 100

    # 1. Frontmatter presence & core fields (agentskills.io spec)
    if not has_fm:
        errors.append("Missing YAML frontmatter block (`--- ... ---`).")
        score -= 40
    if not fm_name:
        errors.append("Missing required frontmatter key: `name`.")
        score -= 20
    else:
        if len(fm_name) > 64:
            errors.append(f"`name` exceeds 64 characters ({len(fm_name)}).")
            score -= 15
        if not _STRICT_NAME_RE.match(fm_name):
            errors.append(f"`name` ('{fm_name}') must be lowercase alphanumeric + hyphens only (no spaces or leading/trailing hyphens).")
            score -= 15
        if fm_name != parent_slug:
            warnings.append(f"Frontmatter `name` ('{fm_name}') differs from parent folder name ('{parent_slug}').")
            score -= 5

    if not fm_desc:
        errors.append("Missing required frontmatter key: `description`.")
        score -= 25
    else:
        if len(fm_desc) < 25:
            warnings.append("`description` is very short (<25 chars) — agents may fail to trigger this skill.")
            score -= 10
        if len(fm_desc) > 1024:
            errors.append(f"`description` exceeds 1024-character spec limit ({len(fm_desc)}).")
            score -= 15
        desc_low = fm_desc.lower()
        if not any(cue in desc_low for cue in ("use when", "use for", "trigger", "when the user", "use this")):
            warnings.append("`description` lacks an explicit trigger cue (e.g., 'Use when the user asks to...').")
            score -= 6

    # Check non-standard top-level frontmatter keys (cross-platform warning)
    extra_keys = [k for k in meta.keys() if k not in _STANDARD_FM_KEYS]
    if extra_keys:
        warnings.append(
            f"Non-standard frontmatter key(s) {extra_keys} may warn on strict spec packagers (prefer core `name`, `description`, `metadata`)."
        )
        score -= 4

    # 2. Progressive disclosure budget
    if line_count > 500:
        errors.append(f"SKILL.md is {line_count} lines (>500-line progressive-disclosure limit). Move details into `references/`.")
        score -= 15
    elif line_count > 220:
        warnings.append(f"SKILL.md is {line_count} lines — consider offloading deep reference tables into `references/`.")
        score -= 4

    # 3. Body quality checks
    if "## " not in body:
        warnings.append("No `##` workflow sections found — structured sections improve agent adherence.")
        score -= 5
    body_low = body.lower()
    if not any(v in body_low for v in ("verify", "verification", "test", "proof", "check", "validate")):
        warnings.append("No verification / proof step detected — add a concrete check before marking work done.")
        score -= 5

    # 4. Security & Portability checks
    for pat in _SECRET_PATTERNS:
        if pat.search(raw_text):
            errors.append("Potential hardcoded API key or secret detected in SKILL.md! Remove immediately.")
            score -= 35
            break

    if _HARDCODED_HOME_RE.search(raw_text):
        warnings.append("Hardcoded personal home directory path detected — replace with `~/` or `<WORKSPACE_PATH>` for portability.")
        score -= 8

    # 5. Live Confusability Check against local SQLite FTS5 registry
    if check_confusability and fm_desc:
        try:
            db = SkillRegistryDB(cfg)
            try:
                db.sync()
                neighbors = db.search_fts_tdwa(f"{fm_name.replace('-', ' ')} {fm_desc[:180]}", limit=5)
                if neighbors:
                    top_bm = max((n.get("raw_bm25", 0.0) for n in neighbors), default=1.0)
                    for nb in neighbors:
                        if nb["slug"] == slug:
                            continue
                        rel = nb.get("raw_bm25", 0.0) / max(1.0, top_bm)
                        if rel >= 0.82 and top_bm >= 12.0:
                            confusable.append(
                                {
                                    "slug": nb["slug"],
                                    "similarity": round(rel, 2),
                                    "path": nb["path"],
                                }
                            )
            finally:
                db.close()
        except Exception:
            pass

    if confusable:
        warnings.append(
            f"Potential trigger overlap with existing skill(s): {[c['slug'] for c in confusable[:3]]}. Clarify 'Do not use for...' boundaries."
        )

    final_score = max(0, min(100, score))
    return ValidationReport(
        path=str(target),
        slug=slug,
        valid=(len(errors) == 0),
        score=final_score,
        line_count=line_count,
        errors=errors,
        warnings=warnings,
        confusable_skills=confusable[:3],
    )
