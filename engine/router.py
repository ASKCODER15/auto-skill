"""Auto Skill v3.0 Hierarchical Specialist Router & Lane Orchestrator (`router.py`).

Orchestrates:
1. Ultra-fast `<0.5 ms` Lane 0 precheck (exits before filesystem or SQLite I/O on greetings & read-only questions).
2. 3 Human Modes (`guide`, `ship`, `auto`) with 100% backwards-compatible silent legacy aliases
   (`beginner`, `creator` -> `guide`; `pro`, `advanced`, `lean` -> `ship`; `autopilot`, `swarm`, `deep` -> `auto`).
3. Dual-index SQLite FTS5 retrieval (`porter unicode61` + `trigram` fallback) with weighted
   Plain-English -> Pro-Jargon expansion.
4. Strict Negative Term/Domain Anti-Leak Blocklist, Gated Domains (bio/robotics), Brand-Lock, and Conflict Groups.
5. Lane 1 Quick Pass (max 1 skill, no Beginner Shield) vs Lane 2 Full Studio Relay + Zero-Skill Cold-Start Shield.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config_loader import AppConfig
from .env_probe import EnvSnapshot, probe_environment
from .registry import SkillRegistryDB
from .shield import (
    GapRecommendation,
    RankedSpecialist,
    RelayStagePlan,
    SWARM_STAGE_OWNER,
    build_stages_and_shield,
    detect_market_gaps,
)
from .triage import IntentAnalysis, analyze_intent, fast_lane0_precheck

_GENERIC_SINGLE_WORD_SLUGS = frozenset(
    {
        "animate", "effects", "agents", "design", "video", "audio", "code",
        "minimal", "plugin", "theme", "media", "tools", "testing", "review",
        "iteration", "workspaces", "variables", "flows", "datasets", "artifacts",
    }
)

_ADJACENT_ROLES: dict[str, tuple[str, ...]] = {
    "plan": ("design", "build"),
    "design": ("plan", "polish", "build"),
    "build": ("design", "polish"),
    "polish": ("design", "build", "qa"),
    "security": ("build", "qa"),
    "qa": ("security", "polish", "build"),
}

# Built-in fallback mode definitions guaranteeing v3.0 3-Mode contract even on custom configs
_DEFAULT_V3_MODES: dict[str, dict[str, Any]] = {
    "guide": {
        "label": "Guide Mode",
        "max_skills_per_stage": 2,
        "max_total_core_skills": 7,
        "max_hype_upgrades": 2,
        "include_implicit_stages": True,
        "include_shield": True,
        "interaction_mode": "guide",
    },
    "ship": {
        "label": "Ship Mode",
        "max_skills_per_stage": 1,
        "max_total_core_skills": 5,
        "max_hype_upgrades": 0,
        "include_implicit_stages": True,
        "include_shield": False,
        "interaction_mode": "ship",
    },
    "auto": {
        "label": "Auto Mode",
        "max_skills_per_stage": 2,
        "max_total_core_skills": 8,
        "max_hype_upgrades": 2,
        "include_implicit_stages": True,
        "include_shield": True,
        "interaction_mode": "auto",
    },
}

_DEFAULT_V3_ALIASES: dict[str, dict[str, Any]] = {
    "guide":     {"mode": "guide", "plain_summaries": True,  "swarm_split": False},
    "ship":      {"mode": "ship",  "plain_summaries": False, "swarm_split": False},
    "auto":      {"mode": "auto",  "plain_summaries": False, "swarm_split": False},
    # Silent legacy aliases -> 3 Human Modes
    "beginner":  {"mode": "guide", "plain_summaries": True,  "swarm_split": False},
    "creator":   {"mode": "guide", "plain_summaries": False, "swarm_split": False},
    "pro":       {"mode": "ship",  "plain_summaries": False, "swarm_split": False},
    "advanced":  {"mode": "ship",  "plain_summaries": False, "swarm_split": False, "max_skills_per_stage": 2, "max_total_core_skills": 7},
    "lean":      {"mode": "ship",  "plain_summaries": False, "swarm_split": False, "include_implicit_stages": False, "max_total_core_skills": 4},
    "autopilot": {"mode": "auto",  "plain_summaries": False, "swarm_split": False},
    "swarm":     {"mode": "auto",  "plain_summaries": False, "swarm_split": True},
    "deep":      {"mode": "auto",  "plain_summaries": False, "swarm_split": False, "max_skills_per_stage": 3, "max_total_core_skills": 9},
}


@dataclass
class HypeSuggestion:
    slug: str
    name: str
    path: str
    score: float
    pitch: str


@dataclass
class AdviseResult:
    activated: bool
    triage_reason: str
    profile: str
    resolved_mode: str
    mode_label: str
    interaction_mode: str
    lane: str
    lane_id: int
    stop_after_stage: str
    override_control: str
    zero_skill_fallback: bool
    zero_skill_tip: str
    plain_summaries: bool
    swarm_split: bool
    elapsed_ms: float
    total_files_indexed: int
    unique_skills_indexed: int
    archetype_id: str
    archetype_label: str
    active_domains: list[str]
    shield_added: list[str]
    detected_stacks: list[str]
    ready_tools: list[str]
    missing_tools: list[str]
    taste_locks: list[str]
    stages: list[RelayStagePlan]
    hype_upgrades: list[HypeSuggestion]
    gaps: list[GapRecommendation]
    negated_terms: list[str] = field(default_factory=list)
    expanded_terms: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def resolve_mode_settings(cfg: AppConfig, profile_name: str | None) -> dict[str, Any]:
    raw_key = (profile_name or cfg.user_cfg.get("default_profile") or "guide").lower().strip()
    cfg_aliases: dict[str, Any] = cfg.profiles_cfg.get("mode_aliases", {})
    cfg_modes: dict[str, Any] = cfg.profiles_cfg.get("modes", {})

    alias_info = dict(_DEFAULT_V3_ALIASES.get(raw_key, {"mode": "guide", "plain_summaries": True, "swarm_split": False}))
    if raw_key in cfg_aliases and cfg.profiles_cfg.get("version", "").startswith("3."):
        alias_info.update(cfg_aliases[raw_key])

    resolved_mode = str(alias_info.get("mode", "guide"))
    if resolved_mode not in _DEFAULT_V3_MODES:
        resolved_mode = "guide"

    base_mode = dict(_DEFAULT_V3_MODES[resolved_mode])
    if resolved_mode in cfg_modes and cfg.profiles_cfg.get("version", "").startswith("3."):
        base_mode.update(cfg_modes[resolved_mode])

    for override_k in (
        "max_skills_per_stage",
        "max_total_core_skills",
        "max_hype_upgrades",
        "include_implicit_stages",
        "include_shield",
    ):
        if override_k in alias_info:
            base_mode[override_k] = alias_info[override_k]

    return {
        "requested_profile": raw_key,
        "resolved_mode": resolved_mode,
        "mode_label": str(base_mode.get("label", f"{resolved_mode.title()} Mode")),
        "max_skills_per_stage": int(base_mode.get("max_skills_per_stage", 2)),
        "max_total_core_skills": int(base_mode.get("max_total_core_skills", 7)),
        "max_hype_upgrades": int(base_mode.get("max_hype_upgrades", 2)),
        "include_implicit_stages": bool(base_mode.get("include_implicit_stages", True)),
        "include_shield": bool(base_mode.get("include_shield", resolved_mode != "ship")),
        "interaction_mode": str(base_mode.get("interaction_mode", resolved_mode)),
        "plain_summaries": bool(alias_info.get("plain_summaries", resolved_mode == "guide")),
        "swarm_split": bool(alias_info.get("swarm_split", False)),
    }


def _append_eval_trace(cfg: AppConfig, res: AdviseResult) -> None:
    if not cfg.user_cfg.get("eval_trace_logging", True):
        return
    try:
        rec = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "mode": res.resolved_mode,
            "lane": res.lane,
            "lane_id": res.lane_id,
            "activated": res.activated,
            "archetype": res.archetype_id,
            "zero_skill": res.zero_skill_fallback,
            "override": res.override_control,
            "elapsed_ms": res.elapsed_ms,
            "stages": len(res.stages),
            "skills": [sp.slug for st in res.stages for sp in st.specialists],
        }
        with cfg.eval_traces_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass


def _build_conflict_index(conflicts_cfg: dict[str, Any]) -> dict[str, str]:
    slug_to_group: dict[str, str] = {}
    for grp in conflicts_cfg.get("mutually_exclusive_groups", []):
        gname = str(grp.get("name", ""))
        for m in grp.get("members", []):
            slug_to_group[str(m).lower()] = gname
    return slug_to_group


def _is_brand_allowed(skill: dict[str, Any], prompt_low: str, env: EnvSnapshot) -> bool:
    brand = skill.get("brand_lock", "").strip().lower()
    if not brand:
        return True
    if brand in env.project_dna.brand_tokens:
        return True
    brand_spaced = brand.replace("-", " ")
    return (brand in prompt_low) or (brand_spaced in prompt_low)


def _is_negated_candidate(skill: dict[str, Any], intent: IntentAnalysis) -> bool:
    """Anti-Leak Blocklist: reject skills whose primary domain, slug, title, or triggers match negated_terms."""
    if not intent.negated_domains and not intent.negated_terms:
        return False

    skill_domains = skill.get("domains", [])
    neg_domains = set(intent.negated_domains)
    if skill_domains and skill_domains[0] in neg_domains:
        return True

    neg_terms = set(intent.negated_terms)
    if not neg_terms:
        return False

    slug_tokens = set(re.findall(r"[a-z0-9]+", str(skill.get("slug", "")).lower()))
    name_tokens = set(re.findall(r"[a-z0-9]+", str(skill.get("name", "")).lower()))
    if (slug_tokens | name_tokens) & neg_terms:
        return True

    desc_head = " ".join(str(skill.get("description", "")).lower().split()[:18])
    desc_tokens = set(re.findall(r"[a-z0-9]+", desc_head))
    if len(desc_tokens & neg_terms) >= 2:
        return True
    if neg_domains and any(d in neg_domains for d in skill_domains) and (desc_tokens & neg_terms):
        return True

    return False


def _score_candidate(
    skill: dict[str, Any],
    max_raw_bm25: float,
    stage_id: str,
    intent: IntentAnalysis,
    env: EnvSnapshot,
    feedback_weights: dict[str, float],
    conflicts_cfg: dict[str, Any],
    gated_domains: set[str],
    prompt_low: str = "",
    prompt_words: tuple[str, ...] = (),
) -> tuple[float, list[str]]:
    slug = skill["slug"]
    if not prompt_low:
        prompt_low = (intent.cleaned_prompt or intent.prompt).lower()
    if not prompt_words:
        prompt_words = tuple(re.findall(r"[a-z0-9]+", prompt_low))

    # 0. Negative Term & Domain Anti-Leak Blocklist
    if _is_negated_candidate(skill, intent):
        return -1.0, []

    # 1. Brand isolation guardrail
    if not _is_brand_allowed(skill, prompt_low, env):
        return -1.0, []

    skill_domains: list[str] = skill.get("domains", [])
    active_set = set(intent.active_domains)

    # 2. Strict Hierarchical Domain Gating (bio-science / robotics + specialist cross-domain guards)
    skill_gated = [d for d in skill_domains if d in gated_domains]
    if skill_gated and not any(d in active_set for d in skill_gated):
        return -1.0, []

    _specialist_domains = frozenset({"video-motion", "sound-audio", "3d-game", "photo-image"})
    if active_set and skill_domains:
        if skill_domains[0] in _specialist_domains and skill_domains[0] not in active_set:
            return -1.0, []
        if "video-motion" not in active_set and (
            "video-motion" in skill_domains or "-video" in slug or slug.startswith("video-")
        ):
            return -1.0, []

    # Guard earth-science / geospatial skills on non-geo prompts
    if slug.startswith(("aef-", "alphaearth-")) and not any(
        k in prompt_low for k in ("satellite", "earth", "geospatial", "gis", "landsat", "sentinel", "alphaearth")
    ):
        return -1.0, []

    # Guard Gemini API SDK skills from polluting audio/music editing unless explicitly requested
    if "sound-audio" in active_set and slug.startswith(("gemini-api-", "gemini-live-api-")):
        if not any(k in prompt_words for k in ("gemini", "api", "sdk", "live")):
            return -1.0, []

    # Guard observability skills from polluting non-Dynatrace UI quick tweaks
    if slug.startswith("dt-obs-") and not any(k in prompt_low for k in ("dynatrace", "observability", "telemetry", "dt-obs", "metrics")):
        return -1.0, []

    # Guard cross-database leaks (e.g. mongodb/firebase-data-connect on explicit Postgres queries)
    if any(k in prompt_low for k in ("postgres", "postgresql", "supabase")) and not any(
        k in prompt_low for k in ("mongo", "mongodb", "firestore", "firebase")
    ):
        if slug.startswith(("mongodb-", "firebase-data-connect", "firestore-")):
            return -1.0, []
    elif any(k in prompt_low for k in ("mongo", "mongodb")) and not any(
        k in prompt_low for k in ("postgres", "postgresql", "supabase")
    ):
        if slug.startswith("postgres-"):
            return -1.0, []

    # 3. Scale-invariant BM25 saturation blended with relative rank (prevents weak noise from normalizing to 1.0)
    raw_bm = max(0.0, float(skill.get("raw_bm25", 0.0)))
    sat_bm25 = raw_bm / (raw_bm + 4.0)
    rel_bm25 = min(1.0, raw_bm / max(1.0, max_raw_bm25))
    norm_bm25 = 0.55 * sat_bm25 + 0.45 * rel_bm25

    # 4. Domain fit component
    if skill_domains and skill_domains[0] in active_set:
        domain_fit = 1.0
    elif any(d in active_set for d in skill_domains):
        domain_fit = 0.72
    else:
        domain_fit = 0.05

    # 5. Stage role fit component
    roles = skill.get("roles", [])
    if stage_id in roles:
        role_fit = 1.0
    elif stage_id == "security":
        role_fit = 0.25 if ("security" in skill_domains) else 0.0
    elif stage_id == "qa":
        role_fit = 0.25 if ("qa-ops" in skill_domains) else 0.0
    elif any(adj in roles for adj in _ADJACENT_ROLES.get(stage_id, ())):
        role_fit = 0.50
    else:
        role_fit = 0.12

    # 6. Environment & CLI binary readiness
    req_tools: list[str] = skill.get("required_tools", [])
    missing_tools = [t for t in req_tools if not env.binaries.get(t, False)]
    tool_fit = 1.0 if not missing_tools else 0.40

    # 7. Project DNA stack & scope priority
    prio = int(skill.get("priority", 70))
    scope_fit = min(1.0, max(0.2, prio / 100.0))
    stack_bonus = 0.0
    for stk in env.project_dna.detected_stacks:
        if stk in slug:
            stack_bonus = 0.12
            break

    # 8. Explicit prompt mention bonus (regex-free prefix scan over pre-tokenized prompt words)
    explicit_bonus = 0.0
    slug_parts = [p for p in slug.split("-") if len(p) >= 3]
    matched_parts = [
        p for p in slug_parts
        if any(w.startswith(p) for w in prompt_words)
    ]
    if len(slug_parts) >= 2 and len(matched_parts) >= 2:
        explicit_bonus = 0.24
    elif len(slug_parts) == 1 and slug not in _GENERIC_SINGLE_WORD_SLUGS and len(matched_parts) == 1:
        explicit_bonus = 0.22
    elif len(matched_parts) == 1:
        first_hit = matched_parts[0]
        explicit_bonus = 0.05 if first_hit in _GENERIC_SINGLE_WORD_SLUGS else 0.09

    # 9. UCB Bandit personalization component (neutral prior = 0.5)
    bandit_score = feedback_weights.get(slug, 0.5)

    score = (
        (0.34 * norm_bm25)
        + (0.21 * domain_fit)
        + (0.24 * role_fit)
        + (0.09 * tool_fit)
        + (0.07 * scope_fit)
        + (0.05 * bandit_score)
        + stack_bonus
        + explicit_bonus
    )

    # 10. Negative constraint & legacy scaffold penalties
    if skill.get("is_restricted") and slug not in prompt_low:
        score -= 0.35

    for pen_rule in conflicts_cfg.get("legacy_or_restricted_penalties", []):
        if pen_rule.get("slug") == slug:
            allowed = any(
                kw.lower() in prompt_low for kw in pen_rule.get("allow_if_prompt_contains", [])
            )
            if not allowed:
                score -= float(pen_rule.get("penalty", 0.4))

    for ctx_rule in conflicts_cfg.get("contextual_rules", []):
        if ctx_rule.get("slug") == slug:
            if slug == "hallmark" and intent.is_redesign and "hallmark" not in prompt_low:
                score -= float(ctx_rule.get("penalty", 0.4))
            elif slug == "redesign-existing-projects" and not intent.is_redesign:
                if any(kw in prompt_low for kw in ctx_rule.get("demote_if_prompt_contains", [])):
                    score -= float(ctx_rule.get("penalty", 0.3))

    if intent.is_redesign and slug == "redesign-existing-projects":
        score += 0.16

    return round(min(0.99, score), 3), missing_tools


def _silent_result(
    intent: IntentAnalysis,
    mset: dict[str, Any],
    t0: float,
    env: EnvSnapshot | None = None,
) -> AdviseResult:
    return AdviseResult(
        activated=False,
        triage_reason=intent.triage_reason,
        profile=mset["requested_profile"],
        resolved_mode=mset["resolved_mode"],
        mode_label=mset["mode_label"],
        interaction_mode=mset["interaction_mode"],
        lane="Silent",
        lane_id=0,
        stop_after_stage=intent.stop_after_stage,
        override_control=intent.override_control,
        zero_skill_fallback=False,
        zero_skill_tip="",
        plain_summaries=mset["plain_summaries"],
        swarm_split=mset["swarm_split"],
        elapsed_ms=round((time.perf_counter() - t0) * 1000.0, 2),
        total_files_indexed=0,
        unique_skills_indexed=0,
        archetype_id="",
        archetype_label="",
        active_domains=[],
        shield_added=[],
        detected_stacks=env.project_dna.detected_stacks if env else [],
        ready_tools=[k for k, v in env.binaries.items() if v] if env else [],
        missing_tools=[k for k, v in env.binaries.items() if not v] if env else [],
        taste_locks=[],
        stages=[],
        hype_upgrades=[],
        gaps=[],
        negated_terms=intent.negated_terms,
        expanded_terms=intent.expanded_terms,
    )


def advise(
    prompt: str,
    cfg: AppConfig,
    cwd: Path | None = None,
    profile_name: str | None = None,
    force_scan: bool = False,
) -> AdviseResult:
    t0 = time.perf_counter()
    mset = resolve_mode_settings(cfg, profile_name)

    # Fast Lane 0 precheck BEFORE any filesystem walk or SQLite connection (<0.5 ms!)
    fast_silent = fast_lane0_precheck(prompt)
    if fast_silent is not None:
        res_fast = _silent_result(fast_silent, mset, t0, env=None)
        if fast_silent.override_control:
            _append_eval_trace(cfg, res_fast)
        return res_fast

    target_cwd = (cwd or Path.cwd()).resolve()
    env = probe_environment(cfg, target_cwd)
    intent = analyze_intent(
        prompt,
        cfg,
        env.project_dna,
        include_implicit_stages=mset["include_implicit_stages"],
        run_precheck=False,
    )

    if not intent.should_activate:
        res_silent = _silent_result(intent, mset, t0, env=env)
        if intent.override_control:
            _append_eval_trace(cfg, res_silent)
        return res_silent

    # Lane 1 Quick Pass enforces max 1 skill and 0 hype upgrades
    is_lane1 = intent.lane_id == 1
    max_per_stage = 1 if is_lane1 else mset["max_skills_per_stage"]
    max_total_core = 1 if is_lane1 else mset["max_total_core_skills"]
    max_hype = 0 if is_lane1 else mset["max_hype_upgrades"]

    db = SkillRegistryDB(cfg)
    try:
        sync_stats = db.sync(target_cwd, force=force_scan)
        feedback_weights = db.get_feedback_weights()

        gated_domains = set(cfg.taxonomy_cfg.get("gated_domains", []))
        conflict_group_of = _build_conflict_index(cfg.conflicts_cfg)

        used_slugs: set[str] = set()
        locked_conflict_groups: set[str] = set()
        chosen_missing_tools: set[str] = set()

        stack_hint_str = " ".join(env.project_dna.detected_stacks)
        if intent.is_redesign:
            stack_hint_str += " redesign existing projects"

        positive_prompt = intent.cleaned_prompt or intent.prompt
        prompt_low = positive_prompt.lower()
        prompt_words = tuple(dict.fromkeys(re.findall(r"[a-z0-9]+", prompt_low)))
        stage_scored_lists: dict[str, list[tuple[float, dict[str, Any], list[str]]]] = {}

        # Batch all stage + hype FTS5 queries into 1 single `skills WHERE slug IN (...)` join!
        batch_specs: list[tuple[str, str, list[str] | None, int, bool]] = []
        stage_queries_map: dict[str, str] = {}
        for stage_id, st_spec in intent.stage_plan.items():
            if intent.is_redesign and stage_id == "design":
                stage_q = f"{st_spec['query']} redesign existing projects"
            else:
                stage_q = st_spec["query"]
            stage_queries_map[stage_id] = stage_q
            combined_query = f"{positive_prompt} {stage_q} {stack_hint_str}".strip()
            stage_exp = intent.expanded_terms if (is_lane1 or stage_id in ("design", "build")) else None
            batch_specs.append(
                (f"stg:{stage_id}", combined_query, stage_exp, (18 if is_lane1 else 28), True)
            )

        if max_hype > 0:
            for idx_h, hq in enumerate(intent.hype_queries[: max_hype + 1]):
                batch_specs.append((f"hype:{idx_h}", hq["query"], None, 15, False))

        batch_results = db.search_fts_batch(batch_specs)

        for stage_id in intent.stage_plan:
            candidates = list(batch_results.get(f"stg:{stage_id}", []))
            stage_q = stage_queries_map[stage_id]
            if len(candidates) < 3 and sync_stats.unique_skills > 12 and stage_q and not is_lane1:
                extra = db.search_fts_tdwa(stage_q, limit=20, allow_trigram_fallback=False)
                seen_c = {c["slug"] for c in candidates}
                for e in extra:
                    if e["slug"] not in seen_c:
                        candidates.append(e)

            max_bm25 = max((c.get("raw_bm25", 0.0) for c in candidates), default=1.0)
            scored: list[tuple[float, dict[str, Any], list[str]]] = []
            for cand in candidates:
                sc, miss = _score_candidate(
                    cand,
                    max_bm25,
                    stage_id,
                    intent,
                    env,
                    feedback_weights,
                    cfg.conflicts_cfg,
                    gated_domains,
                    prompt_low=prompt_low,
                    prompt_words=prompt_words,
                )
                if sc >= 0.36:
                    scored.append((sc, cand, miss))
            scored.sort(key=lambda item: item[0], reverse=True)
            stage_scored_lists[stage_id] = scored

        stage_picks_map: dict[str, list[RankedSpecialist]] = {
            sid: [] for sid in intent.stage_plan
        }

        def _try_pick_one(sid: str) -> bool:
            if len(used_slugs) >= max_total_core:
                return False
            if len(stage_picks_map[sid]) >= max_per_stage:
                return False
            for sc, cand, miss in stage_scored_lists.get(sid, []):
                c_slug = cand["slug"]
                if c_slug in used_slugs:
                    continue
                grp = conflict_group_of.get(c_slug)
                if grp and grp in locked_conflict_groups:
                    continue
                if grp:
                    locked_conflict_groups.add(grp)
                used_slugs.add(c_slug)
                chosen_missing_tools.update(miss)

                short_desc = cand["description"].split(". ")[0].strip()
                if len(short_desc) > 130:
                    short_desc = short_desc[:127] + "..."

                stage_picks_map[sid].append(
                    RankedSpecialist(
                        slug=c_slug,
                        name=cand["name"],
                        path=cand["path"],
                        score=sc,
                        domains=cand["domains"],
                        roles=cand["roles"],
                        scope=cand["scope"],
                        summary=short_desc,
                        missing_tools=miss,
                    )
                )
                return True
            return False

        # Pass 1: Primary specialist per active stage
        for stage_id in intent.stage_plan:
            _try_pick_one(stage_id)

        # Pass 2: Companion specialist on craft stages (Lane 2 only)
        if not is_lane1 and max_per_stage >= 2:
            for stage_id in ("design", "build", "polish", "plan", "qa", "security"):
                if stage_id in intent.stage_plan and len(used_slugs) < max_total_core:
                    _try_pick_one(stage_id)

        built_stages, shield_tags, zero_skill_fallback, weak_stages, zero_skill_tip = (
            build_stages_and_shield(
                intent=intent,
                stage_picks_map=stage_picks_map,
                cfg=cfg,
                include_shield=mset["include_shield"],
            )
        )

        # Proactive Level-Up ("Hype") Upgrades (Lane 2 & non-Ship mode)
        hype_list: list[HypeSuggestion] = []
        if max_hype > 0:
            for idx_h, hq in enumerate(intent.hype_queries[: max_hype + 1]):
                if len(hype_list) >= max_hype:
                    break
                hcands = batch_results.get(f"hype:{idx_h}", [])
                max_hb = max((c.get("raw_bm25", 0.0) for c in hcands), default=1.0)
                best_h: tuple[float, dict[str, Any]] | None = None
                for hc in hcands:
                    hs = hc["slug"]
                    if hs in used_slugs:
                        continue
                    grp = conflict_group_of.get(hs)
                    if grp and grp in locked_conflict_groups:
                        continue
                    sc, miss = _score_candidate(
                        hc,
                        max_hb,
                        "polish",
                        intent,
                        env,
                        feedback_weights,
                        cfg.conflicts_cfg,
                        gated_domains,
                        prompt_low=prompt_low,
                        prompt_words=prompt_words,
                    )
                    if sc >= 0.40 and not miss:
                        if best_h is None or sc > best_h[0]:
                            best_h = (sc, hc)
                if best_h is not None:
                    sc, winner_h = best_h
                    used_slugs.add(winner_h["slug"])
                    hype_list.append(
                        HypeSuggestion(
                            slug=winner_h["slug"],
                            name=winner_h["name"],
                            path=winner_h["path"],
                            score=sc,
                            pitch=hq["pitch"],
                        )
                    )

        creative_overlap = (not is_lane1) and bool(
            set(intent.active_domains)
            & {"design-ui", "typography", "video-motion", "storytelling", "3d-game"}
        )
        taste_locks = env.taste_files if creative_overlap else []

        all_slugs = set() if is_lane1 else db.get_all_slugs()
        gaps = detect_market_gaps(
            intent, env, all_slugs, chosen_missing_tools, weak_stages, cfg
        )
        total_raw = sync_stats.total_files_found or db.total_raw_files()

        res = AdviseResult(
            activated=True,
            triage_reason=intent.triage_reason,
            profile=mset["requested_profile"],
            resolved_mode=mset["resolved_mode"],
            mode_label=mset["mode_label"],
            interaction_mode=mset["interaction_mode"],
            lane=intent.lane,
            lane_id=intent.lane_id,
            stop_after_stage=intent.stop_after_stage,
            override_control=intent.override_control,
            zero_skill_fallback=zero_skill_fallback,
            zero_skill_tip=zero_skill_tip,
            plain_summaries=mset["plain_summaries"],
            swarm_split=mset["swarm_split"],
            elapsed_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            total_files_indexed=total_raw,
            unique_skills_indexed=sync_stats.unique_skills,
            archetype_id=intent.archetype_id,
            archetype_label=intent.archetype_label,
            active_domains=intent.active_domains,
            shield_added=shield_tags,
            detected_stacks=env.project_dna.detected_stacks,
            ready_tools=[k for k, v in env.binaries.items() if v],
            missing_tools=[k for k, v in env.binaries.items() if not v],
            taste_locks=taste_locks,
            stages=built_stages,
            hype_upgrades=hype_list,
            gaps=gaps,
            negated_terms=intent.negated_terms,
            expanded_terms=intent.expanded_terms,
        )
        _append_eval_trace(cfg, res)
        return res
    finally:
        db.close()
