"""Local Golden-Eval Flywheel for continuous, data-driven router improvement.

Analyzes local ~/.auto-skill/eval_traces.jsonl (100% local, zero telemetry upload)
+ SQLite bandit feedback + Zero-Skill Shield smoke checks so users and maintainers
can measure real routing quality, latency P50/P95, override rates, and recurring gaps.
"""

from __future__ import annotations

import json
import tempfile
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .config_loader import AppConfig, load_config, save_user_config
from .db import SkillRegistryDB
from .router import advise


@dataclass
class EvalSummary:
    traces_analyzed: int
    activation_rate_pct: float
    zero_skill_fallback_pct: float
    skip_shield_overrides: int
    stop_after_overrides: int
    p50_latency_ms: float
    p95_latency_ms: float
    top_archetypes: list[dict[str, Any]]
    top_feedback_winners: list[dict[str, Any]]
    zero_skill_shield_check_passed: bool
    recommended_forges: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _check_zero_skill_shield(repo_root: Path) -> bool:
    """Self-test guaranteeing Day-0 users with 0 skills still receive a full SOP relay."""
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        empty_skills = base / "empty_skills"
        empty_proj = base / "empty_proj"
        empty_skills.mkdir()
        empty_proj.mkdir()
        cfg = load_config(repo_root=repo_root, state_dir=base / "state")
        cfg.roots_cfg["global_roots"] = [
            {"path": str(empty_skills), "scope": "global", "agent": "universal", "priority": 90, "mode": "recursive"}
        ]
        cfg.user_cfg["extra_vault_roots"] = []
        cfg.user_cfg["eval_trace_logging"] = False
        save_user_config(cfg)

        r = advise("Make me a booking website for my gym", cfg, cwd=empty_proj, profile_name="guide", force_scan=True)
        return bool(
            r.activated
            and r.zero_skill_fallback
            and len(r.stages) >= 4
            and all(len(st.builtin_checklist) >= 1 for st in r.stages)
        )


def run_eval_summary(cfg: AppConfig) -> EvalSummary:
    traces: list[dict[str, Any]] = []
    if cfg.eval_traces_path.is_file():
        for ln in cfg.eval_traces_path.read_text(encoding="utf-8", errors="replace").splitlines():
            ln = ln.strip()
            if not ln:
                continue
            try:
                traces.append(json.loads(ln))
            except Exception:
                continue

    n = len(traces)
    activated_cnt = sum(1 for t in traces if t.get("activated"))
    zero_cnt = sum(1 for t in traces if t.get("zero_skill"))
    skip_cnt = sum(1 for t in traces if t.get("override") == "skip_shield")
    stop_cnt = sum(1 for t in traces if str(t.get("override", "")).startswith("stop_after:"))

    lats = sorted(float(t.get("elapsed_ms", 0.0)) for t in traces if t.get("elapsed_ms") is not None)
    p50 = lats[len(lats) // 2] if lats else 0.0
    p95 = lats[min(len(lats) - 1, int(len(lats) * 0.95))] if lats else 0.0

    arch_counter: Counter[str] = Counter(
        str(t.get("archetype")) for t in traces if t.get("archetype")
    )
    zero_arch_counter: Counter[str] = Counter(
        str(t.get("archetype")) for t in traces if t.get("zero_skill") and t.get("archetype")
    )

    winners: list[dict[str, Any]] = []
    db = SkillRegistryDB(cfg)
    try:
        rows = db.conn.execute(
            "SELECT slug, wins, trials FROM skill_feedback ORDER BY wins DESC, trials ASC LIMIT 8"
        ).fetchall()
        winners = [dict(r) for r in rows]
    finally:
        db.close()

    forges: list[str] = []
    for arch, _cnt in zero_arch_counter.most_common(3):
        clean_slug = arch.replace("_", "-") + "-playbook"
        forges.append(f'auto-skill forge create {clean_slug} --summary "Custom specialist workflow for {arch.replace("_", " ")}"')

    return EvalSummary(
        traces_analyzed=n,
        activation_rate_pct=round((activated_cnt / n) * 100.0, 1) if n else 0.0,
        zero_skill_fallback_pct=round((zero_cnt / max(1, activated_cnt)) * 100.0, 1) if activated_cnt else 0.0,
        skip_shield_overrides=skip_cnt,
        stop_after_overrides=stop_cnt,
        p50_latency_ms=round(p50, 2),
        p95_latency_ms=round(p95, 2),
        top_archetypes=[{"archetype": a, "runs": c} for a, c in arch_counter.most_common(5)],
        top_feedback_winners=winners,
        zero_skill_shield_check_passed=_check_zero_skill_shield(cfg.repo_root),
        recommended_forges=forges,
    )
