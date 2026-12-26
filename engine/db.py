"""SQLite + FTS5 Registry with ScaleMCP TDWA weighting & UCB Bandit feedback store."""

from __future__ import annotations

import json
import math
import os
import re
import sqlite3
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config_loader import AppConfig
from .scanner import (
    CanonicalSkill,
    ParsedSkillFile,
    RootSpec,
    collect_roots,
    deduplicate_skills,
    discover_skill_files,
    parse_skill_file,
)

_FTS_TOKEN_RE = re.compile(r"[a-z0-9]{2,}")
_STOPWORDS = frozenset(
    {
        "the", "and", "for", "with", "that", "this", "from", "into", "your", "you",
        "are", "was", "were", "have", "has", "had", "not", "but", "can", "will",
        "just", "like", "make", "build", "create", "use", "using", "want", "need",
        "hey", "bro", "please", "some", "all", "thing", "things", "very", "more",
        "how", "what", "when", "where", "who", "which", "about", "also", "right",
        "now", "proper", "properly", "good", "best", "better", "new", "my", "our",
    }
)

SYNC_COOLDOWN_SEC = 45.0


@dataclass
class SyncStats:
    total_files_found: int
    unique_skills: int
    reparsed_files: int
    cached_files: int
    elapsed_ms: float
    roots_scanned: int


class SkillRegistryDB:
    def __init__(self, cfg: AppConfig) -> None:
        self.cfg = cfg
        self.conn = sqlite3.connect(str(cfg.db_path), timeout=10.0)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def close(self) -> None:
        try:
            self.conn.close()
        except Exception:
            pass

    def _init_schema(self) -> None:
        cur = self.conn.cursor()
        cur.executescript(
            """
            PRAGMA journal_mode=WAL;
            PRAGMA synchronous=NORMAL;

            CREATE TABLE IF NOT EXISTS meta_state (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS file_cache (
                path TEXT PRIMARY KEY,
                mtime_ns INTEGER NOT NULL,
                size INTEGER NOT NULL,
                sha256 TEXT NOT NULL,
                parsed_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS skills (
                slug TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                path TEXT NOT NULL,
                scope TEXT NOT NULL,
                agent_origin TEXT NOT NULL,
                priority INTEGER NOT NULL,
                description TEXT NOT NULL,
                domains_json TEXT NOT NULL,
                roles_json TEXT NOT NULL,
                required_tools_json TEXT NOT NULL,
                is_restricted INTEGER NOT NULL DEFAULT 0,
                brand_lock TEXT NOT NULL DEFAULT '',
                duplicate_count INTEGER NOT NULL DEFAULT 1,
                locations_json TEXT NOT NULL
            );

            CREATE VIRTUAL TABLE IF NOT EXISTS skills_fts USING fts5(
                slug UNINDEXED,
                name_tokens,
                triggers_tags,
                description,
                headings,
                body_excerpt,
                tokenize='porter unicode61'
            );

            CREATE TABLE IF NOT EXISTS skill_feedback (
                slug TEXT PRIMARY KEY,
                wins INTEGER NOT NULL DEFAULT 0,
                trials INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL
            );
            """
        )
        self.conn.commit()

    def _get_meta(self, key: str) -> str | None:
        row = self.conn.execute("SELECT value FROM meta_state WHERE key = ?", (key,)).fetchone()
        return str(row["value"]) if row else None

    def _set_meta(self, key: str, value: str) -> None:
        self.conn.execute(
            "INSERT INTO meta_state(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )

    def sync(self, cwd: Path | None = None, force: bool = False) -> SyncStats:
        t0 = time.perf_counter()
        target_cwd = (cwd or Path.cwd()).resolve()
        cwd_key = str(target_cwd)

        # Fast-path cooldown on repeated warm calls in the same workspace
        if not force:
            last_sync_ts = float(self._get_meta("last_sync_ts") or "0")
            last_cwd = self._get_meta("last_cwd") or ""
            skill_cnt_row = self.conn.execute("SELECT COUNT(*) AS c FROM skills").fetchone()
            existing_cnt = int(skill_cnt_row["c"]) if skill_cnt_row else 0
            if (
                existing_cnt > 0
                and last_cwd == cwd_key
                and (time.time() - last_sync_ts) < SYNC_COOLDOWN_SEC
            ):
                total_cached = int(
                    self.conn.execute("SELECT COUNT(*) AS c FROM file_cache").fetchone()["c"]
                )
                return SyncStats(
                    total_files_found=total_cached,
                    unique_skills=existing_cnt,
                    reparsed_files=0,
                    cached_files=total_cached,
                    elapsed_ms=(time.perf_counter() - t0) * 1000.0,
                    roots_scanned=0,
                )

        roots: list[RootSpec] = collect_roots(self.cfg, target_cwd)
        discovered = discover_skill_files(roots)

        cache_rows = self.conn.execute(
            "SELECT path, mtime_ns, size, parsed_json FROM file_cache"
        ).fetchall()
        cache_map: dict[str, tuple[int, int, str]] = {
            str(r["path"]): (int(r["mtime_ns"]), int(r["size"]), str(r["parsed_json"]))
            for r in cache_rows
        }

        parsed_entries: list[tuple[ParsedSkillFile, RootSpec]] = []
        reparsed = 0
        cached_hits = 0
        active_paths: set[str] = set()
        upserts: list[tuple[str, int, int, str, str]] = []

        for fpath, rspec in discovered:
            try:
                st = fpath.stat()
                resolved_str = str(fpath.resolve())
                # Keep distinct paths per folder for duplicate detection
                norm_path = os.path.abspath(str(fpath))
            except Exception:
                continue

            active_paths.add(norm_path)
            cached = cache_map.get(norm_path)
            if not force and cached and cached[0] == st.st_mtime_ns and cached[1] == st.st_size:
                try:
                    pf = ParsedSkillFile.from_dict(json.loads(cached[2]))
                    pf.path = norm_path
                    parsed_entries.append((pf, rspec))
                    cached_hits += 1
                    continue
                except Exception:
                    pass

            try:
                pf = parse_skill_file(
                    fpath,
                    self.cfg.taxonomy_cfg,
                    self.cfg.conflicts_cfg,
                    stat_res=st,
                )
                pf.path = norm_path
                parsed_entries.append((pf, rspec))
                upserts.append(
                    (
                        norm_path,
                        pf.mtime_ns,
                        pf.size,
                        pf.sha256,
                        json.dumps(pf.to_dict(), ensure_ascii=False),
                    )
                )
                reparsed += 1
            except Exception:
                continue

        stale_paths = set(cache_map.keys()) - active_paths
        last_cwd = self._get_meta("last_cwd") or ""
        disabled_set = {str(s).lower() for s in self.cfg.user_cfg.get("disabled_skills", [])}
        canonical = deduplicate_skills(parsed_entries, disabled_slugs=disabled_set)

        need_index_rebuild = (
            force
            or reparsed > 0
            or bool(stale_paths)
            or last_cwd != cwd_key
            or int(self.conn.execute("SELECT COUNT(*) AS c FROM skills").fetchone()["c"]) != len(canonical)
        )

        with self.conn:
            if stale_paths:
                self.conn.executemany(
                    "DELETE FROM file_cache WHERE path = ?",
                    [(p,) for p in stale_paths],
                )
            if upserts:
                self.conn.executemany(
                    """
                    INSERT INTO file_cache(path, mtime_ns, size, sha256, parsed_json)
                    VALUES(?, ?, ?, ?, ?)
                    ON CONFLICT(path) DO UPDATE SET
                        mtime_ns = excluded.mtime_ns,
                        size = excluded.size,
                        sha256 = excluded.sha256,
                        parsed_json = excluded.parsed_json
                    """,
                    upserts,
                )

            if need_index_rebuild:
                self.conn.execute("DELETE FROM skills")
                self.conn.execute("DELETE FROM skills_fts")

                self.conn.executemany(
                    """
                    INSERT INTO skills(
                        slug, name, path, scope, agent_origin, priority,
                        description, domains_json, roles_json, required_tools_json,
                        is_restricted, brand_lock, duplicate_count, locations_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            c.slug,
                            c.name,
                            c.path,
                            c.scope,
                            c.agent_origin,
                            c.priority,
                            c.description,
                            json.dumps(c.domains),
                            json.dumps(c.roles),
                            json.dumps(c.required_tools),
                            1 if c.is_restricted else 0,
                            c.brand_lock,
                            c.duplicate_count,
                            json.dumps(c.all_locations, ensure_ascii=False),
                        )
                        for c in canonical
                    ],
                )

                self.conn.executemany(
                    """
                    INSERT INTO skills_fts(
                        slug, name_tokens, triggers_tags, description, headings, body_excerpt
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            c.slug,
                            c.name_tokens,
                            c.triggers_tags,
                            c.description,
                            c.headings,
                            c.body_excerpt,
                        )
                        for c in canonical
                    ],
                )

            self._set_meta("last_sync_ts", str(time.time()))
            self._set_meta("last_cwd", cwd_key)
            self._set_meta("total_raw_files", str(len(discovered)))

        return SyncStats(
            total_files_found=len(discovered),
            unique_skills=len(canonical),
            reparsed_files=reparsed,
            cached_files=cached_hits,
            elapsed_ms=(time.perf_counter() - t0) * 1000.0,
            roots_scanned=len(roots),
        )

    def search_fts_tdwa(self, query_text: str, limit: int = 35) -> list[dict[str, Any]]:
        tokens = [
            t for t in dict.fromkeys(_FTS_TOKEN_RE.findall(query_text.lower()))
            if t not in _STOPWORDS
        ]
        if not tokens:
            return []

        # Combine exact Porter-stemmed token with prefix match so both inflected words
        # ("synced" -> "sync") and prefixes ("three"* -> "threejs") match cleanly!
        clauses: list[str] = []
        for t in tokens[:18]:
            if len(t) >= 4:
                clauses.append(f'({t} OR "{t}"*)')
            else:
                clauses.append(f'"{t}"')
        fts_expr = " OR ".join(clauses)

        rows = self.conn.execute(
            """
            SELECT
                s.*,
                (-1.0 * bm25(skills_fts, 10.0, 7.0, 4.0, 2.5, 1.0)) AS raw_bm25
            FROM skills_fts
            JOIN skills s ON s.slug = skills_fts.slug
            WHERE skills_fts MATCH ?
            ORDER BY raw_bm25 DESC
            LIMIT ?
            """,
            (fts_expr, limit),
        ).fetchall()

        return [self._row_to_skill_dict(r, float(r["raw_bm25"])) for r in rows]

    def get_all_skills(self) -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT * FROM skills ORDER BY priority DESC, slug ASC").fetchall()
        return [self._row_to_skill_dict(r, 0.0) for r in rows]

    def get_skill(self, slug: str) -> dict[str, Any] | None:
        row = self.conn.execute("SELECT * FROM skills WHERE slug = ?", (slug.lower(),)).fetchone()
        return self._row_to_skill_dict(row, 0.0) if row else None

    def record_feedback(self, slug: str, success: bool) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        win_inc = 1 if success else 0
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO skill_feedback(slug, wins, trials, updated_at)
                VALUES(?, ?, 1, ?)
                ON CONFLICT(slug) DO UPDATE SET
                    wins = skill_feedback.wins + ?,
                    trials = skill_feedback.trials + 1,
                    updated_at = excluded.updated_at
                """,
                (slug.lower(), win_inc, now, win_inc),
            )
        row = self.conn.execute(
            "SELECT slug, wins, trials FROM skill_feedback WHERE slug = ?",
            (slug.lower(),),
        ).fetchone()
        return dict(row) if row else {"slug": slug.lower(), "wins": win_inc, "trials": 1}

    def get_feedback_weights(self) -> dict[str, float]:
        """Laplace-smoothed contextual bandit score in [0.0, 1.0] (centered at 0.5)."""
        rows = self.conn.execute("SELECT slug, wins, trials FROM skill_feedback").fetchall()
        total_trials = sum(int(r["trials"]) for r in rows)
        weights: dict[str, float] = {}
        for r in rows:
            w = int(r["wins"])
            n = int(r["trials"])
            mean = (w + 1.0) / (n + 2.0)  # Laplace prior = 0.5
            # Mild UCB exploration decay bounded cleanly in [0.0, 1.0]
            ucb = 0.08 * math.sqrt(math.log(max(2, total_trials + 1)) / (n + 1.0))
            weights[str(r["slug"])] = min(1.0, max(0.0, mean + min(0.12, ucb)))
        return weights

    def total_raw_files(self) -> int:
        return int(self._get_meta("total_raw_files") or "0")

    @staticmethod
    def _row_to_skill_dict(row: sqlite3.Row, raw_bm25: float) -> dict[str, Any]:
        return {
            "slug": str(row["slug"]),
            "name": str(row["name"]),
            "path": str(row["path"]),
            "scope": str(row["scope"]),
            "agent_origin": str(row["agent_origin"]),
            "priority": int(row["priority"]),
            "description": str(row["description"]),
            "domains": json.loads(row["domains_json"]),
            "roles": json.loads(row["roles_json"]),
            "required_tools": json.loads(row["required_tools_json"]),
            "is_restricted": bool(row["is_restricted"]),
            "brand_lock": str(row["brand_lock"]),
            "duplicate_count": int(row["duplicate_count"]),
            "all_locations": json.loads(row["locations_json"]),
            "raw_bm25": raw_bm25,
        }
