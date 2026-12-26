"""Hierarchical Specialist Router, Conflict Blocker, SOP Relay & Market Gap Engine.

Combines:
- ScaleMCP (arXiv:2505.06416) FTS5 TDWA field-weighted BM25 retrieval
- AnyTool (arXiv:2402.04253) hierarchical domain gating & self-reflective fallback
- MetaGPT (arXiv:2308.00352) stage-bounded SOP Specialist Relay & artifact handoffs
- Voyager (arXiv:2305.16291) live CLI/tool readiness verification
- PPP (arXiv:2511.02208) mixed-initiative Hype track & UCB bandit personalization
"""

from __future__ import annotations

import re
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .analyzer import IntentAnalysis, analyze_intent
from .config_loader import AppConfig
from .db import SkillRegistryDB
from .env_probe import EnvSnapshot, probe_environment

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

_SWARM_STAGE_OWNER: dict[str, str] = {
    "plan": "Lead Architect + Research Scout",
    "design": "Lead Architect (Visual & Brand Direction)",
    "build": "Fast Coder Worker / Lead",
    "polish": "Craft Specialist + Fast Coder",
    "security": "Security & Privacy Auditor",
    "qa": "QA Verification Gate",
}


@dataclass
class RankedSpecialist:
    slug: str
    name: str
    path: str
    score: float
    domains: list[str]
    roles: list[str]
    scope: str
    summary: str
    missing_tools: list[str] = field(default_factory=list)


@dataclass
class RelayStagePlan:
    stage_id: str
    stage_label: str
    implicit_why: str
    handoff_contract: str
    swarm_owner: str
    specialists: list[RankedSpecialist]
    builtin_checklist: list[str] = field(default_factory=list)


@dataclass
class HypeSuggestion:
    slug: str
    name: str
    path: str
    score: float
    pitch: str


@dataclass
class GapRecommendation:
    id: str
    kind: str
    title: str
    why: str
    install_command: str


@dataclass
class AdviseResult:
    activated: bool
    triage_reason: str
    profile: str
    resolved_mode: str
    mode_label: str
    interaction_mode: str
    lane: str
    stop_after_stage: str
    override_control: str
    zero_skill_fallback: bool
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

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def resolve_mode_settings(cfg: AppConfig, profile_name: str | None) -> dict[str, Any]:
    raw_key = (profile_name or cfg.user_cfg.get("default_profile") or "guide").lower().strip()
    aliases: dict[str, Any] = cfg.profiles_cfg.get("mode_aliases", {})
    modes_map: dict[str, Any] = cfg.profiles_cfg.get("modes", {})
    profiles_map: dict[str, Any] = cfg.profiles_cfg.get("profiles", {})

    alias_info = aliases.get(raw_key, {"mode": "guide", "plain_summaries": False, "swarm_split": False})
    resolved_mode = str(alias_info.get("mode", "guide"))
    base_mode = dict(modes_map.get(resolved_mode) or profiles_map.get(raw_key) or {})

    # Preserve specific legacy overrides (e.g., lean -> max_total_core=4, include_implicit=False)
    for override_k in ("max_skills_per_stage", "max_total_core_skills", "max_hype_upgrades", "include_implicit_stages"):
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
        "interaction_mode": str(base_mode.get("interaction_mode", resolved_mode)),
        "plain_summaries": bool(alias_info.get("plain_summaries", False)),
        "swarm_split": bool(alias_info.get("swarm_split", False)),
    }


def _append_eval_trace(cfg: AppConfig, res: AdviseResult) -> None:
    if not cfg.user_cfg.get("eval_trace_logging", True):
        return
    try:
        import json as _json
        from datetime import datetime, timezone

        rec = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "mode": res.resolved_mode,
            "lane": res.lane,
            "activated": res.activated,
            "archetype": res.archetype_id,
            "zero_skill": res.zero_skill_fallback,
            "override": res.override_control,
            "elapsed_ms": res.elapsed_ms,
            "stages": len(res.stages),
            "skills": [sp.slug for st in res.stages for sp in st.specialists],
        }
        with cfg.eval_traces_path.open("a", encoding="utf-8") as fh:
            fh.write(_json.dumps(rec, ensure_ascii=False) + "\n")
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


def _score_candidate(
    skill: dict[str, Any],
    max_raw_bm25: float,
    stage_id: str,
    intent: IntentAnalysis,
    env: EnvSnapshot,
    feedback_weights: dict[str, float],
    conflicts_cfg: dict[str, Any],
    gated_domains: set[str],
) -> tuple[float, list[str]]:
    slug = skill["slug"]
    prompt_low = intent.prompt.lower()

    # 1. Brand isolation guardrail
    if not _is_brand_allowed(skill, prompt_low, env):
        return -1.0, []

    skill_domains: list[str] = skill.get("domains", [])
    active_set = set(intent.active_domains)

    # 2. Strict Hierarchical Domain Gating (AnyTool):
    # If a skill belongs to ANY gated specialist domain (bio-science / robotics),
    # block it unless that specific gated domain is active in the user's intent!
    skill_gated = [d for d in skill_domains if d in gated_domains]
    if skill_gated and not any(d in active_set for d in skill_gated):
        return -1.0, []

    # 3. Normalized FTS5 TDWA BM25 component in [0.0, 1.0]
    norm_bm25 = min(1.0, max(0.0, skill.get("raw_bm25", 0.0) / max(1.0, max_raw_bm25)))

    # 4. Domain fit component
    if skill_domains and skill_domains[0] in active_set:
        domain_fit = 1.0
    elif any(d in active_set for d in skill_domains):
        domain_fit = 0.72
    else:
        # Heavy off-domain suppression prevents lexical collisions
        domain_fit = 0.05

    # 5. Stage role fit component (MetaGPT SOP stage discipline)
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

    # 6. Environment & binary readiness (Voyager)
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

    # 8. Information-theoretic explicit prompt mention bonus:
    # Multi-token compound matches ("beat"+"sync", "firestore"+"rules", "kinetic"+"typography")
    # and specific proper-noun tool slugs ("remotion", "hyperframes", "threejs", "hallmark", "brag")
    # carry high specificity; generic single English words ("animate", "effects") do not.
    explicit_bonus = 0.0
    slug_parts = [p for p in slug.split("-") if len(p) >= 3]
    matched_parts = [
        p for p in slug_parts
        if re.search(rf"\b{re.escape(p)}[a-z]*\b", prompt_low)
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


def _detect_gaps(
    intent: IntentAnalysis,
    env: EnvSnapshot,
    all_slugs: set[str],
    chosen_missing_tools: set[str],
    weak_stages: list[str],
    cfg: AppConfig,
) -> list[GapRecommendation]:
    import os as _os

    is_win = _os.name == "nt"
    gaps: list[GapRecommendation] = []
    seen_ids: set[str] = set()
    active_set = set(intent.active_domains)

    for item in cfg.profiles_cfg.get("market_catalog", []):
        cid = str(item.get("id", ""))
        kind = str(item.get("kind", "tool"))
        dom = str(item.get("domain", ""))

        if kind == "tool":
            binary = str(item.get("binary", ""))
            need_binary = (
                binary in chosen_missing_tools
                or (dom in active_set and not env.binaries.get(binary, False) and binary != "blender")
                or (binary == "blender" and "blender" in intent.prompt.lower() and not env.binaries.get("blender", False))
            )
            if need_binary and cid not in seen_ids:
                seen_ids.add(cid)
                cmd = str(item.get("install_windows" if is_win else "install_unix", ""))
                gaps.append(
                    GapRecommendation(
                        id=cid,
                        kind="missing-tool",
                        title=str(item.get("title", binary)),
                        why=str(item.get("why", "")),
                        install_command=cmd,
                    )
                )
        elif kind == "skill-pack":
            if dom in active_set or bool(weak_stages):
                hints = [str(s).lower() for s in item.get("slug_hints", [])]
                if hints and not any(h in all_slugs for h in hints) and dom in active_set:
                    if cid not in seen_ids:
                        seen_ids.add(cid)
                        gaps.append(
                            GapRecommendation(
                                id=cid,
                                kind="missing-skill-pack",
                                title=str(item.get("title", cid)),
                                why=str(item.get("why", "")),
                                install_command=str(item.get("install_hint", "")),
                            )
                        )

    return gaps[:4]


def advise(
    prompt: str,
    cfg: AppConfig,
    cwd: Path | None = None,
    profile_name: str | None = None,
    force_scan: bool = False,
) -> AdviseResult:
    t0 = time.perf_counter()
    target_cwd = (cwd or Path.cwd()).resolve()

    mset = resolve_mode_settings(cfg, profile_name)
    prof_key = mset["requested_profile"]
    resolved_mode = mset["resolved_mode"]
    mode_label = mset["mode_label"]
    max_per_stage = mset["max_skills_per_stage"]
    max_total_core = mset["max_total_core_skills"]
    max_hype = mset["max_hype_upgrades"]
    include_implicit = mset["include_implicit_stages"]
    interaction_mode = mset["interaction_mode"]
    plain_summaries = mset["plain_summaries"]
    swarm_split = mset["swarm_split"]

    env = probe_environment(cfg, target_cwd)
    intent = analyze_intent(prompt, cfg, env.project_dna, include_implicit_stages=include_implicit)

    if not intent.should_activate:
        res_silent = AdviseResult(
            activated=False,
            triage_reason=intent.triage_reason,
            profile=prof_key,
            resolved_mode=resolved_mode,
            mode_label=mode_label,
            interaction_mode=interaction_mode,
            lane=intent.lane,
            stop_after_stage=intent.stop_after_stage,
            override_control=intent.override_control,
            zero_skill_fallback=False,
            plain_summaries=plain_summaries,
            swarm_split=swarm_split,
            elapsed_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            total_files_indexed=0,
            unique_skills_indexed=0,
            archetype_id="",
            archetype_label="",
            active_domains=[],
            shield_added=[],
            detected_stacks=env.project_dna.detected_stacks,
            ready_tools=[k for k, v in env.binaries.items() if v],
            missing_tools=[k for k, v in env.binaries.items() if not v],
            taste_locks=[],
            stages=[],
            hype_upgrades=[],
            gaps=[],
        )
        if intent.override_control:
            _append_eval_trace(cfg, res_silent)
        return res_silent

    db = SkillRegistryDB(cfg)
    try:
        sync_stats = db.sync(target_cwd, force=force_scan)
        feedback_weights = db.get_feedback_weights()
        all_skills_list = db.get_all_skills()
        all_slugs = {s["slug"] for s in all_skills_list}

        taxonomy = cfg.taxonomy_cfg
        stage_labels: dict[str, str] = taxonomy.get("stage_labels", {})
        stage_handoffs: dict[str, str] = taxonomy.get("stage_handoffs", {})
        gated_domains = set(taxonomy.get("gated_domains", []))
        conflict_group_of = _build_conflict_index(cfg.conflicts_cfg)

        used_slugs: set[str] = set()
        locked_conflict_groups: set[str] = set()
        chosen_missing_tools: set[str] = set()
        weak_stages: list[str] = []
        built_stages: list[RelayStagePlan] = []

        stack_hint_str = " ".join(env.project_dna.detected_stacks)
        if intent.is_redesign:
            stack_hint_str += " redesign existing projects"

        # Pre-score candidates for all stages first so Pass 1 guarantees 1 primary specialist
        # per active stage (never starving Security or QA!), and Pass 2 adds a 2nd companion
        # to the highest-impact stages within max_total_core.
        stage_scored_Lists: dict[str, list[tuple[float, dict[str, Any], list[str]]]] = {}
        for stage_id, st_spec in intent.stage_plan.items():
            if intent.is_redesign and stage_id == "design":
                stage_q = f"{st_spec['query']} redesign existing projects"
            else:
                stage_q = st_spec["query"]

            combined_query = f"{intent.prompt} {stage_q} {stack_hint_str}".strip()
            candidates = db.search_fts_tdwa(combined_query, limit=40)

            if len(candidates) < 6 and stage_q:
                extra = db.search_fts_tdwa(stage_q, limit=25)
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
                )
                if sc >= 0.36:
                    scored.append((sc, cand, miss))
            scored.sort(key=lambda item: item[0], reverse=True)
            stage_scored_Lists[stage_id] = scored

        stage_picks_map: dict[str, list[RankedSpecialist]] = {
            sid: [] for sid in intent.stage_plan
        }

        def _try_pick_one(sid: str) -> bool:
            if len(used_slugs) >= max_total_core:
                return False
            if len(stage_picks_map[sid]) >= max_per_stage:
                return False
            for sc, cand, miss in stage_scored_Lists.get(sid, []):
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

        # Pass 1: Guarantee 1 primary specialist for every stage in the SOP blueprint
        for stage_id in intent.stage_plan:
            _try_pick_one(stage_id)

        # Pass 2: Top up core craft stages (design -> build -> polish -> plan -> qa) with a 2nd companion
        if max_per_stage >= 2:
            priority_topup_order = ["design", "build", "polish", "plan", "qa", "security"]
            for stage_id in priority_topup_order:
                if stage_id in intent.stage_plan and len(used_slugs) < max_total_core:
                    _try_pick_one(stage_id)

        # Zero-Skill Shield: if a stage has 0 matching local skills (e.g., brand-new user with 0 skills),
        # populate curated built-in stage checklists from config/builtin_playbooks.json so Auto Skill
        # delivers immediate Day-0 studio value instead of an empty relay!
        playbooks_arch = cfg.playbooks_cfg.get("archetypes", {})
        pb_spec = playbooks_arch.get(intent.archetype_id) or playbooks_arch.get("general", {})
        pb_stages = pb_spec.get("stages", {})
        pb_general_stages = playbooks_arch.get("general", {}).get("stages", {})
        stage_shield_tags = cfg.playbooks_cfg.get("stage_shield_tags", {})

        local_picks_total = 0
        for stage_id, st_spec in intent.stage_plan.items():
            picks = stage_picks_map[stage_id]
            local_picks_total += len(picks)
            if picks:
                built_stages.append(
                    RelayStagePlan(
                        stage_id=stage_id,
                        stage_label=stage_labels.get(stage_id, stage_id.upper()),
                        implicit_why=st_spec.get("implicit_why", ""),
                        handoff_contract=stage_handoffs.get(stage_id, "Verified stage artifact"),
                        swarm_owner=_SWARM_STAGE_OWNER.get(stage_id, "Lead Architect"),
                        specialists=picks,
                        builtin_checklist=[],
                    )
                )
            else:
                weak_stages.append(stage_id)
                fallback_rules = list(
                    pb_stages.get(stage_id) or pb_general_stages.get(stage_id) or []
                )
                if not fallback_rules and st_spec.get("implicit_why"):
                    fallback_rules = [st_spec["implicit_why"]]
                built_stages.append(
                    RelayStagePlan(
                        stage_id=stage_id,
                        stage_label=stage_labels.get(stage_id, stage_id.upper()),
                        implicit_why=st_spec.get("implicit_why", ""),
                        handoff_contract=stage_handoffs.get(stage_id, "Verified stage artifact"),
                        swarm_owner=_SWARM_STAGE_OWNER.get(stage_id, "Lead Architect"),
                        specialists=[],
                        builtin_checklist=fallback_rules[:2],
                    )
                )

        zero_skill_fallback = local_picks_total == 0
        shield_tags: list[str] = list(pb_spec.get("shield_tags", []))
        if not shield_tags:
            shield_tags = [
                str(stage_shield_tags.get(st.stage_id, st.stage_id.title()))
                for st in built_stages
            ]
        shield_tags = shield_tags[:4]

        # Build 1-2 Proactive "Hype / Surprise" Level-Up Upgrades
        hype_list: list[HypeSuggestion] = []
        for hq in intent.hype_queries:
            if len(hype_list) >= max_hype:
                break
            hcands = db.search_fts_tdwa(hq["query"], limit=15)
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

        # Attach Taste & Brand Memory only when task involves creative/UI/video/story domains
        creative_overlap = bool(
            set(intent.active_domains)
            & {"design-ui", "typography", "video-motion", "storytelling", "3d-game"}
        )
        taste_locks = env.taste_files if creative_overlap else []

        gaps = _detect_gaps(intent, env, all_slugs, chosen_missing_tools, weak_stages, cfg)
        total_raw = db.total_raw_files() or sync_stats.total_files_found

        res = AdviseResult(
            activated=True,
            triage_reason=intent.triage_reason,
            profile=prof_key,
            resolved_mode=resolved_mode,
            mode_label=mode_label,
            interaction_mode=interaction_mode,
            lane=intent.lane,
            stop_after_stage=intent.stop_after_stage,
            override_control=intent.override_control,
            zero_skill_fallback=zero_skill_fallback,
            plain_summaries=plain_summaries,
            swarm_split=swarm_split,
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
        )
        _append_eval_trace(cfg, res)
        return res
    finally:
        db.close()
