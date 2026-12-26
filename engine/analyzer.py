"""Proactive Triage Gate & Implicit Requirement Expander ("Beginner Shield").

Implements Proactive Agent (arXiv:2410.12361) intervention calibration (staying
silent on trivial prompts) and PPP (arXiv:2511.02208) implicit requirement recovery.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .config_loader import AppConfig
from .env_probe import ProjectDNA

_WORD_RE = re.compile(r"[a-z0-9+#.-]+")

_TRIVIAL_EXACT = frozenset(
    {
        "hi", "hey", "hello", "yo", "sup", "thanks", "thank you", "thx", "ok",
        "okay", "cool", "nice", "yes", "yep", "no", "nope", "go", "proceed",
        "continue", "done", "status", "git status", "help", "clear", "exit",
        "quit", "ping", "test",
    }
)

_TRIVIAL_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^(what|who|when|where)\s+(is|are|was|were)\s+[a-z0-9\s?]{1,35}$"),
    re.compile(r"^fix\s+(the\s+)?(typo|spelling|indent|indentation|whitespace|semicolon)\b"),
    re.compile(r"^rename\s+(variable|function|file|var)\s+\S+\s+to\s+\S+$"),
    re.compile(r"^(run|check|show)\s+(git\s+)?(status|diff|log|branch|version)\b"),
    re.compile(r"^bump\s+version\b"),
)

_ACTION_VERBS = frozenset(
    {
        "build", "make", "create", "design", "redesign", "edit", "animate",
        "render", "cut", "mix", "remake", "clone", "reverse", "implement",
        "develop", "architect", "optimize", "upgrade", "improve", "polish",
        "audit", "secure", "deploy", "export", "ship", "automate", "generate",
        "transcribe", "caption", "master", "refactor", "convert", "turn",
        "fix", "add", "setup", "configure", "plan", "storyboard",
    }
)

_CONTEXT_TARGET_WORDS = frozenset({"this", "current", "existing", "here", "our", "project", "repo", "site", "page", "app", "ui"})
_UPGRADE_INTENT_WORDS = frozenset(
    {
        "better", "premium", "professional", "upgrade", "improve", "polish",
        "redesign", "modern", "modernize", "clean", "level", "pop", "insane",
        "stunning", "fix", "audit", "refactor",
    }
)

_REDESIGN_CUES: tuple[str, ...] = (
    "redesign",
    "upgrade existing",
    "improve existing",
    "existing website",
    "existing app",
    "current ui",
    "audit ui",
    "polish this site",
    "make this look",
)


_SKIP_SHIELD_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(skip\s+shield|no\s+shield|raw\s+mode|bypass\s+auto[- ]?skill|disable\s+shield)\b"),
)

_STOP_AFTER_RE = re.compile(
    r"\b(?:stop\s+after|review\s+after|pause\s+after)\s+(plan|design|build|polish|security)\b"
    r"|\b(plan|design)\s+only\b"
)

_QUICK_PASS_CUES: tuple[str, ...] = (
    "add a button",
    "add dark mode",
    "dark mode toggle",
    "fix the ",
    "fix bug",
    "write unit test",
    "add unit test",
    "compress this",
    "convert this",
    "trim this",
    "extract audio",
    "extract frame",
    "quick tweak",
    "small tweak",
)


@dataclass
class IntentAnalysis:
    should_activate: bool
    triage_reason: str
    prompt: str
    active_domains: list[str]
    archetype_id: str
    archetype_label: str
    stage_plan: dict[str, dict[str, str]]
    hype_queries: list[dict[str, str]]
    is_redesign: bool
    explicit_mentions: list[str] = field(default_factory=list)
    lane: str = "Full Relay"
    stop_after_stage: str = ""
    override_control: str = ""


def analyze_intent(
    prompt: str,
    cfg: AppConfig,
    project_dna: ProjectDNA,
    include_implicit_stages: bool = True,
) -> IntentAnalysis:
    clean = " ".join(prompt.strip().split())
    low = clean.lower().rstrip("!.?")

    if not low or len(low) < 3 or low in _TRIVIAL_EXACT:
        return IntentAnalysis(
            should_activate=False,
            triage_reason="Trivial greeting or acknowledgement — staying silent (0 token overhead).",
            prompt=clean,
            active_domains=[],
            archetype_id="",
            archetype_label="",
            stage_plan={},
            hype_queries=[],
            is_redesign=False,
        )

    for pat in _SKIP_SHIELD_PATTERNS:
        if pat.search(low):
            return IntentAnalysis(
                should_activate=False,
                triage_reason="User requested raw mode (skip shield) — staying silent.",
                prompt=clean,
                active_domains=[],
                archetype_id="",
                archetype_label="",
                stage_plan={},
                hype_queries=[],
                is_redesign=False,
                override_control="skip_shield",
            )

    stop_after_stage = ""
    m_stop = _STOP_AFTER_RE.search(low)
    if m_stop:
        stop_after_stage = (m_stop.group(1) or m_stop.group(2) or "").strip().lower()

    for pat in _TRIVIAL_PATTERNS:
        if pat.search(low):
            return IntentAnalysis(
                should_activate=False,
                triage_reason="Single-step factual/typo micro-task — no specialist relay needed.",
                prompt=clean,
                active_domains=[],
                archetype_id="",
                archetype_label="",
                stage_plan={},
                hype_queries=[],
                is_redesign=False,
            )

    words = _WORD_RE.findall(low)
    word_set = set(words)
    has_action = any(w in _ACTION_VERBS for w in words)
    is_vague_upgrade = bool(word_set & _CONTEXT_TARGET_WORDS) and bool(word_set & _UPGRADE_INTENT_WORDS)

    # Score domains from prompt
    taxonomy = cfg.taxonomy_cfg
    domains_cfg: dict[str, Any] = taxonomy.get("domains", {})
    gated_domains = set(taxonomy.get("gated_domains", []))

    domain_scores: dict[str, float] = {}
    explicit_mentions: list[str] = []

    for dom, spec in domains_cfg.items():
        sc = 0.0
        for kw in spec.get("keywords", []):
            kw_l = kw.lower()
            if len(kw_l) <= 3:
                hit = bool(re.search(rf"\b{re.escape(kw_l)}\b", low))
            else:
                hit = kw_l in low
            if hit:
                sc += 3.0 if " " in kw_l else 2.0
                if len(kw_l) >= 4:
                    explicit_mentions.append(kw_l)
        for syn in spec.get("synonyms", []):
            if syn.lower() in low:
                sc += 2.5

        if dom in gated_domains and sc < 2.0:
            continue
        if sc > 0:
            domain_scores[dom] = sc

    # Fold in Project DNA when prompt is contextual/vague or references current project
    if is_vague_upgrade or not domain_scores or any(w in low for w in ("this", "current", "here", "project", "repo")):
        for d in project_dna.inferred_domains:
            if d not in gated_domains or d in domain_scores:
                domain_scores[d] = domain_scores.get(d, 0.0) + (2.5 if is_vague_upgrade else 1.2)

    # Pure short question without domain build intent -> stay silent
    is_pure_question = (
        low.startswith(("what ", "why ", "explain ", "tell me what ", "how does "))
        and not has_action
        and len(words) <= 14
    )
    if is_pure_question or (len(words) <= 3 and not domain_scores and not has_action):
        return IntentAnalysis(
            should_activate=False,
            triage_reason="Informational question without build/creative action — staying silent.",
            prompt=clean,
            active_domains=[],
            archetype_id="",
            archetype_label="",
            stage_plan={},
            hype_queries=[],
            is_redesign=False,
        )

    if not domain_scores:
        if has_action and len(words) >= 4:
            domain_scores["engineering"] = 1.5
        else:
            return IntentAnalysis(
                should_activate=False,
                triage_reason="No actionable build/design/media domain detected — staying silent.",
                prompt=clean,
                active_domains=[],
                archetype_id="",
                archetype_label="",
                stage_plan={},
                hype_queries=[],
                is_redesign=False,
            )

    ranked_domains = [
        d for d, _ in sorted(domain_scores.items(), key=lambda kv: kv[1], reverse=True)
    ]

    # Match SOP Archetype Blueprint(s)
    archetypes: dict[str, Any] = taxonomy.get("archetypes", {})
    arch_scores: dict[str, float] = {}
    for aid, aspec in archetypes.items():
        asc = 0.0
        for trig in aspec.get("triggers", []):
            tl = trig.lower()
            if len(tl) <= 3:
                if re.search(rf"\b{re.escape(tl)}\b", low):
                    asc += 3.5
            elif tl in low:
                asc += 4.0 if " " in tl else 2.5
        for adom in aspec.get("domains", []):
            if adom in domain_scores:
                asc += min(2.0, domain_scores[adom] * 0.45)
        if asc > 0:
            arch_scores[aid] = asc

    # Stack hint tie-breakers from ProjectDNA
    if "flutter" in project_dna.detected_stacks and is_vague_upgrade:
        arch_scores["mobile_flutter_app"] = arch_scores.get("mobile_flutter_app", 0.0) + 5.0
    elif ("remotion" in project_dna.detected_stacks or "hyperframes" in project_dna.detected_stacks) and is_vague_upgrade:
        arch_scores["short_video_reel"] = arch_scores.get("short_video_reel", 0.0) + 5.0
    elif "web-frontend" in project_dna.detected_stacks and is_vague_upgrade:
        arch_scores["web_app_saas"] = arch_scores.get("web_app_saas", 0.0) + 6.0

    is_redesign = any(cue in low for cue in _REDESIGN_CUES) or (
        is_vague_upgrade and project_dna.has_existing_ui
    )

    stages_order: list[str] = taxonomy.get(
        "stages_order", ["plan", "design", "build", "polish", "security", "qa"]
    )
    stage_plan: dict[str, dict[str, str]] = {}
    hype_queries: list[dict[str, str]] = []
    active_domains = list(ranked_domains[:4])

    if arch_scores:
        best_arch_ids = [
            k for k, _ in sorted(arch_scores.items(), key=lambda kv: kv[1], reverse=True)
        ]
        primary_id = best_arch_ids[0]
        primary_spec = archetypes[primary_id]
        archetype_label = str(primary_spec.get("label", primary_id))

        # Merge secondary archetype ONLY when the prompt explicitly joins two deliverables
        # ("... and turn it into ...", "... plus a ...", "... with a launch video") — prevents
        # video topic nouns ("reel ABOUT AI agents") from triggering an unrelated build pipeline!
        has_multi_deliverable_conj = any(
            c in low for c in (" and ", " plus ", " also ", " then ", " along with ")
        )
        selected_specs = [primary_spec]
        if (
            has_multi_deliverable_conj
            and len(best_arch_ids) >= 2
            and arch_scores[best_arch_ids[1]] >= arch_scores[primary_id] * 0.75
        ):
            sec_spec = archetypes[best_arch_ids[1]]
            selected_specs.append(sec_spec)
            archetype_label = f"{primary_spec['label']} + {sec_spec['label']}"

        for sp in selected_specs:
            for d in sp.get("domains", []):
                if d not in active_domains:
                    active_domains.append(d)
            for hq in sp.get("hype_queries", []):
                if hq not in hype_queries:
                    hype_queries.append(hq)

        for stg in stages_order:
            combined_q: list[str] = []
            combined_why: list[str] = []
            for sp in selected_specs:
                st_obj = sp.get("stages", {}).get(stg)
                if st_obj:
                    combined_q.append(str(st_obj.get("query", "")))
                    combined_why.append(str(st_obj.get("implicit_why", "")))
            if combined_q:
                if not include_implicit_stages and stg in ("plan", "polish", "security"):
                    # In lean mode, keep build + design/qa unless explicitly requested
                    if stg == "security" and "security" not in domain_scores:
                        continue
                    if stg == "plan" and "storytelling" not in domain_scores:
                        continue
                stage_plan[stg] = {
                    "query": " ".join(combined_q).strip(),
                    "implicit_why": " | ".join(dict.fromkeys(combined_why)),
                }
    else:
        # Dynamic fallback blueprint for specialized domains (e.g., bio-science, robotics, pure backend)
        primary_id = f"custom_{active_domains[0]}"
        archetype_label = f"Specialist Pipeline ({', '.join(active_domains[:3])})"
        stage_plan["plan"] = {
            "query": f"{clean} architecture planning overview",
            "implicit_why": "Lock approach and data/tool contracts before execution",
        }
        stage_plan["build"] = {
            "query": clean,
            "implicit_why": "Execute core domain specialist workflow",
        }
        if include_implicit_stages:
            stage_plan["qa"] = {
                "query": f"{clean} test verify audit qa review",
                "implicit_why": "Verify output accuracy and edge cases before delivery",
            }

    # Dual-Lane Routing: Quick Pass (focused small edit) vs Full Relay (end-to-end build/creative)
    lane = "Full Relay"
    is_quick_pass = (
        any(q in low for q in _QUICK_PASS_CUES)
        and len(words) <= 14
        and not stop_after_stage
    )
    if is_quick_pass and len(stage_plan) > 2:
        lane = "Quick Pass"
        quick_keep = [s for s in ("design", "build", "qa") if s in stage_plan]
        if len(quick_keep) < 2:
            quick_keep = list(stage_plan.keys())[:2]
        stage_plan = {k: stage_plan[k] for k in quick_keep}

    # Honor explicit user brake pedal ("stop after Plan" / "stop after Design" / "plan only")
    if stop_after_stage and stop_after_stage in stage_plan:
        truncated: dict[str, dict[str, str]] = {}
        for k, v in stage_plan.items():
            truncated[k] = v
            if k == stop_after_stage:
                break
        stage_plan = truncated

    return IntentAnalysis(
        should_activate=True,
        triage_reason=f"Matched {archetype_label}",
        prompt=clean,
        active_domains=active_domains[:6],
        archetype_id=primary_id,
        archetype_label=archetype_label,
        stage_plan=stage_plan,
        hype_queries=hype_queries,
        is_redesign=is_redesign,
        explicit_mentions=sorted(set(explicit_mentions)),
        lane=lane,
        stop_after_stage=stop_after_stage,
        override_control=f"stop_after:{stop_after_stage}" if stop_after_stage else "",
    )
