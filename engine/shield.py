"""Auto Skill v3.0 Zero-Skill Cold-Start Shield, Built-in SOP Blueprints & Gap Engine (`shield.py`).

Ensures Day-0 users with `0` local skills installed still receive studio-grade SOP blueprints
and Beginner Shield essentials on Lane 2 Full Studio Relays, plus a quiet post-task tip
pointing to `auto-skill gaps`. On Lane 1 Quick Pass, keeps overhead at zero (no Beginner Shield).
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any

from .config_loader import AppConfig
from .env_probe import EnvSnapshot
from .triage import IntentAnalysis

SWARM_STAGE_OWNER: dict[str, str] = {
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
class GapRecommendation:
    id: str
    kind: str
    title: str
    why: str
    install_command: str


def build_stages_and_shield(
    intent: IntentAnalysis,
    stage_picks_map: dict[str, list[RankedSpecialist]],
    cfg: AppConfig,
    include_shield: bool = True,
) -> tuple[list[RelayStagePlan], list[str], bool, list[str], str]:
    """Assemble final stage plans, Beginner Shield tags, and Zero-Skill Cold-Start fallback."""
    taxonomy = cfg.taxonomy_cfg
    stage_labels: dict[str, str] = taxonomy.get("stage_labels", {})
    stage_handoffs: dict[str, str] = taxonomy.get("stage_handoffs", {})

    # Lane 1 — Quick Pass: max 1 skill, NO Beginner Shield, NO 6-stage relay
    if intent.lane_id == 1:
        picks = stage_picks_map.get("build", [])[:1]
        zero_skill = len(picks) == 0
        quick_stage = RelayStagePlan(
            stage_id="build",
            stage_label="Quick Pass — Targeted Single-Step Execution",
            implicit_why="Focused single-step edit without multi-stage overhead",
            handoff_contract="Verified targeted change",
            swarm_owner="Fast Coder Worker / Lead",
            specialists=picks,
            builtin_checklist=(
                ["Apply the requested single-step edit cleanly and verify no regressions."]
                if zero_skill
                else []
            ),
        )
        return [quick_stage], [], zero_skill, (["build"] if zero_skill else []), ""

    # Lane 2 — Full Studio Relay
    playbooks_arch = cfg.playbooks_cfg.get("archetypes", {})
    pb_spec = playbooks_arch.get(intent.archetype_id) or playbooks_arch.get("general", {})
    pb_stages = pb_spec.get("stages", {})
    pb_general_stages = playbooks_arch.get("general", {}).get("stages", {})
    stage_shield_tags = cfg.playbooks_cfg.get("stage_shield_tags", {})

    built_stages: list[RelayStagePlan] = []
    weak_stages: list[str] = []
    local_picks_total = 0

    for stage_id, st_spec in intent.stage_plan.items():
        picks = stage_picks_map.get(stage_id, [])
        local_picks_total += len(picks)
        if picks:
            built_stages.append(
                RelayStagePlan(
                    stage_id=stage_id,
                    stage_label=stage_labels.get(stage_id, stage_id.upper()),
                    implicit_why=st_spec.get("implicit_why", ""),
                    handoff_contract=stage_handoffs.get(stage_id, "Verified stage artifact"),
                    swarm_owner=SWARM_STAGE_OWNER.get(stage_id, "Lead Architect"),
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
                    swarm_owner=SWARM_STAGE_OWNER.get(stage_id, "Lead Architect"),
                    specialists=[],
                    builtin_checklist=fallback_rules[:2],
                )
            )

    zero_skill_fallback = local_picks_total == 0

    shield_tags: list[str] = []
    if include_shield or zero_skill_fallback:
        shield_tags = list(pb_spec.get("shield_tags", []))
        if not shield_tags:
            shield_tags = [
                str(stage_shield_tags.get(st.stage_id, st.stage_id.title()))
                for st in built_stages
            ]
        # Filter out negated domain tags if user explicitly opted out (e.g., "skip security audit")
        if "security" in intent.negated_domains:
            shield_tags = [t for t in shield_tags if "auth" not in t.lower() and "secret" not in t.lower() and "security" not in t.lower()]
        shield_tags = shield_tags[:4]

    zero_skill_tip = ""
    if zero_skill_fallback:
        goal_hint = (intent.active_domains[0] if intent.active_domains else "project").replace("-", " ")
        zero_skill_tip = (
            f'Tip: Run `auto-skill gaps "{goal_hint}"` anytime to see optional specialist skill packs for this workflow.'
        )

    return built_stages, shield_tags, zero_skill_fallback, weak_stages, zero_skill_tip


def detect_market_gaps(
    intent: IntentAnalysis,
    env: EnvSnapshot,
    all_slugs: set[str],
    chosen_missing_tools: set[str],
    weak_stages: list[str],
    cfg: AppConfig,
) -> list[GapRecommendation]:
    """Recommend missing CLI binaries or curated market skill packs for active domains."""
    if intent.lane_id == 1:
        return []

    is_win = os.name == "nt"
    gaps: list[GapRecommendation] = []
    seen_ids: set[str] = set()
    active_set = set(intent.active_domains)
    prompt_low = (intent.cleaned_prompt or intent.prompt).lower()

    for item in cfg.profiles_cfg.get("market_catalog", []):
        cid = str(item.get("id", ""))
        kind = str(item.get("kind", "tool"))
        dom = str(item.get("domain", ""))

        if kind == "tool":
            binary = str(item.get("binary", ""))
            need_binary = (
                binary in chosen_missing_tools
                or (dom in active_set and not env.binaries.get(binary, False) and binary != "blender")
                or (binary == "blender" and "blender" in prompt_low and not env.binaries.get("blender", False))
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
