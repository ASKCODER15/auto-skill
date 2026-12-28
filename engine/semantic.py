"""Hybrid Meaning-Search for Auto Skill v2.0.

Works out-of-the-box with ZERO external dependencies using synonym-expanded
character n-gram + token cosine similarity, and automatically upgrades to a
tiny local neural embedding model (`fastembed`, e.g. BAAI/bge-small-en-v1.5)
when the user opts in via `pip install fastembed`.

Zero daemon: runs on command and exits immediately.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any

# Plain-English everyday phrases -> domain/skill concept expansion
CONCEPT_SYNONYMS: dict[str, tuple[str, ...]] = {
    "cheap": ("polish", "premium", "design", "ui", "interface", "typography", "aesthetic"),
    "ugly": ("design", "polish", "ui", "ux", "layout", "frontend", "taste"),
    "boring": ("motion", "animation", "kinetic", "hook", "viral", "dynamic", "polish"),
    "stiff": ("easing", "spring", "animation", "motion", "transition", "natural"),
    "laggy": ("performance", "speed", "optimize", "profile", "bundle", "render"),
    "slow": ("performance", "optimize", "cache", "latency", "profile", "fast"),
    "hacked": ("security", "audit", "owasp", "secret", "auth", "vulnerability"),
    "leak": ("security", "secret", "credential", "key", "env", "audit"),
    "buggy": ("debug", "test", "review", "verify", "qa", "fix"),
    "broken": ("debug", "fix", "error", "runtime", "repair", "qa"),
    "loud": ("audio", "loudness", "lufs", "mix", "normalize", "sound"),
    "noisy": ("audio", "denoise", "clean", "voice", "smooth", "sound"),
    "viral": ("hook", "reel", "shorts", "retention", "ad", "creative", "social"),
    "website": ("frontend", "web", "ui", "landing", "seo", "react", "next", "design"),
    "store": ("ecommerce", "checkout", "stripe", "website", "product", "brand"),
    "app": ("mobile", "fullstack", "api", "backend", "mvp", "database", "flutter"),
    "workflow": ("agent", "automation", "orchestration", "pipeline", "mcp", "harness"),
    "tokens": ("budget", "cost", "context", "compact", "cache", "economy"),
    "expansive": ("budget", "cost", "token", "economy", "cache"),
    "money": ("pricing", "cost", "billing", "budget", "payment", "stripe"),
    "sell": ("marketing", "ad", "landing", "conversion", "copy", "brand"),
    "logo": ("brand", "identity", "animation", "svg", "wordmark", "reveal"),
    "video": ("reel", "remotion", "hyperframes", "edit", "motion", "render", "ffmpeg"),
    "movie": ("cinematic", "camera", "shot", "story", "grade", "film"),
    "3d": ("blender", "threejs", "webgl", "shader", "cycles", "render"),
}

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall((text or "").lower())


def expand_query_concepts(query: str) -> list[str]:
    """Expand everyday phrasing into semantic concept tokens."""
    toks = _tokenize(query)
    out = list(toks)
    seen = set(toks)
    for t in toks:
        for syn in CONCEPT_SYNONYMS.get(t, ()):
            if syn not in seen:
                out.append(syn)
                seen.add(syn)
    return out


def _char_ngrams(text: str, n: int = 3) -> Counter[str]:
    cleaned = re.sub(r"\s+", " ", (text or "").lower().strip())
    if len(cleaned) < n:
        return Counter([cleaned]) if cleaned else Counter()
    return Counter(cleaned[i : i + n] for i in range(len(cleaned) - n + 1))


def _cosine(a: Counter[str], b: Counter[str]) -> float:
    if not a or not b:
        return 0.0
    common = set(a.keys()) & set(b.keys())
    if not common:
        return 0.0
    num = sum(a[k] * b[k] for k in common)
    den = math.sqrt(sum(v * v for v in a.values()) * sum(v * v for v in b.values()))
    return num / den if den else 0.0


def _try_fastembed_scores(query: str, docs: list[str]) -> list[float] | None:
    """Use optional local ONNX neural embedding model if installed."""
    try:
        from fastembed import TextEmbedding  # type: ignore[import-not-found]
    except Exception:
        return None
    try:
        model = TextEmbedding(model_name="BAAI/bge-small-en-v1.5")
        q_vec = list(model.embed([query]))[0]
        d_vecs = list(model.embed(docs))
        scores: list[float] = []
        q_norm = math.sqrt(sum(float(x) * float(x) for x in q_vec)) or 1.0
        for dv in d_vecs:
            dot = sum(float(a) * float(b) for a, b in zip(q_vec, dv))
            d_norm = math.sqrt(sum(float(x) * float(x) for x in dv)) or 1.0
            scores.append(dot / (q_norm * d_norm))
        return scores
    except Exception:
        return None


def hybrid_search(
    query: str,
    skills: list[dict[str, Any]],
    *,
    top_k: int = 8,
    use_neural: bool = True,
) -> tuple[list[dict[str, Any]], str]:
    """Rank skills using hybrid concept-expanded lexical + char-ngram cosine (or fastembed).

    Returns `(ranked_results, engine_label)`.
    """
    if not skills or not (query or "").strip():
        return [], "none"

    expanded = expand_query_concepts(query)
    q_tok = Counter(expanded)
    q_ng = _char_ngrams(" ".join(expanded), n=3)

    docs = [
        f"{s.get('slug', '')} {s.get('name', '')} {s.get('description', '')} {s.get('domain', '')} {s.get('triggers', '')}"
        for s in skills
    ]

    neural_scores: list[float] | None = None
    engine = "hybrid-local-vector"
    if use_neural and len(docs) <= 600:
        neural_scores = _try_fastembed_scores(query, docs)
        if neural_scores is not None:
            engine = "fastembed-bge-small+hybrid"

    scored: list[dict[str, Any]] = []
    for idx, (s, doc) in enumerate(zip(skills, docs)):
        d_tok = Counter(_tokenize(doc))
        name_tok = set(_tokenize(f"{s.get('slug', '')} {s.get('name', '')}"))
        tok_sim = _cosine(q_tok, d_tok)
        ng_sim = _cosine(q_ng, _char_ngrams(doc, n=3))
        name_bonus = 0.25 * len(name_tok & set(expanded)) / max(1, len(set(expanded)))
        score = 0.55 * tok_sim + 0.30 * ng_sim + name_bonus
        if neural_scores is not None:
            score = 0.60 * max(0.0, neural_scores[idx]) + 0.40 * score
        if score > 0.03:
            scored.append(
                {
                    "slug": s.get("slug", ""),
                    "domain": s.get("domain", ""),
                    "description": (s.get("description") or "")[:140],
                    "score": round(score, 4),
                    "path": s.get("path", ""),
                }
            )

    scored.sort(key=lambda r: r["score"], reverse=True)
    return scored[:top_k], engine
