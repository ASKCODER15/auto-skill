"""Auto Skill v3.0 Mode-Aware Glass-Box Receipt & Relay Formatter (`receipt.py`).

Renders transparent, human-controllable routing receipts across the 3 Human Modes:
- `Guide` Mode: Full 4-line Glass-Box Receipt + Beginner Shield + plain-English clarity.
- `Ship`  Mode: Fast, quiet 1-line compact receipt + lean specialist pointers.
- `Auto`  Mode: Full 4-line Glass-Box Receipt + autonomous Specialist Relay + 2-lane Level-Up upgrades.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .router import AdviseResult


def _clean_summary(text: str, limit: int = 120) -> str:
    s = " ".join(text.split())
    if len(s) <= limit:
        return s
    cut = s[:limit].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return (cut or s[:limit]) + "…"


def format_glassbox_receipt(res: AdviseResult) -> str:
    """Emit mode-aware Glass-Box Receipt (1-line compact for Ship Mode; full receipt for Guide/Auto)."""
    picked_slugs = [sp.slug for st in res.stages for sp in st.specialists]
    if picked_slugs:
        if len(picked_slugs) <= 6:
            skills_line = ", ".join(picked_slugs)
        else:
            skills_line = ", ".join(picked_slugs[:5]) + f", …, {picked_slugs[-1]} (+{len(picked_slugs) - 6})"
    else:
        skills_line = f"0 local skills -> Built-in {res.archetype_label}"

    stop_note = f" | Stopping after {res.stop_after_stage.title()}" if res.stop_after_stage else ""
    taste_note = f" | Taste: {len(res.taste_locks)} locked" if res.taste_locks else ""

    # Ship Mode (or Lane 1 Quick Pass in Ship Mode): ultra-fast 1-line compact receipt
    if res.resolved_mode == "ship":
        return (
            f"⚡ Auto Skill [{res.mode_label}] • {res.elapsed_ms:.1f}ms • "
            f"{res.archetype_label} ({res.lane}{stop_note}{taste_note}) -> {skills_line}"
        )

    # Lane 1 Quick Pass (max 1 skill, no Beginner Shield)
    if res.lane_id == 1:
        lines = [
            f"⚡ Auto Skill [{res.mode_label}] • Routed in {res.elapsed_ms:.1f}ms ({res.unique_skills_indexed} skills indexed)",
            f"• Goal: {res.archetype_label} ({res.lane})",
            f"• Skills: {skills_line}",
            '• Controls: Reply "skip shield" for raw mode.',
        ]
        return "\n".join(lines)

    # Full 4-Line Glass-Box Receipt (Guide Mode & Auto Mode on Lane 2)
    shield_line = ", ".join(res.shield_added[:4]) if res.shield_added else "Standard QA Guardrails"
    first_stage_name = "Plan"
    if res.stages:
        sid0 = getattr(res.stages[0], "stage_id", "") or ""
        first_stage_name = sid0.title() if sid0 else "Plan"
    lines = [
        f"⚡ Auto Skill [{res.mode_label}] • Routed in {res.elapsed_ms:.1f}ms ({res.unique_skills_indexed} skills indexed)",
        f"• Goal: {res.archetype_label} ({res.lane}{stop_note}{taste_note})",
        f"• Skills: {skills_line}",
        f"• Shield Added: {shield_line}",
        f'• Controls: Reply "skip shield" for raw mode, or "stop after {first_stage_name}" to review first.',
    ]
    return "\n".join(lines)


def format_advise_markdown(res: AdviseResult) -> str:
    """Format full actionable agent brief (Receipt + Relay + Hype Upgrades + Zero-Skill Tip)."""
    if not res.activated:
        return ""

    lines: list[str] = [format_glassbox_receipt(res), ""]

    # Lane 2 quick-start pointer to first ready specialist
    if res.lane_id != 1 and res.stages:
        first_ready = None
        for st_p in res.stages:
            for sp_p in st_p.specialists:
                if not sp_p.missing_tools:
                    first_ready = sp_p
                    break
            if first_ready is not None:
                break
        if first_ready is not None:
            lines.append(f"▶ Start: {first_ready.slug} -> {first_ready.path}")

    # Lane 1 — Quick Pass: lean single-skill pointer, zero 6-stage relay or shield bloat
    if res.lane_id == 1:
        st = res.stages[0] if res.stages else None
        if st and st.specialists:
            sp = st.specialists[0]
            warn = f" [MISSING: {','.join(sp.missing_tools)}]" if sp.missing_tools else ""
            lines.append(f"QUICK PASS SPECIALIST (Load at most 1 SKILL.md and apply targeted change):")
            lines.append(f"  * {sp.slug} [{sp.score:.2f}]{warn}: {sp.path}")
        elif st and st.builtin_checklist:
            lines.append(f"QUICK PASS: {st.builtin_checklist[0]}")
        lines.append("\nDIRECTOR RULE: Show the compact Auto Skill receipt above and apply the targeted edit directly.")
        return "\n".join(lines)

    meta_parts: list[str] = [f"DOMAINS: {', '.join(res.active_domains)}"]
    if res.detected_stacks:
        meta_parts.append(f"PROJECT: {', '.join(res.detected_stacks)}")
    if res.ready_tools:
        meta_parts.append(f"TOOLS: {', '.join(res.ready_tools[:8])}")
    lines.append(" | ".join(meta_parts))

    if res.taste_locks:
        lines.append("TASTE LOCK (Read before styling/editing):")
        for tf in res.taste_locks[:2]:
            lines.append(f"  - {tf}")

    lines.append("")
    if res.zero_skill_fallback:
        lines.append("ZERO-SKILL SHIELD RELAY (No matching local SKILL.md yet — follow built-in pro checklists stage-by-stage):")
    else:
        lines.append("SPECIALIST RELAY (Load ONLY active stage SKILL.md -> complete handoff -> next stage):")

    show_summaries = res.plain_summaries or res.resolved_mode == "guide"
    for st in res.stages:
        owner_tag = f" [{st.swarm_owner}]" if res.swarm_split else ""
        lines.append(f"- {st.stage_label}{owner_tag}")
        if st.specialists:
            for sp in st.specialists:
                warn = f" [MISSING: {','.join(sp.missing_tools)}]" if sp.missing_tools else ""
                role_note = f" ({_clean_summary(sp.summary, 120)})" if show_summaries and sp.summary else ""
                lines.append(f"  * {sp.slug} [{sp.score:.2f}]{warn}: {sp.path}{role_note}")
        else:
            for rule in st.builtin_checklist:
                lines.append(f"  * [Built-In Shield] {rule}")
        lines.append(f"  > Out: {st.handoff_contract}")

    if res.hype_upgrades and res.resolved_mode != "ship":
        lines.append("\nLEVEL-UP UPGRADES (Proactively offer 1-2 to user):")
        for hp in res.hype_upgrades:
            lines.append(f"  + {hp.slug} [{hp.score:.2f}]: {hp.pitch} ({hp.path})")

    if res.gaps and res.resolved_mode != "ship":
        lines.append("\nGAPS & MARKET RECOMMENDATIONS:")
        for gp in res.gaps:
            lines.append(f"  ! [{gp.kind}] {gp.title}: {gp.why}")
            lines.append(f"    Install: {gp.install_command}")

    if res.zero_skill_tip:
        lines.append(f"\nPOST-TASK TIP (Mention quietly at the end): {res.zero_skill_tip}")

    if res.stop_after_stage:
        lines.append(
            f"\nDIRECTOR RULE: Show the Auto Skill receipt above, execute up through '{res.stop_after_stage.title()}', then PAUSE for user approval."
        )
    elif res.resolved_mode == "ship":
        lines.append(
            "\nDIRECTOR RULE: Show the 1-line Ship Mode receipt above, then execute each stage directly and verify QA with zero filler."
        )
    elif res.resolved_mode == "auto":
        lines.append(
            "\nDIRECTOR RULE: Show the 4-line Auto Mode receipt above, execute the full Specialist Relay autonomously with final QA proof, and surface the Level-Up upgrades."
        )
    else:
        lines.append(
            "\nDIRECTOR RULE: Show the 4-line Guide Mode receipt above, briefly explain the plan in plain English, offer the 1-2 Level-Up upgrade(s), and execute stage-by-stage with final QA proof."
        )

    return "\n".join(lines)
