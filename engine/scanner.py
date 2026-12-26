"""Multi-root SKILL.md harvester, frontmatter parser, and Specialist Fingerprinter.

Implements ScaleMCP (arXiv:2505.06416) synthetic trigger enrichment (TDWA) and
AnyTool (arXiv:2402.04253) hierarchical domain/role fingerprinting.
"""

from __future__ import annotations

import hashlib
import os
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .config_loader import AppConfig, expand_path

_SLUG_CLEAN_RE = re.compile(r"[^a-z0-9]+")
_QUOTED_PHRASE_RE = re.compile(r'"([^"]{3,80})"')
_HEADING_RE = re.compile(r"^#{1,3}\s+(.+)$", re.MULTILINE)

# Bilingual & acronym bridges so non-English or shorthand skills rank cleanly
_BILINGUAL_SKILL_ALIASES: dict[str, str] = {
    "rea-video": "rea video reverse engineer video reference breakdown how was this video made remake viral clone",
    "reverse-any-video": "reverse engineer any video breakdown shots transitions remake",
    "chatcut-ugc-ad-guide": "ugc product ad ecommerce tiktok shop instagram ad video",
    "chatcut-app-promo-guide": "saas promo video app demo website launch video",
    "chatcut-viral-video-cloner": "clone viral video remake reference motion swap",
    "chatcut-talking-head-guide": "talking head video creator reel podcast clip",
    "anidoodle": "animated illustration explainer drawing video 2d 3d motion",
    "brag": "website launch video product promo turn repo into video",
    "hallmark": "anti-slop website design distinctive landing page editorial ui",
    "redesign-existing-projects": "redesign upgrade existing website ui audit polish",
}

_STRICT_TOOL_PREFIX_MAP: tuple[tuple[str, str], ...] = (
    ("ffmpeg", "ffmpeg"),
    ("video-qa", "ffmpeg"),
    ("platform-export", "ffmpeg"),
    ("audio-mixing", "ffmpeg"),
    ("vertical-shorts", "ffmpeg"),
    ("thumbnails", "ffmpeg"),
    ("blender", "blender"),
    ("flutter-", "flutter"),
    ("dart-", "dart"),
    ("wrangler", "node"),
)


def normalize_slug(raw_name: str) -> str:
    s = _SLUG_CLEAN_RE.sub("-", raw_name.strip().lower()).strip("-")
    return s or "unnamed-skill"


@dataclass
class RootSpec:
    path: Path
    scope: str
    agent: str
    priority: int
    mode: str = "direct"
    brand_lock_prefixes: list[str] = field(default_factory=list)


@dataclass
class ParsedSkillFile:
    path: str
    slug: str
    name: str
    description: str
    headings: str
    body_excerpt: str
    name_tokens: str
    triggers_tags: str
    domains: list[str]
    roles: list[str]
    required_tools: list[str]
    is_restricted: bool
    has_valid_frontmatter: bool
    mtime_ns: int
    size: int
    sha256: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ParsedSkillFile:
        return cls(**d)


@dataclass
class CanonicalSkill:
    slug: str
    name: str
    path: str
    scope: str
    agent_origin: str
    priority: int
    description: str
    headings: str
    body_excerpt: str
    name_tokens: str
    triggers_tags: str
    domains: list[str]
    roles: list[str]
    required_tools: list[str]
    is_restricted: bool
    brand_lock: str
    duplicate_count: int
    all_locations: list[dict[str, Any]]


def collect_roots(cfg: AppConfig, cwd: Path | None = None) -> list[RootSpec]:
    roots: list[RootSpec] = []
    seen_dirs: set[str] = set()

    # 1. Project-local hierarchical walk from cwd up to repository root (max 4 levels)
    if cwd is not None and cwd.exists():
        cur = cwd.resolve()
        for depth in range(5):
            for rel_item in cfg.roots_cfg.get("project_relative_roots", []):
                cand = cur / rel_item["rel"]
                if cand.is_dir():
                    rc = str(cand.resolve())
                    if rc not in seen_dirs:
                        seen_dirs.add(rc)
                        roots.append(
                            RootSpec(
                                path=cand.resolve(),
                                scope="project",
                                agent=str(rel_item.get("agent", "universal")),
                                priority=int(rel_item.get("priority", 100)) - depth,
                                mode="direct",
                            )
                        )
            if (cur / ".git").exists() or cur.parent == cur:
                break
            cur = cur.parent

    # 2. User-registered extra skill vaults (e.g., shared studio or team skill vaults)
    for vault in cfg.user_cfg.get("extra_vault_roots", []):
        if isinstance(vault, str):
            vp = expand_path(vault, cwd)
            prefixes: list[str] = []
            prio = 72
        elif isinstance(vault, dict):
            vp = expand_path(str(vault.get("path", "")), cwd)
            prefixes = [str(x).lower() for x in vault.get("brand_lock_prefixes", [])]
            prio = int(vault.get("priority", 72))
        else:
            continue
        if vp.is_dir():
            rc = str(vp.resolve())
            if rc not in seen_dirs:
                seen_dirs.add(rc)
                roots.append(
                    RootSpec(
                        path=vp.resolve(),
                        scope="vault",
                        agent="vault",
                        priority=prio,
                        mode="recursive",
                        brand_lock_prefixes=prefixes,
                    )
                )

    # 3. Standard cross-agent global roots
    for item in cfg.roots_cfg.get("global_roots", []):
        gp = expand_path(str(item["path"]))
        if gp.is_dir():
            rc = str(gp.resolve())
            if rc not in seen_dirs:
                seen_dirs.add(rc)
                roots.append(
                    RootSpec(
                        path=gp.resolve(),
                        scope=str(item.get("scope", "global")),
                        agent=str(item.get("agent", "universal")),
                        priority=int(item.get("priority", 70)),
                        mode=str(item.get("mode", "direct")),
                    )
                )

    return roots


def discover_skill_files(roots: list[RootSpec]) -> list[tuple[Path, RootSpec]]:
    discovered: list[tuple[Path, RootSpec]] = []
    seen_real_files: set[str] = set()

    for rspec in roots:
        if rspec.mode == "direct":
            try:
                for entry in os.scandir(rspec.path):
                    if entry.is_dir(follow_symlinks=True):
                        sk = Path(entry.path) / "SKILL.md"
                        if sk.is_file():
                            key = str(sk.resolve())
                            # Note: keep distinct paths across agent folders for doctor audit,
                            # unless it's literally the exact same resolved symlink target!
                            raw_key = os.path.normcase(os.path.abspath(str(sk)))
                            if raw_key not in seen_real_files:
                                seen_real_files.add(raw_key)
                                discovered.append((sk, rspec))
            except Exception:
                continue
        else:
            # Recursive scan (e.g., plugins/**/skills/*/SKILL.md) with depth cap
            base_depth = len(rspec.path.parts)
            for dirpath, dirnames, filenames in os.walk(rspec.path, followlinks=False):
                cur_depth = len(Path(dirpath).parts) - base_depth
                if cur_depth > 5:
                    dirnames[:] = []
                    continue
                dirnames[:] = [
                    d for d in dirnames
                    if not d.startswith(".")
                    and d not in {
                        "node_modules", "__pycache__", "dist", "build", "venv",
                        "references", "scripts", "assets", "examples", "tests", "docs", "bin", "lib"
                    }
                ]
                if "SKILL.md" in filenames:
                    sk = Path(dirpath) / "SKILL.md"
                    raw_key = os.path.normcase(os.path.abspath(str(sk)))
                    if raw_key not in seen_real_files:
                        seen_real_files.add(raw_key)
                        discovered.append((sk, rspec))

    return discovered


def parse_frontmatter_and_body(raw_text: str) -> tuple[dict[str, str], str, bool]:
    text = raw_text.lstrip("\ufeff")
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text, False

    end_idx = -1
    for i in range(1, min(len(lines), 120)):
        if lines[i].strip() in ("---", "..."):
            end_idx = i
            break

    if end_idx == -1:
        return {}, text, False

    fm_lines = lines[1:end_idx]
    body = "\n".join(lines[end_idx + 1 :])

    meta: dict[str, str] = {}
    cur_key: str | None = None
    cur_buf: list[str] = []

    for line in fm_lines:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        is_indented = line.startswith((" ", "\t"))
        if not is_indented and ":" in line:
            if cur_key is not None:
                meta[cur_key] = " ".join(cur_buf).strip()
            k, v = line.split(":", 1)
            cur_key = k.strip().lower()
            v_clean = v.strip()
            if v_clean in (">", "|", ">-", "|-", ">+", "|+"):
                cur_buf = []
            else:
                cur_buf = [v_clean.strip("\"'")]
        elif is_indented and cur_key is not None:
            stripped = line.strip().lstrip("- ").strip("\"'")
            if stripped:
                cur_buf.append(stripped)

    if cur_key is not None:
        meta[cur_key] = " ".join(cur_buf).strip()

    return meta, body, True


def _infer_domains(
    slug: str,
    name_tokens: str,
    description: str,
    headings: str,
    taxonomy_cfg: dict[str, Any],
) -> list[str]:
    domains_map: dict[str, Any] = taxonomy_cfg.get("domains", {})
    gated = set(taxonomy_cfg.get("gated_domains", []))

    name_low = f"{slug} {name_tokens}".lower()
    desc_low = description.lower()
    head_low = headings.lower()

    scores: dict[str, float] = {}
    for dom, spec in domains_map.items():
        score = 0.0
        for kw in spec.get("keywords", []):
            kw_l = kw.lower()
            # Word-boundary-aware check for short tokens (<=3 chars like "ui", "3d", "qa", "rg")
            if len(kw_l) <= 3:
                pat = rf"\b{re.escape(kw_l)}\b"
                if re.search(pat, name_low):
                    score += 4.0
                if re.search(pat, desc_low):
                    score += 2.0
                if re.search(pat, head_low):
                    score += 0.8
            else:
                if kw_l in name_low:
                    score += 4.0
                if kw_l in desc_low:
                    score += 2.0
                if kw_l in head_low:
                    score += 0.8
        for syn in spec.get("synonyms", []):
            syn_l = syn.lower()
            if syn_l in desc_low or syn_l in name_low:
                score += 2.5

        if dom in gated and score < 4.0:
            # Gated scientific/robotics domains require a strong unambiguous hit
            continue
        if score > 0:
            scores[dom] = score

    if not scores:
        return ["engineering"]

    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    top_score = ranked[0][1]
    chosen = [dom for dom, sc in ranked[:3] if sc >= max(2.0, top_score * 0.35)]
    return chosen or [ranked[0][0]]


def _infer_roles(
    slug: str,
    description: str,
    headings: str,
    taxonomy_cfg: dict[str, Any],
) -> list[str]:
    role_ind: dict[str, list[str]] = taxonomy_cfg.get("role_indicators", {})
    slug_low = slug.lower()
    text_low = f"{description} {headings}".lower()

    scores: dict[str, float] = {}
    for role, indicators in role_ind.items():
        sc = 0.0
        for ind in indicators:
            ind_l = ind.lower()
            if ind_l in slug_low:
                sc += 3.5
            if ind_l in text_low:
                sc += 1.2
        if sc > 0:
            scores[role] = sc

    if not scores:
        return ["build"]

    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    top = ranked[0][1]
    return [r for r, sc in ranked[:3] if sc >= top * 0.45]


def _infer_required_tools(slug: str) -> list[str]:
    tools: list[str] = []
    for prefix, binary in _STRICT_TOOL_PREFIX_MAP:
        if slug == prefix or slug.startswith(prefix):
            if binary not in tools:
                tools.append(binary)
    return tools


def parse_skill_file(
    path: Path,
    taxonomy_cfg: dict[str, Any],
    conflicts_cfg: dict[str, Any],
    stat_res: os.stat_result | None = None,
) -> ParsedSkillFile:
    st = stat_res or path.stat()
    raw_bytes = path.read_bytes()
    sha256 = hashlib.sha256(raw_bytes).hexdigest()
    raw_text = raw_bytes.decode("utf-8", errors="replace")

    meta, body, has_fm = parse_frontmatter_and_body(raw_text)
    folder_name = path.parent.name
    raw_name = meta.get("name", "").strip() or folder_name
    slug = normalize_slug(folder_name if folder_name.lower() != "skills" else raw_name)
    # Keep slug aligned with explicit frontmatter name if folder is generic, otherwise prefer canonical slug
    if meta.get("name"):
        fm_slug = normalize_slug(meta["name"])
        if fm_slug and fm_slug != "unnamed-skill":
            slug = fm_slug

    headings_list = [m.group(1).strip() for m in _HEADING_RE.finditer(body[:4000])]
    headings = " | ".join(headings_list[:12])

    # Extract clean first ~450 chars of non-heading body prose
    prose_lines: list[str] = []
    in_code = False
    for ln in body.splitlines():
        s = ln.strip()
        if s.startswith("```"):
            in_code = not in_code
            continue
        if in_code or not s or s.startswith("#"):
            continue
        prose_lines.append(s)
        if sum(len(x) for x in prose_lines) > 480:
            break
    body_excerpt = " ".join(prose_lines)[:500]

    description = meta.get("description", "").strip()
    if not description:
        description = body_excerpt[:260]

    # TDWA Synthetic Trigger Enrichment: split slug tokens + quoted phrases + bilingual aliases
    name_tokens = " ".join(
        dict.fromkeys(
            slug.split("-")
            + normalize_slug(raw_name).split("-")
            + normalize_slug(folder_name).split("-")
        )
    )
    quoted_triggers = " ".join(_QUOTED_PHRASE_RE.findall(description))
    bilingual_alias = _BILINGUAL_SKILL_ALIASES.get(slug, "")
    extra_tags = " ".join(
        filter(
            None,
            [
                meta.get("tags", ""),
                meta.get("triggers", ""),
                meta.get("argument-hint", ""),
                quoted_triggers,
                bilingual_alias,
            ],
        )
    )

    domains = _infer_domains(slug, f"{name_tokens} {bilingual_alias}", description, headings, taxonomy_cfg)
    roles = _infer_roles(slug, f"{description} {bilingual_alias}", headings, taxonomy_cfg)
    req_tools = _infer_required_tools(slug)

    desc_low = description.lower()
    neg_patterns = conflicts_cfg.get("negative_description_patterns", [])
    is_restricted = any(pat.lower() in desc_low for pat in neg_patterns)

    return ParsedSkillFile(
        path=str(path.resolve()),
        slug=slug,
        name=raw_name,
        description=description,
        headings=headings,
        body_excerpt=body_excerpt,
        name_tokens=name_tokens,
        triggers_tags=f"{extra_tags} {' '.join(domains)} {' '.join(roles)}".strip(),
        domains=domains,
        roles=roles,
        required_tools=req_tools,
        is_restricted=is_restricted,
        has_valid_frontmatter=bool(has_fm and meta.get("description")),
        mtime_ns=st.st_mtime_ns,
        size=st.st_size,
        sha256=sha256,
    )


def deduplicate_skills(
    entries: list[tuple[ParsedSkillFile, RootSpec]],
    disabled_slugs: set[str] | None = None,
) -> list[CanonicalSkill]:
    disabled = disabled_slugs or set()
    grouped: dict[str, list[tuple[ParsedSkillFile, RootSpec]]] = {}

    for parsed, rspec in entries:
        if parsed.slug in disabled or parsed.slug == "auto-skill":
            # Never recursively recommend auto-skill itself!
            continue
        grouped.setdefault(parsed.slug, []).append((parsed, rspec))

    canonical_list: list[CanonicalSkill] = []
    for slug, group in grouped.items():
        # Sort by root priority DESC, then valid frontmatter DESC, then description length DESC
        group_sorted = sorted(
            group,
            key=lambda item: (
                item[1].priority,
                1 if item[0].has_valid_frontmatter else 0,
                len(item[0].description),
            ),
            reverse=True,
        )
        winner_parsed, winner_root = group_sorted[0]

        brand_lock = ""
        for pref in winner_root.brand_lock_prefixes:
            if slug.startswith(pref):
                brand_lock = pref.rstrip("-")
                break

        locations = [
            {
                "path": p.path,
                "scope": r.scope,
                "agent": r.agent,
                "priority": r.priority,
                "sha256": p.sha256[:12],
                "valid_frontmatter": p.has_valid_frontmatter,
            }
            for p, r in group_sorted
        ]

        canonical_list.append(
            CanonicalSkill(
                slug=slug,
                name=winner_parsed.name,
                path=winner_parsed.path,
                scope=winner_root.scope,
                agent_origin=winner_root.agent,
                priority=winner_root.priority,
                description=winner_parsed.description,
                headings=winner_parsed.headings,
                body_excerpt=winner_parsed.body_excerpt,
                name_tokens=winner_parsed.name_tokens,
                triggers_tags=winner_parsed.triggers_tags,
                domains=winner_parsed.domains,
                roles=winner_parsed.roles,
                required_tools=winner_parsed.required_tools,
                is_restricted=winner_parsed.is_restricted,
                brand_lock=brand_lock,
                duplicate_count=len(group_sorted),
                all_locations=locations,
            )
        )

    canonical_list.sort(key=lambda c: (-c.priority, c.slug))
    return canonical_list
