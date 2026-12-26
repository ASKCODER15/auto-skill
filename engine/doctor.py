"""Auto-Skill Doctor: audits duplicates, cross-agent silos, frontmatter, and tool readiness."""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .config_loader import AppConfig
from .db import SkillRegistryDB
from .env_probe import probe_environment
from .scanner import collect_roots


@dataclass
class DoctorReport:
    total_raw_files: int
    unique_canonical_skills: int
    duplicate_clusters_count: int
    redundant_file_copies: int
    siloed_claude_only_count: int
    siloed_vault_only_count: int
    restricted_or_legacy_count: int
    roots_status: list[dict[str, Any]]
    domain_distribution: dict[str, int]
    ready_binaries: list[str]
    missing_binaries: list[str]
    mcp_servers_detected: list[str]
    taste_files_detected: list[str]
    top_duplicates: list[dict[str, Any]]
    siloed_examples: list[dict[str, str]]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def run_doctor(cfg: AppConfig, cwd: Path | None = None) -> DoctorReport:
    target_cwd = (cwd or Path.cwd()).resolve()
    env = probe_environment(cfg, target_cwd, force_refresh=True)
    roots = collect_roots(cfg, target_cwd)

    db = SkillRegistryDB(cfg)
    try:
        stats = db.sync(target_cwd, force=True)
        skills = db.get_all_skills()
    finally:
        db.close()

    domain_counter: Counter[str] = Counter()
    dup_clusters: list[dict[str, Any]] = []
    redundant_copies = 0
    claude_only: list[dict[str, str]] = []
    vault_only: list[dict[str, str]] = []
    restricted_cnt = 0

    for sk in skills:
        for d in sk["domains"]:
            domain_counter[d] += 1
        if sk["is_restricted"]:
            restricted_cnt += 1

        locs = sk["all_locations"]
        if len(locs) > 1:
            redundant_copies += len(locs) - 1
            dup_clusters.append(
                {
                    "slug": sk["slug"],
                    "copies": len(locs),
                    "winner": sk["path"],
                    "agents": sorted({str(x["agent"]) for x in locs}),
                }
            )
        else:
            only_agent = str(locs[0]["agent"]) if locs else ""
            if only_agent == "claude":
                claude_only.append({"slug": sk["slug"], "path": sk["path"]})
            elif only_agent == "vault":
                vault_only.append({"slug": sk["slug"], "path": sk["path"]})

    dup_clusters.sort(key=lambda x: (-int(x["copies"]), str(x["slug"])))

    roots_status = [
        {
            "path": str(r.path),
            "scope": r.scope,
            "agent": r.agent,
            "priority": r.priority,
            "mode": r.mode,
        }
        for r in roots
    ]

    return DoctorReport(
        total_raw_files=stats.total_files_found,
        unique_canonical_skills=stats.unique_skills,
        duplicate_clusters_count=len(dup_clusters),
        redundant_file_copies=redundant_copies,
        siloed_claude_only_count=len(claude_only),
        siloed_vault_only_count=len(vault_only),
        restricted_or_legacy_count=restricted_cnt,
        roots_status=roots_status,
        domain_distribution=dict(domain_counter.most_common()),
        ready_binaries=[k for k, v in env.binaries.items() if v],
        missing_binaries=[k for k, v in env.binaries.items() if not v],
        mcp_servers_detected=env.mcp_servers,
        taste_files_detected=env.taste_files,
        top_duplicates=dup_clusters[:15],
        siloed_examples=(claude_only[:6] + vault_only[:6]),
    )
