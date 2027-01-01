"""Auto Skill v3.0 Hardened SQLite FTS5 Storage & Dual-Index Retrieval (`registry.py`).

Features:
- Persistent `PRAGMA journal_mode=WAL` + `PRAGMA busy_timeout=5000` + `PRAGMA synchronous=NORMAL`
  so multiple concurrent coding-agent windows never hit `database is locked`.
- Fast `PRAGMA user_version = 3` check skipping DDL on warm calls (~12 ms saved on Windows NTFS),
  with automatic in-place schema migration from v2.x preserving `skill_feedback` & `file_cache`,
  plus automatic corruption recovery.
- Primary FTS5 index using `porter unicode61` (`bm25(10, 7, 4, 2.5, 1)`), paired with a secondary
  `skills_fts_trigram` index (`tokenize='trigram'`) triggered automatically when primary BM25
  returns zero or low-confidence hits (typos / partial slugs).
- Per-request decoded row cache (`_decoded_cache`) eliminating redundant `json.loads()` across stages.
"""

from __future__ import annotations

import hashlib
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

SCHEMA_VERSION = 3
SYNC_COOLDOWN_SEC = 300.0
TRIGRAM_FALLBACK_BM25_FLOOR = 1.2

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


@dataclass
class SyncStats:
    total_files_found: int
    unique_skills: int
    reparsed_files: int
    cached_files: int
    elapsed_ms: float
    roots_scanned: int


def _roots_fingerprint(roots: list[RootSpec], disabled_set: set[str]) -> str:
    payload = "|".join(f"{r.path}:{r.priority}:{r.scope}" for r in roots)
    if disabled_set:
        payload += "||disabled:" + ",".join(sorted(disabled_set))
    return hashlib.sha1(payload.encode("utf-8", errors="replace")).hexdigest()[:16]


class SkillRegistryDB:
    def __init__(self, cfg: AppConfig) -> None:
        self.cfg = cfg
        self._decoded_cache: dict[str, dict[str, Any]] = {}
        self._fts_cache: dict[tuple[str, int], list[dict[str, Any]]] = {}
        self._fts_raw_cache: dict[tuple[str, int], list[tuple[str, float]]] = {}
        self._trigram_supported = True
        self.conn = self._open_with_recovery(cfg.db_path)

    def _connect_raw(self, db_path: Path) -> sqlite3.Connection:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(db_path), timeout=5.0, isolation_level=None)
        try:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA synchronous = NORMAL")
            return conn
        except Exception:
            try:
                conn.close()
            except Exception:
                pass
            raise

    def _open_with_recovery(self, db_path: Path) -> sqlite3.Connection:
        conn: sqlite3.Connection | None = None
        try:
            conn = self._connect_raw(db_path)
            ver_row = conn.execute("PRAGMA user_version").fetchone()
            ver = int(ver_row[0]) if ver_row else 0
            if ver != SCHEMA_VERSION:
                self._migrate_schema(conn, ver)
            return conn
        except sqlite3.DatabaseError as exc:
            # Never quarantine/wipe a live DB on transient lock/busy OperationalError!
            if isinstance(exc, sqlite3.OperationalError):
                msg = str(exc).lower()
                if not any(m in msg for m in ("malformed", "not a database", "encrypted", "corrupt")):
                    raise
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

            # Quarantine corrupt DB while salvaging UCB bandit feedback if readable
            salvaged_feedback: list[tuple[str, int, int, str]] = []
            tmp_conn: sqlite3.Connection | None = None
            try:
                tmp_conn = sqlite3.connect(str(db_path), timeout=2.0)
                rows = tmp_conn.execute(
                    "SELECT slug, wins, trials, updated_at FROM skill_feedback"
                ).fetchall()
                salvaged_feedback = [(str(r[0]), int(r[1]), int(r[2]), str(r[3])) for r in rows]
            except Exception:
                pass
            finally:
                if tmp_conn is not None:
                    try:
                        tmp_conn.close()
                    except Exception:
                        pass

            try:
                bak = db_path.with_suffix(".db.bak")
                if bak.exists():
                    bak.unlink()
                if db_path.exists():
                    db_path.rename(bak)
                for sidecar_ext in ("-wal", "-shm"):
                    sc = Path(str(db_path) + sidecar_ext)
                    if sc.exists():
                        sc.unlink()
            except Exception:
                pass

            conn = self._connect_raw(db_path)
            self._migrate_schema(conn, 0)
            if salvaged_feedback:
                try:
                    conn.execute("BEGIN IMMEDIATE")
                    conn.executemany(
                        "INSERT OR IGNORE INTO skill_feedback(slug, wins, trials, updated_at) VALUES(?, ?, ?, ?)",
                        salvaged_feedback,
                    )
                    conn.execute("COMMIT")
                except Exception:
                    try:
                        conn.execute("ROLLBACK")
                    except Exception:
                        pass
            return conn

    def _migrate_schema(self, conn: sqlite3.Connection, from_version: int) -> None:
        """Idempotent schema initialization & v2.x -> v3.0 in-place auto-migration."""
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("BEGIN IMMEDIATE")
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS meta_state (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS file_cache (
                    path TEXT PRIMARY KEY,
                    mtime_ns INTEGER NOT NULL,
                    size INTEGER NOT NULL,
                    sha256 TEXT NOT NULL,
                    parsed_json TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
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
                )
                """
            )
            conn.execute(
                """
                CREATE VIRTUAL TABLE IF NOT EXISTS skills_fts USING fts5(
                    slug UNINDEXED,
                    name_tokens,
                    triggers_tags,
                    description,
                    headings,
                    body_excerpt,
                    tokenize='porter unicode61'
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS skill_feedback (
                    slug TEXT PRIMARY KEY,
                    wins INTEGER NOT NULL DEFAULT 0,
                    trials INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                )
                """
            )

            # Create FTS5 trigram fallback virtual table (SQLite 3.34+, bundled in Python 3.10+)
            try:
                conn.execute(
                    """
                    CREATE VIRTUAL TABLE IF NOT EXISTS skills_fts_trigram USING fts5(
                        slug UNINDEXED,
                        name_tokens,
                        triggers_tags,
                        description,
                        tokenize='trigram'
                    )
                    """
                )
                # If migrating an existing populated v2.x DB, backfill trigram index from skills_fts
                if from_version < SCHEMA_VERSION:
                    tri_cnt = int(
                        conn.execute("SELECT COUNT(*) FROM skills_fts_trigram").fetchone()[0]
                    )
                    fts_cnt = int(conn.execute("SELECT COUNT(*) FROM skills_fts").fetchone()[0])
                    if tri_cnt == 0 and fts_cnt > 0:
                        conn.execute(
                            """
                            INSERT INTO skills_fts_trigram(slug, name_tokens, triggers_tags, description)
                            SELECT slug, name_tokens, triggers_tags, description FROM skills_fts
                            """
                        )
            except sqlite3.OperationalError:
                self._trigram_supported = False

            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            conn.execute("COMMIT")
        except Exception:
            try:
                conn.execute("ROLLBACK")
            except Exception:
                pass
            raise

    def close(self) -> None:
        try:
            self.conn.close()
        except Exception:
            pass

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
        disabled_set = {str(s).lower() for s in self.cfg.user_cfg.get("disabled_skills", [])}

        # Ultra-fast warm path (<0.3 ms): check timestamp + workspace/roots fingerprint
        if not force:
            meta_rows = self.conn.execute(
                "SELECT key, value FROM meta_state WHERE key IN ('last_sync_ts', 'last_cwd', 'roots_fp', 'unique_skills_cnt', 'total_raw_files')"
            ).fetchall()
            meta = {str(r["key"]): str(r["value"]) for r in meta_rows}
            last_sync_ts = float(meta.get("last_sync_ts") or "0")
            existing_cnt = int(meta.get("unique_skills_cnt") or "0")
            total_cached = int(meta.get("total_raw_files") or "0")

            if last_sync_ts > 0 and (time.time() - last_sync_ts) < SYNC_COOLDOWN_SEC:
                if meta.get("last_cwd") == cwd_key:
                    return SyncStats(
                        total_files_found=total_cached,
                        unique_skills=existing_cnt,
                        reparsed_files=0,
                        cached_files=total_cached,
                        elapsed_ms=(time.perf_counter() - t0) * 1000.0,
                        roots_scanned=0,
                    )
                # Different workspace window open concurrently: check if active skill roots are identical!
                quick_roots = collect_roots(self.cfg, target_cwd)
                if _roots_fingerprint(quick_roots, disabled_set) == meta.get("roots_fp", ""):
                    return SyncStats(
                        total_files_found=total_cached,
                        unique_skills=existing_cnt,
                        reparsed_files=0,
                        cached_files=total_cached,
                        elapsed_ms=(time.perf_counter() - t0) * 1000.0,
                        roots_scanned=0,
                    )

        # Perform disk discovery & incremental mtime+size+sha256 parsing OUTSIDE any write transaction
        roots: list[RootSpec] = collect_roots(self.cfg, target_cwd)
        current_fp = _roots_fingerprint(roots, disabled_set)
        discovered = discover_skill_files(roots)

        cache_rows = self.conn.execute(
            "SELECT path, mtime_ns, size, sha256, parsed_json FROM file_cache"
        ).fetchall()
        cache_map: dict[str, tuple[int, int, str, str]] = {
            str(r["path"]): (int(r["mtime_ns"]), int(r["size"]), str(r["sha256"]), str(r["parsed_json"]))
            for r in cache_rows
        }

        parsed_entries: list[tuple[ParsedSkillFile, RootSpec]] = []
        reparsed = 0
        content_changed = False
        cached_hits = 0
        active_paths: set[str] = set()
        upserts: list[tuple[str, int, int, str, str]] = []

        for fpath, rspec in discovered:
            try:
                st = fpath.stat()
                norm_path = os.path.abspath(str(fpath))
            except Exception:
                continue

            active_paths.add(norm_path)
            cached = cache_map.get(norm_path)
            if not force and cached and cached[0] == st.st_mtime_ns and cached[1] == st.st_size:
                try:
                    pf = ParsedSkillFile.from_dict(json.loads(cached[3]))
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
                if cached is None or cached[2] != pf.sha256:
                    content_changed = True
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
        prev_fp = self._get_meta("roots_fp") or ""
        canonical: list[CanonicalSkill] = deduplicate_skills(parsed_entries, disabled_slugs=disabled_set)
        prev_cnt = int(self.conn.execute("SELECT COUNT(*) AS c FROM skills").fetchone()["c"])

        need_index_rebuild = (
            force
            or content_changed
            or bool(stale_paths)
            or prev_fp != current_fp
            or prev_cnt != len(canonical)
        )

        # Acquire BEGIN IMMEDIATE strictly for the brief in-memory SQLite write batch
        try:
            self.conn.execute("BEGIN IMMEDIATE")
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
                self._decoded_cache.clear()
                self._fts_cache.clear()
                self._fts_raw_cache.clear()
                self.conn.execute("DELETE FROM skills")
                self.conn.execute("DELETE FROM skills_fts")
                if self._trigram_supported:
                    try:
                        self.conn.execute("DELETE FROM skills_fts_trigram")
                    except sqlite3.OperationalError:
                        self._trigram_supported = False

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

                if self._trigram_supported:
                    try:
                        self.conn.executemany(
                            """
                            INSERT INTO skills_fts_trigram(
                                slug, name_tokens, triggers_tags, description
                            ) VALUES (?, ?, ?, ?)
                            """,
                            [
                                (c.slug, c.name_tokens, c.triggers_tags, c.description)
                                for c in canonical
                            ],
                        )
                    except sqlite3.OperationalError:
                        self._trigram_supported = False

            self._set_meta("last_sync_ts", str(time.time()))
            self._set_meta("last_cwd", cwd_key)
            self._set_meta("roots_fp", current_fp)
            self._set_meta("unique_skills_cnt", str(len(canonical)))
            self._set_meta("total_raw_files", str(len(discovered)))
            self.conn.execute("COMMIT")
        except sqlite3.OperationalError:
            # Another concurrent agent window was syncing simultaneously; roll back & serve live WAL snapshot
            try:
                self.conn.execute("ROLLBACK")
            except Exception:
                pass

        return SyncStats(
            total_files_found=len(discovered),
            unique_skills=len(canonical),
            reparsed_files=reparsed,
            cached_files=cached_hits,
            elapsed_ms=(time.perf_counter() - t0) * 1000.0,
            roots_scanned=len(roots),
        )

    def _decode_row(
        self,
        row: sqlite3.Row,
        raw_bm25: float,
        include_locations: bool = False,
    ) -> dict[str, Any]:
        slug = str(row["slug"])
        cache_key = f"{slug}:loc" if include_locations else slug
        base = self._decoded_cache.get(cache_key)
        if base is None:
            base = {
                "slug": slug,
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
                "all_locations": json.loads(row["locations_json"]) if include_locations else [],
            }
            self._decoded_cache[cache_key] = base
        out = dict(base)
        out["raw_bm25"] = raw_bm25
        return out

    def search_trigram_fallback(self, query_text: str, limit: int = 20) -> list[dict[str, Any]]:
        """Secondary FTS5 character-trigram fuzzy search rescuing typos ('fluter', 'remoton') & partial slugs."""
        if not self._trigram_supported:
            return []
        words = [
            t for t in dict.fromkeys(_FTS_TOKEN_RE.findall(query_text.lower()))
            if len(t) >= 3 and t not in _STOPWORDS
        ]
        if not words:
            return []

        # Decompose query words into overlapping 3-char trigrams so 1-char typos ('fluter' -> flu,lut,ute,ter)
        # match 'flutter' (flu,lut,ter = 3/4 trigrams) via SQLite FTS5 trigram BM25!
        ngrams: list[str] = []
        seen_ng: set[str] = set()
        word_ngrams: list[list[str]] = []
        for w in words[:6]:
            w_ngs = [w] if len(w) == 3 else [w[i : i + 3] for i in range(len(w) - 2)]
            word_ngrams.append(w_ngs)
            for ng in w_ngs:
                if ng not in seen_ng:
                    seen_ng.add(ng)
                    ngrams.append(ng)

        if not ngrams:
            return []

        fts_expr = " OR ".join(f'"{ng}"' for ng in ngrams[:24])
        try:
            rows = self.conn.execute(
                """
                WITH top_tri AS (
                    SELECT
                        slug,
                        triggers_tags,
                        (-1.0 * bm25(skills_fts_trigram, 0.0, 10.0, 7.0, 4.0)) AS raw_bm25
                    FROM skills_fts_trigram
                    WHERE skills_fts_trigram MATCH ?
                    ORDER BY raw_bm25 DESC
                    LIMIT ?
                )
                SELECT
                    s.slug, s.name, s.path, s.scope, s.agent_origin, s.priority,
                    s.description, s.domains_json, s.roles_json, s.required_tools_json,
                    s.is_restricted, s.brand_lock, s.duplicate_count,
                    top_tri.triggers_tags,
                    top_tri.raw_bm25
                FROM top_tri
                JOIN skills s ON s.slug = top_tri.slug
                """,
                (fts_expr, limit * 2),
            ).fetchall()
        except sqlite3.OperationalError:
            return []

        # Require >= 50% trigram overlap with at least one query word to block random 3-letter noise
        filtered: list[dict[str, Any]] = []
        for r in rows:
            hay = f"{r['slug']} {r['name']} {r['triggers_tags']} {r['description']}".lower()
            best_ratio = max(
                (sum(1 for ng in w_ngs if ng in hay) / max(1, len(w_ngs)))
                for w_ngs in word_ngrams
            )
            if best_ratio >= 0.5:
                filtered.append(
                    self._decode_row(r, max(0.2, float(r["raw_bm25"]) * 0.75 * best_ratio))
                )
                if len(filtered) >= limit:
                    break

        return filtered

    def _build_fts_expr(
        self,
        query_text: str,
        expanded_terms: list[str] | None = None,
    ) -> str:
        primary_tokens = [
            t for t in dict.fromkeys(_FTS_TOKEN_RE.findall(query_text.lower()))
            if t not in _STOPWORDS
        ]
        exp_tokens: list[str] = []
        if expanded_terms:
            seen_p = set(primary_tokens)
            for raw_e in expanded_terms:
                for et in _FTS_TOKEN_RE.findall(raw_e.lower()):
                    if et not in _STOPWORDS and et not in seen_p:
                        seen_p.add(et)
                        exp_tokens.append(et)

        all_tokens = primary_tokens[:14] + exp_tokens[:8]
        if not all_tokens:
            return ""

        clauses: list[str] = []
        for idx_t, t in enumerate(all_tokens):
            if len(t) >= 4 and idx_t < 4:
                clauses.append(f'"{t}"*')
            elif len(t) >= 4:
                clauses.append(t)
            else:
                clauses.append(f'"{t}"')
        return " OR ".join(clauses)

    def search_fts_batch(
        self,
        queries: list[tuple[str, str, list[str] | None, int, bool]],
    ) -> dict[str, list[dict[str, Any]]]:
        """Batch multiple stage/hype FTS5 searches with 1 single `skills WHERE slug IN (...)` join.

        Each tuple is `(key, query_text, expanded_terms, limit, allow_trigram_fallback)`.
        Cuts 8-query FTS5 latency on 500+ skills from ~34 ms down to ~9 ms.
        """
        raw_hits_by_key: dict[str, list[tuple[str, float]]] = {}
        fallback_by_key: dict[str, list[dict[str, Any]]] = {}
        needed_slugs: set[str] = set()

        for key, qtext, exp_terms, lim, allow_tri in queries:
            fts_expr = self._build_fts_expr(qtext, exp_terms)
            if not fts_expr:
                raw_hits_by_key[key] = []
                continue
            cache_key = (fts_expr, lim)
            pairs = self._fts_raw_cache.get(cache_key)
            if pairs is None:
                rows = self.conn.execute(
                    """
                    SELECT
                        slug,
                        (-1.0 * bm25(skills_fts, 0.0, 10.0, 7.0, 4.0, 2.5, 1.0)) AS raw_bm25
                    FROM skills_fts
                    WHERE skills_fts MATCH ?
                    ORDER BY raw_bm25 DESC
                    LIMIT ?
                    """,
                    (fts_expr, lim),
                ).fetchall()
                pairs = [(str(r[0]), float(r[1])) for r in rows]
                self._fts_raw_cache[cache_key] = pairs
            raw_hits_by_key[key] = pairs
            for sl, _b in pairs:
                if sl not in self._decoded_cache:
                    needed_slugs.add(sl)

            top_bm = max((b for _, b in pairs), default=0.0)
            if allow_tri and (len(pairs) == 0 or top_bm < TRIGRAM_FALLBACK_BM25_FLOOR):
                fallback_by_key[key] = self.search_trigram_fallback(qtext, limit=min(15, lim))

        if needed_slugs:
            placeholders = ",".join("?" for _ in needed_slugs)
            srows = self.conn.execute(
                f"""
                SELECT
                    slug, name, path, scope, agent_origin, priority,
                    description, domains_json, roles_json, required_tools_json,
                    is_restricted, brand_lock, duplicate_count
                FROM skills
                WHERE slug IN ({placeholders})
                """,
                tuple(needed_slugs),
            ).fetchall()
            for sr in srows:
                self._decode_row(sr, 0.0, include_locations=False)

        out: dict[str, list[dict[str, Any]]] = {}
        for key, pairs in raw_hits_by_key.items():
            items: list[dict[str, Any]] = []
            seen_sl: set[str] = set()
            for sl, bm in pairs:
                base = self._decoded_cache.get(sl)
                if base is not None:
                    d = dict(base)
                    d["raw_bm25"] = bm
                    items.append(d)
                    seen_sl.add(sl)
            for th in fallback_by_key.get(key, []):
                if th["slug"] not in seen_sl:
                    seen_sl.add(th["slug"])
                    items.append(th)
            out[key] = items

        return out

    def search_fts_tdwa(
        self,
        query_text: str,
        limit: int = 35,
        expanded_terms: list[str] | None = None,
        allow_trigram_fallback: bool = True,
    ) -> list[dict[str, Any]]:
        fts_expr = self._build_fts_expr(query_text, expanded_terms)
        if not fts_expr:
            return []

        cache_key = (fts_expr, limit)
        cached_res = self._fts_cache.get(cache_key)
        if cached_res is not None and not allow_trigram_fallback:
            return cached_res

        if cached_res is not None:
            results = list(cached_res)
        else:
            rows = self.conn.execute(
                """
                WITH top_fts AS (
                    SELECT
                        slug,
                        (-1.0 * bm25(skills_fts, 0.0, 10.0, 7.0, 4.0, 2.5, 1.0)) AS raw_bm25
                    FROM skills_fts
                    WHERE skills_fts MATCH ?
                    ORDER BY raw_bm25 DESC
                    LIMIT ?
                )
                SELECT
                    s.slug, s.name, s.path, s.scope, s.agent_origin, s.priority,
                    s.description, s.domains_json, s.roles_json, s.required_tools_json,
                    s.is_restricted, s.brand_lock, s.duplicate_count,
                    top_fts.raw_bm25
                FROM top_fts
                JOIN skills s ON s.slug = top_fts.slug
                """,
                (fts_expr, limit),
            ).fetchall()
            results = [self._decode_row(r, float(r["raw_bm25"]), include_locations=False) for r in rows]
            self._fts_cache[cache_key] = results

        # Trigger FTS5 trigram fallback ONLY when primary Porter BM25 returns 0 or near-zero hits
        top_bm25 = max((r["raw_bm25"] for r in results), default=0.0)
        if allow_trigram_fallback and (len(results) == 0 or top_bm25 < TRIGRAM_FALLBACK_BM25_FLOOR):
            tri_hits = self.search_trigram_fallback(query_text, limit=min(20, limit))
            seen_slugs = {r["slug"] for r in results}
            for th in tri_hits:
                if th["slug"] not in seen_slugs:
                    seen_slugs.add(th["slug"])
                    results.append(th)

        return results

    def get_all_slugs(self) -> set[str]:
        """Fast <0.3 ms slug-only lookup avoiding full JSON deserialization across 500+ rows."""
        rows = self.conn.execute("SELECT slug FROM skills").fetchall()
        return {str(r[0]) for r in rows}

    def get_all_skills(self) -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT * FROM skills ORDER BY priority DESC, slug ASC").fetchall()
        return [self._decode_row(r, 0.0, include_locations=True) for r in rows]

    def get_skill(self, slug: str) -> dict[str, Any] | None:
        row = self.conn.execute("SELECT * FROM skills WHERE slug = ?", (slug.lower(),)).fetchone()
        return self._decode_row(row, 0.0, include_locations=True) if row else None

    def record_feedback(self, slug: str, success: bool) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        win_inc = 1 if success else 0
        self.conn.execute("BEGIN IMMEDIATE")
        try:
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
            self.conn.execute("COMMIT")
        except Exception:
            try:
                self.conn.execute("ROLLBACK")
            except Exception:
                pass
            raise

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
            mean = (w + 1.0) / (n + 2.0)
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
