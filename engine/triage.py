"""Auto Skill v3.0 3-Lane Triage Gate + Read-Only Question Guard (`triage.py`).

Routes preprocessed prompts into 3 crisp lanes:
- Lane 0 — Silent (`0` tokens, `<1 ms`): Greetings, thanks, single-line git/typo checks,
  `skip shield` overrides, AND Read-Only / Explanation-Only questions without build/edit verbs.
- Lane 1 — Quick Pass (max 1 specialist skill, no Beginner Shield, no 6-stage relay):
  Small, targeted single-step edits ("change this button to blue", "add dark mode toggle").
- Lane 2 — Full Studio Relay (Beginner Shield + stage-bounded Specialist Relay):
  Multi-step builds, creative production, architecture, audits, or open-ended 1-line prompts.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field
from typing import Any

from .config_loader import AppConfig
from .env_probe import ProjectDNA
from .preprocess import PreprocessedPrompt, preprocess_prompt

_WORD_RE = re.compile(r"[a-z0-9+#.-]+")

_TRIVIAL_EXACT = frozenset(
    {
        "hi", "hey", "hello", "yo", "sup", "thanks", "thank you", "thx", "ok",
        "okay", "cool", "nice", "yes", "yep", "no", "nope", "go", "proceed",
        "continue", "done", "status", "git status", "git branch", "git diff",
        "git log", "help", "clear", "exit", "quit", "ping", "test", "approved",
        "lgtm", "sounds good", "sounds great", "cool, go ahead", "go ahead",
    }
)

_TRIVIAL_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^(what|who|when|where)\s+(is|are|was|were)\s+[a-z0-9\s?-]{1,40}$"),
    re.compile(r"^fix\s+(the\s+|this\s+)?(typo|spelling|indent|indentation|whitespace|semicolon)\b"),
    re.compile(r"^rename\s+(variable|function|file|var)\s+\S+\s+to\s+\S+$"),
    re.compile(r"^(?:(?:run|check|show)\s+)?git\s+(status|diff|log|branch|show|version)\b"),
    re.compile(r"^run\s+(?:npm|pnpm|yarn|pytest|cargo|go)\s+test\b"),
    re.compile(r"^(?:sounds\s+(?:good|great|cool|awesome)|cool[,\s]+go\s+ahead)\b"),
    re.compile(r"^bump\s+version\b"),
)

_SKIP_SHIELD_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?<!don't\s)(?<!do not\s)(?<!never\s)\b(skip\s+shield|no\s+shield|raw\s+mode|bypass\s+auto[- ]?skill|disable\s+shield)\b"),
)

_STOP_AFTER_RE = re.compile(
    r"\b(?:stop\s+after|review\s+after|pause\s+after)\s+(plan|design|build|polish|security|qa)\b"
    r"|\b(plan|design)\s+only\b"
)

# Read-only / explanation-only question openers (checked against scrubbed positive prompt)
_READ_ONLY_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^(?:please\s+)?(?:just\s+|only\s+)?tell\s+me\s+(?:why|how|what|where|when|if|whether)\b"),
    re.compile(r"^(?:please\s+)?(?:just\s+|only\s+)?explain\b"),
    re.compile(r"^(?:please\s+)?(?:just\s+|only\s+)?(?:why|what|how)\s+(?:is|are|was|were|does|do|did|would|can|could|should)\b"),
    re.compile(r"^(?:please\s+)?(?:can|could)\s+you\s+(?:just\s+)?(?:explain|tell\s+me|describe|walk\s+me\s+through)\b"),
    re.compile(r"^(?:please\s+)?help\s+me\s+understand\b"),
    re.compile(r"^(?:please\s+)?(?:just\s+)?(?:summarize|describe|show\s+me\s+why)\b"),
)

_ACTION_VERBS = frozenset(
    {
        "build", "make", "create", "design", "redesign", "edit", "animate",
        "render", "cut", "mix", "remake", "clone", "reverse", "implement",
        "develop", "architect", "optimize", "upgrade", "improve", "polish",
        "audit", "secure", "deploy", "export", "ship", "automate", "generate",
        "transcribe", "caption", "master", "refactor", "convert", "turn",
        "fix", "add", "setup", "configure", "plan", "storyboard", "change",
        "update", "replace", "write", "scaffold", "migrate",
        "center", "hide", "show", "increase", "decrease", "remove", "trim",
        "model", "sculpt", "rig",
    }
)

_CONTEXT_TARGET_WORDS = frozenset(
    {"this", "it", "current", "existing", "here", "our", "project", "repo", "site", "page", "app", "ui"}
)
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

# Lane 1 — Quick Pass patterns: targeted single-step tweaks (max 1 skill, no 6-stage relay)
_LANE1_QUICK_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^(?:please\s+)?(?:change|set|make|update|turn|center|hide|show|increase|decrease)\s+(?:(?:this|the|my|our|a|an)\s+)?(?:[a-z0-9+#.-]+\s+){0,2}(?:button|border|text|font|icon|badge|header|navbar|footer|sidebar|div|modal|title|card|padding|margin|spacing|background|color)\b"),
    re.compile(r"^(?:please\s+)?(?:add|remove)\s+(?:(?:a|an|the|this|unused)\s+)?(?:[a-z0-9+#.-]+\s+){0,2}(?:button|dark\s+mode(?:\s+toggle)?|tooltip|badge|icon|unit\s+test|spinner|copy\s+button|import|hover\s+glow)\b"),
    re.compile(r"^(?:please\s+)?(?:compress|convert|trim|resize|crop|extract\s+audio|extract\s+frame)\s+(?:(?:this|the|my)\s+)?[a-z0-9+#.-]+"),
    re.compile(r"^(?:please\s+)?(?:fix|resolve)\s+(?:(?:this|the|my|our|a|an)\s+)?(?!404\s+not\s+found\s+page\b)(?:[a-z0-9+#.-]+\s+){0,3}(?:button|overflow|padding|alignment|timeout|timeouts|query|import|lint|warning|bug|layout|typeerror|link|z-index|error|issue|login)\b"),
    re.compile(r"\b(?:button|navbar|footer|sidebar|border|padding|margin|spacing)\b.*\b(?:color|blue|red|green|dark|bigger|smaller|center|hide|kar\s+de|kar\s+do)\b"),
    re.compile(r"\b(?:login|form|css|ui)\s+bug\b.*\b(?:fix|kar\s+de|kar\s+do)\b|\bfix\s+(?:the\s+)?(?:login|ui|css|button)\s+bug\b"),
    re.compile(r"\b(?:quick\s+tweak|small\s+tweak|minor\s+change|one[- ]line\s+fix)\b"),
)

# Multi-deliverable / full-project nouns that should stay in Lane 2 Full Studio Relay
_FULL_STUDIO_NOUNS = frozenset(
    {
        "website", "landing", "saas", "platform", "application", "dashboard",
        "ecommerce", "store", "reel", "shorts", "showreel", "film", "campaign",
        "handbook", "architecture", "pipeline", "game", "showcase",
    }
)

# Cache compiled boundary patterns for taxonomy keywords across warm calls
_KW_REGEX_CACHE: dict[str, re.Pattern[str]] = {}
_FUZZY_VOCAB_CACHE: dict[int, tuple[tuple[str, ...], dict[str, str]]] = {}


def _get_fuzzy_vocab(domains_cfg: dict[str, Any]) -> tuple[tuple[str, ...], dict[str, str]]:
    """Build cached single-word vocabulary (len >= 4) mapping keywords -> domain for strict typo rescue."""
    key = id(domains_cfg)
    cached = _FUZZY_VOCAB_CACHE.get(key)
    if cached is not None:
        return cached
    word_to_dom: dict[str, str] = {}
    for dom, spec in domains_cfg.items():
        for kw in list(spec.get("keywords", [])) + list(spec.get("synonyms", [])):
            kw_l = kw.lower().strip()
            if " " not in kw_l and len(kw_l) >= 4 and kw_l.isalpha():
                word_to_dom.setdefault(kw_l, dom)
    vocab = tuple(sorted(set(word_to_dom.keys()) | {v for v in _ACTION_VERBS if len(v) >= 4}))
    res = (vocab, word_to_dom)
    _FUZZY_VOCAB_CACHE[key] = res
    return res


def _kw_matches(kw_low: str, text_low: str) -> bool:
    """Boundary-safe keyword match preventing substring collisions ('plan' in 'explanation', 'game' in 'endgame')."""
    if kw_low not in text_low:
        return False
    pat = _KW_REGEX_CACHE.get(kw_low)
    if pat is None:
        # Allow simple plural 's'/'es' suffix on words >= 4 chars while enforcing left/right word boundaries
        escaped = re.escape(kw_low)
        suffix = r"(?:e?s)?" if (len(kw_low) >= 4 and kw_low[-1].isalpha()) else ""
        pat = re.compile(rf"(?<![a-z0-9]){escaped}{suffix}(?![a-z0-9])")
        _KW_REGEX_CACHE[kw_low] = pat
    return bool(pat.search(text_low))


def is_read_only_question(cleaned_prompt: str, has_action: bool) -> bool:
    """Return True if scrubbed prompt is purely explanatory/diagnostic with no imperative build/edit verb."""
    low = " ".join(cleaned_prompt.strip().split()).lower().rstrip("!.?")
    if not low:
        return False
    # Explicit "how to <verb>" / "how do I <verb>" / "explain how to <verb>" are read-only even if they contain an action verb
    if re.match(
        r"^(?:please\s+)?(?:(?:can|could)\s+you\s+)?(?:explain|tell\s+me|walk\s+me\s+through)\s+how\s+to\b"
        r"|^(?:please\s+)?how\s+(?:do|can|should|would)\s+i\b",
        low,
    ):
        return True
    if has_action:
        return False
    return any(pat.search(low) for pat in _READ_ONLY_PATTERNS)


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
    lane_id: int = 2
    stop_after_stage: str = ""
    override_control: str = ""
    cleaned_prompt: str = ""
    negated_terms: list[str] = field(default_factory=list)
    negated_domains: list[str] = field(default_factory=list)
    expanded_terms: list[str] = field(default_factory=list)
    matched_phrases: list[str] = field(default_factory=list)


def fast_lane0_precheck(prompt: str) -> IntentAnalysis | None:
    """Ultra-fast (<0.4 ms) zero-I/O Lane 0 precheck before touching filesystem or SQLite."""
    clean = " ".join(prompt.strip().split())
    low_raw = clean.lower().rstrip("!.?")

    if not low_raw or len(low_raw) < 3 or low_raw in _TRIVIAL_EXACT:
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
            lane="Silent",
            lane_id=0,
            cleaned_prompt=clean,
        )

    for pat in _SKIP_SHIELD_PATTERNS:
        if pat.search(low_raw):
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
                lane="Silent",
                lane_id=0,
                override_control="skip_shield",
                cleaned_prompt=clean,
            )

    m_stop = _STOP_AFTER_RE.search(low_raw)
    neg_input = _STOP_AFTER_RE.sub(" ", clean) if m_stop else clean
    prep = preprocess_prompt(neg_input)

    if not prep.cleaned_prompt and prep.negated_clauses:
        return IntentAnalysis(
            should_activate=False,
            triage_reason="Prompt contained only negative constraints with no positive action — staying silent.",
            prompt=clean,
            active_domains=[],
            archetype_id="",
            archetype_label="",
            stage_plan={},
            hype_queries=[],
            is_redesign=False,
            lane="Silent",
            lane_id=0,
            cleaned_prompt="",
            negated_terms=prep.negated_terms,
            negated_domains=prep.negated_domains,
        )

    eff = prep.cleaned_prompt or clean
    low = eff.lower().rstrip("!.?")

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
                lane="Silent",
                lane_id=0,
                cleaned_prompt=eff,
                negated_terms=prep.negated_terms,
                negated_domains=prep.negated_domains,
            )

    words = _WORD_RE.findall(low)
    has_action = any(w in _ACTION_VERBS for w in words)

    if is_read_only_question(eff, has_action):
        return IntentAnalysis(
            should_activate=False,
            triage_reason="Read-only explanation/diagnosis question without build/edit action — staying silent.",
            prompt=clean,
            active_domains=[],
            archetype_id="",
            archetype_label="",
            stage_plan={},
            hype_queries=[],
            is_redesign=False,
            lane="Silent",
            lane_id=0,
            cleaned_prompt=eff,
            negated_terms=prep.negated_terms,
            negated_domains=prep.negated_domains,
        )

    return None


def analyze_intent(
    prompt: str,
    cfg: AppConfig,
    project_dna: ProjectDNA,
    include_implicit_stages: bool = True,
    run_precheck: bool = True,
) -> IntentAnalysis:
    if run_precheck:
        pre = fast_lane0_precheck(prompt)
        if pre is not None:
            return pre

    clean = " ".join(prompt.strip().split())
    low_raw = clean.lower().rstrip("!.?")

    stop_after_stage = ""
    m_stop = _STOP_AFTER_RE.search(low_raw)
    if m_stop:
        stop_after_stage = (m_stop.group(1) or m_stop.group(2) or "").strip().lower()

    neg_input = _STOP_AFTER_RE.sub(" ", clean) if stop_after_stage else clean
    prep: PreprocessedPrompt = preprocess_prompt(neg_input)
    effective_clean = prep.cleaned_prompt if prep.cleaned_prompt else clean
    low = effective_clean.lower().rstrip("!.?")

    words = _WORD_RE.findall(low)
    word_set = set(words)
    has_action = any(w in _ACTION_VERBS for w in words)
    is_vague_upgrade = bool(word_set & _CONTEXT_TARGET_WORDS) and bool(word_set & _UPGRADE_INTENT_WORDS)
    negated_domain_set = set(prep.negated_domains)

    taxonomy = cfg.taxonomy_cfg
    domains_cfg: dict[str, Any] = taxonomy.get("domains", {})
    gated_domains = set(taxonomy.get("gated_domains", []))

    domain_scores: dict[str, float] = {}
    explicit_mentions: list[str] = []

    for dom, spec in domains_cfg.items():
        if dom in negated_domain_set:
            continue
        sc = 0.0
        for kw in spec.get("keywords", []):
            kw_l = kw.lower()
            if kw_l == "marketing" and dom == "writing-marketing":
                if re.search(r"\bmarketing\s+(?:site|page|website|landing)\b", low):
                    continue
            if _kw_matches(kw_l, low):
                sc += 3.0 if " " in kw_l else 2.0
                if len(kw_l) >= 4:
                    explicit_mentions.append(kw_l)
        for syn in spec.get("synonyms", []):
            syn_l = syn.lower()
            if _kw_matches(syn_l, low):
                sc += 2.5

        # Add lower-weighted semantic expansion signal (never overrides gated threshold alone unless phrase was gated)
        exp_sc = prep.expanded_domains.get(dom, 0.0)
        if exp_sc > 0:
            sc += exp_sc

        if dom in gated_domains and sc < 1.5:
            continue
        if sc > 0:
            domain_scores[dom] = sc

    # Strict sub-ms fuzzy typo rescue (len >= 4, cutoff=0.80) ONLY when exact triage found 0 domains on >=4-word prompts
    if not domain_scores and len(words) >= 4:
        vocab, word_to_dom = _get_fuzzy_vocab(domains_cfg)
        rescued_actions = 0
        rescued_dom_hits: dict[str, float] = {}
        for w in words:
            if len(w) < 4 or not w.isalpha():
                continue
            matches = difflib.get_close_matches(w, vocab, n=1, cutoff=0.80)
            if not matches:
                continue
            m = matches[0]
            if m in _ACTION_VERBS:
                rescued_actions += 1
                has_action = True
            dom = word_to_dom.get(m)
            if dom and dom not in negated_domain_set and dom not in gated_domains:
                rescued_dom_hits[dom] = rescued_dom_hits.get(dom, 0.0) + 1.8
        # Require >= 2 fuzzy hits (or action + domain) to keep 0% false positives on gibberish
        if rescued_dom_hits and (len(rescued_dom_hits) >= 2 or rescued_actions >= 1 or sum(rescued_dom_hits.values()) >= 3.5):
            domain_scores.update(rescued_dom_hits)

    # Fold in Project DNA when prompt is contextual/vague or references current workspace
    if is_vague_upgrade or not domain_scores or bool(word_set & {"this", "current", "here", "project", "repo"}):
        for d in project_dna.inferred_domains:
            if d in negated_domain_set:
                continue
            if d not in gated_domains or d in domain_scores:
                domain_scores[d] = domain_scores.get(d, 0.0) + (2.5 if is_vague_upgrade else 1.2)

    if not domain_scores and is_vague_upgrade and has_action and "design-ui" not in negated_domain_set:
        domain_scores["design-ui"] = 2.0

    if len(words) <= 3 and not domain_scores and not has_action:
        return IntentAnalysis(
            should_activate=False,
            triage_reason="Short non-actionable fragment — staying silent.",
            prompt=clean,
            active_domains=[],
            archetype_id="",
            archetype_label="",
            stage_plan={},
            hype_queries=[],
            is_redesign=False,
            lane="Silent",
            lane_id=0,
            cleaned_prompt=effective_clean,
            negated_terms=prep.negated_terms,
            negated_domains=prep.negated_domains,
        )

    # Check Lane 1 Quick Pass BEFORE empty-domain Lane 0 exit so 1-line UI/code tweaks never silence
    low_l1 = re.sub(r"^[^a-z0-9]+", "", low)
    has_multi_conj = any(c in low for c in (" and ", " plus ", " also ", " then ", " along with "))
    matches_lane1_pat = any(p.search(low_l1) or p.search(low) for p in _LANE1_QUICK_PATTERNS)
    has_full_studio_noun = bool(word_set & _FULL_STUDIO_NOUNS) and any(
        w in word_set for w in ("build", "create", "make", "design", "redesign", "architect", "remake", "clone")
    )
    allow_short_conj = has_multi_conj and len(words) <= 10 and not has_full_studio_noun
    is_lane1_quick = (
        matches_lane1_pat
        and len(words) <= 15
        and (not has_multi_conj or allow_short_conj)
        and not has_full_studio_noun
        and not stop_after_stage
    )

    if is_lane1_quick and not domain_scores:
        if any(w in low for w in ("button", "div", "padding", "margin", "spacing", "navbar", "footer", "sidebar", "color", "font", "css", "spinner", "modal", "z-index", "blue", "hover")):
            domain_scores["design-ui"] = 2.0
        elif any(w in low for w in ("audio", "dead air", "trim", "volume")):
            domain_scores["sound-audio"] = 2.0
        else:
            domain_scores["engineering"] = 2.0

    if not domain_scores:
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
            lane="Silent",
            lane_id=0,
            cleaned_prompt=effective_clean,
            negated_terms=prep.negated_terms,
            negated_domains=prep.negated_domains,
        )

    ranked_domains = [
        d for d, _ in sorted(domain_scores.items(), key=lambda kv: kv[1], reverse=True)
    ]

    if is_lane1_quick:
        primary_dom = ranked_domains[0]
        exp_str = " ".join(prep.expanded_terms[:8])
        return IntentAnalysis(
            should_activate=True,
            triage_reason=f"Lane 1 Quick Pass ({primary_dom})",
            prompt=clean,
            active_domains=ranked_domains[:3],
            archetype_id=f"quick_{primary_dom}",
            archetype_label=f"Targeted {primary_dom.replace('-', ' ').title()} Edit",
            stage_plan={
                "build": {
                    "query": f"{effective_clean} {exp_str}".strip(),
                    "implicit_why": "Execute focused single-step change cleanly without over-engineering",
                }
            },
            hype_queries=[],
            is_redesign=False,
            explicit_mentions=sorted(set(explicit_mentions)),
            lane="Quick Pass",
            lane_id=1,
            stop_after_stage="",
            override_control="",
            cleaned_prompt=effective_clean,
            negated_terms=prep.negated_terms,
            negated_domains=prep.negated_domains,
            expanded_terms=prep.expanded_terms,
            matched_phrases=prep.matched_phrases,
        )

    # Lane 2 — Full Studio Relay: Match SOP Archetype Blueprint(s)
    archetypes: dict[str, Any] = taxonomy.get("archetypes", {})
    arch_scores: dict[str, float] = {}
    exp_blob = " ".join(prep.expanded_terms).lower()

    for aid, aspec in archetypes.items():
        arch_doms = aspec.get("domains", [])
        # Never select a video/motion/sound/security pipeline when the user explicitly negated that domain!
        if arch_doms and (
            arch_doms[0] in negated_domain_set
            or ("video-motion" in negated_domain_set and "video-motion" in arch_doms)
        ):
            continue
        asc = 0.0
        trig_hits = 0
        for trig in aspec.get("triggers", []):
            tl = trig.lower()
            if _kw_matches(tl, low):
                asc += 4.0 if " " in tl else 2.8
                trig_hits += 1
            elif exp_blob and _kw_matches(tl, exp_blob):
                asc += 1.6
                trig_hits += 1
        # Require >=1 trigger hit for trigger-gated specialized archetypes to prevent gravity wells
        _trigger_only_archs = frozenset({"mobile_flutter_app", "reference_video_remake", "short_video_reel"})
        if trig_hits > 0 or (
            aid not in _trigger_only_archs
            and arch_doms
            and ranked_domains
            and arch_doms[0] == ranked_domains[0]
        ):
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
        is_vague_upgrade and project_dna.has_existing_ui and "design-ui" not in negated_domain_set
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

        selected_specs = [primary_spec]
        if has_multi_conj and len(best_arch_ids) >= 2:
            sec_spec = archetypes[best_arch_ids[1]]
            sec_primary_dom = sec_spec.get("domains", [""])[0]
            prim_primary_dom = primary_spec.get("domains", [""])[0]
            merge_ratio = 0.45 if (sec_primary_dom and sec_primary_dom != prim_primary_dom) else 0.75
            if arch_scores[best_arch_ids[1]] >= arch_scores[primary_id] * merge_ratio:
                selected_specs.append(sec_spec)
                archetype_label = f"{primary_spec['label']} + {sec_spec['label']}"

        for sp in selected_specs:
            for d in sp.get("domains", []):
                if d not in active_domains and d not in negated_domain_set:
                    active_domains.append(d)
            for hq in sp.get("hype_queries", []):
                if hq not in hype_queries:
                    hype_queries.append(hq)

        # Keep pure photo/image prompts free of video-motion leakage unless video is explicitly requested
        if primary_id == "photo_image_studio" and not (
            word_set & {"video", "reel", "reels", "clip", "footage", "shorts", "tiktok", "animation", "motion"}
        ):
            active_domains = [d for d in active_domains if d != "video-motion"]

        for stg in stages_order:
            if stg == "security" and "security" in negated_domain_set:
                continue
            if stg == "design" and "design-ui" in negated_domain_set:
                continue
            combined_q: list[str] = []
            combined_why: list[str] = []
            for sp in selected_specs:
                st_obj = sp.get("stages", {}).get(stg)
                if st_obj:
                    combined_q.append(str(st_obj.get("query", "")))
                    combined_why.append(str(st_obj.get("implicit_why", "")))
            if combined_q:
                if not include_implicit_stages and stg in ("plan", "polish", "security"):
                    if stg == "security" and "security" not in domain_scores:
                        continue
                    if stg == "plan" and "storytelling" not in domain_scores:
                        continue
                stage_plan[stg] = {
                    "query": " ".join(combined_q).strip(),
                    "implicit_why": " | ".join(dict.fromkeys(combined_why)),
                }
    else:
        primary_id = f"custom_{active_domains[0]}"
        archetype_label = f"Specialist Pipeline ({', '.join(active_domains[:3])})"
        stage_plan["plan"] = {
            "query": f"{effective_clean} architecture planning overview",
            "implicit_why": "Lock approach and data/tool contracts before execution",
        }
        stage_plan["build"] = {
            "query": effective_clean,
            "implicit_why": "Execute core domain specialist workflow",
        }
        if include_implicit_stages:
            stage_plan["qa"] = {
                "query": f"{effective_clean} test verify audit qa review",
                "implicit_why": "Verify output accuracy and edge cases before delivery",
            }

    # Honor explicit user brake pedal ("stop after Plan" / "stop after Security") by stages_order index
    if stop_after_stage and stop_after_stage in stages_order:
        cutoff_idx = stages_order.index(stop_after_stage)
        stage_plan = {
            k: v
            for k, v in stage_plan.items()
            if (stages_order.index(k) if k in stages_order else 99) <= cutoff_idx
        }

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
        lane="Full Relay",
        lane_id=2,
        stop_after_stage=stop_after_stage,
        override_control=f"stop_after:{stop_after_stage}" if stop_after_stage else "",
        cleaned_prompt=effective_clean,
        negated_terms=prep.negated_terms,
        negated_domains=prep.negated_domains,
        expanded_terms=prep.expanded_terms,
        matched_phrases=prep.matched_phrases,
    )
