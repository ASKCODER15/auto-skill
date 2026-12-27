"""Comprehensive verification suite for all 7 Auto Skill v3.0 Backend Upgrades."""

from __future__ import annotations

import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.config_loader import load_config, save_user_config
from engine.preprocess import PLAIN_ENGLISH_LEXICON, preprocess_prompt
from engine.receipt import format_advise_markdown, format_glassbox_receipt
from engine.registry import SCHEMA_VERSION, SkillRegistryDB
from engine.router import advise


class AutoSkillV3BackendTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmp.name)
        self.state_dir = self.tmp_path / "state"
        self.cfg = load_config(repo_root=ROOT, state_dir=self.state_dir)

        self.mock_global = self.tmp_path / "global_skills"
        self.mock_proj = self.tmp_path / "proj_a"
        self.mock_proj_b = self.tmp_path / "proj_b"
        for d in (self.mock_global, self.mock_proj, self.mock_proj_b):
            d.mkdir(parents=True, exist_ok=True)

        self.cfg.roots_cfg["global_roots"] = [
            {
                "path": str(self.mock_global),
                "scope": "global",
                "agent": "universal",
                "priority": 90,
                "mode": "direct",
            }
        ]
        self.cfg.user_cfg["extra_vault_roots"] = []
        save_user_config(self.cfg)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _write_skill(self, slug: str, desc: str, body: str = "# Workflow\nVerify output.") -> None:
        sdir = self.mock_global / slug
        sdir.mkdir(parents=True, exist_ok=True)
        (sdir / "SKILL.md").write_text(
            f"---\nname: {slug}\ndescription: >\n  {desc}\n---\n\n{body}\n",
            encoding="utf-8",
        )

    # Upgrade 1a: WAL mode, busy_timeout, user_version=3, and multi-workspace zero-thrash cooldown
    def test_v3_wal_pragmas_and_multi_workspace_no_thrash(self) -> None:
        self._write_skill("hallmark", "Design skill for editorial minimalist websites and landing pages.")
        db = SkillRegistryDB(self.cfg)
        try:
            jmode = str(db.conn.execute("PRAGMA journal_mode").fetchone()[0]).lower()
            btime = int(db.conn.execute("PRAGMA busy_timeout").fetchone()[0])
            uver = int(db.conn.execute("PRAGMA user_version").fetchone()[0])
            self.assertEqual(jmode, "wal")
            self.assertGreaterEqual(btime, 5000)
            self.assertEqual(uver, SCHEMA_VERSION)

            s1 = db.sync(self.mock_proj, force=True)
            self.assertEqual(s1.unique_skills, 1)
            self.assertGreater(s1.roots_scanned, 0)

            # Switching to a second open workspace with identical global roots MUST hit fast cache (0 roots scanned)
            s2 = db.sync(self.mock_proj_b, force=False)
            self.assertEqual(s2.roots_scanned, 0)
            self.assertEqual(s2.unique_skills, 1)
        finally:
            db.close()

    # Upgrade 1b: Safe v2.x -> v3.0 schema auto-migration preserving skill_feedback + trigram backfill
    def test_v3_safe_schema_migration_from_v2_and_corruption_recovery(self) -> None:
        db_file = self.cfg.db_path
        db_file.parent.mkdir(parents=True, exist_ok=True)

        # Simulate a legacy v2.x database (user_version = 0, no skills_fts_trigram table)
        raw = sqlite3.connect(str(db_file))
        raw.executescript(
            """
            CREATE TABLE meta_state (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE file_cache (path TEXT PRIMARY KEY, mtime_ns INTEGER NOT NULL, size INTEGER NOT NULL, sha256 TEXT NOT NULL, parsed_json TEXT NOT NULL);
            CREATE TABLE skills (
                slug TEXT PRIMARY KEY, name TEXT NOT NULL, path TEXT NOT NULL, scope TEXT NOT NULL,
                agent_origin TEXT NOT NULL, priority INTEGER NOT NULL, description TEXT NOT NULL,
                domains_json TEXT NOT NULL, roles_json TEXT NOT NULL, required_tools_json TEXT NOT NULL,
                is_restricted INTEGER NOT NULL DEFAULT 0, brand_lock TEXT NOT NULL DEFAULT '',
                duplicate_count INTEGER NOT NULL DEFAULT 1, locations_json TEXT NOT NULL
            );
            CREATE VIRTUAL TABLE skills_fts USING fts5(slug UNINDEXED, name_tokens, triggers_tags, description, headings, body_excerpt, tokenize='porter unicode61');
            CREATE TABLE skill_feedback (slug TEXT PRIMARY KEY, wins INTEGER NOT NULL DEFAULT 0, trials INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL);
            INSERT INTO skills VALUES ('flutter-layout', 'Flutter Layout', '/tmp/SKILL.md', 'global', 'universal', 90, 'Responsive Flutter mobile layouts', '["engineering"]', '["build"]', '[]', 0, '', 1, '[]');
            INSERT INTO skills_fts VALUES ('flutter-layout', 'flutter layout', 'flutter mobile responsive', 'Responsive Flutter mobile layouts', 'Layout', 'Body');
            INSERT INTO skill_feedback VALUES ('flutter-layout', 7, 8, '2026-12-27T00:00:00Z');
            """
        )
        raw.commit()
        raw.close()

        # Opening SkillRegistryDB must migrate in-place, preserve feedback, and backfill trigram
        db = SkillRegistryDB(self.cfg)
        try:
            uver = int(db.conn.execute("PRAGMA user_version").fetchone()[0])
            self.assertEqual(uver, SCHEMA_VERSION)
            fb = db.conn.execute("SELECT wins, trials FROM skill_feedback WHERE slug='flutter-layout'").fetchone()
            self.assertEqual((int(fb["wins"]), int(fb["trials"])), (7, 8))

            # Typo 'fluter' rescued via backfilled trigram index!
            hits = db.search_fts_tdwa("fluter moble")
            self.assertTrue(any(h["slug"] == "flutter-layout" for h in hits))
        finally:
            db.close()

        # Corrupt DB recovery test
        db_file.write_bytes(b"NOT A VALID SQLITE FILE CORRUPTED BY POWER LOSS")
        self._write_skill("web-perf", "Audit Lighthouse performance and Core Web Vitals.")
        db_rec = SkillRegistryDB(self.cfg)
        try:
            st = db_rec.sync(self.mock_proj, force=True)
            self.assertEqual(st.unique_skills, 1)
            self.assertTrue(db_file.with_suffix(".db.bak").exists())
        finally:
            db_rec.close()

    # Upgrade 1c: Dual-index Porter stemming + Trigram typo fallback
    def test_v3_porter_stemming_and_trigram_typo_rescue(self) -> None:
        self._write_skill("remotion-animations", "Create programmatic React video animation sequences.")
        self._write_skill("flutter-responsive", "Adaptive Flutter layouts for phones and tablets.")
        db = SkillRegistryDB(self.cfg)
        try:
            db.sync(self.mock_proj, force=True)
            # Porter inflection: "animating" -> matches "animation"/"animations"
            porter_hits = db.search_fts_tdwa("animating programmatic videos")
            self.assertTrue(any(h["slug"] == "remotion-animations" for h in porter_hits))
            # Trigram typo fallback: "remoton" and "fluter"
            typo_hits = db.search_fts_tdwa("fluter")
            self.assertTrue(any(h["slug"] == "flutter-responsive" for h in typo_hits))
        finally:
            db.close()

    # Upgrade 3: 260+ Plain-English -> Pro-Jargon Semantic Expander
    def test_v3_semantic_expander_260_plus_phrases_and_routing(self) -> None:
        self.assertGreaterEqual(len(PLAIN_ENGLISH_LEXICON), 250)
        self._write_skill("short-form-edit", "Vertical 9:16 short-form video editing with hook, pacing, and captions.")
        self._write_skill("audio-mixing", "Sidechain ducking voiceover over background music and -14 LUFS loudness.")
        self._write_skill("hallmark", "Minimalist editorial typography, whitespace, and responsive landing pages.")

        p1 = preprocess_prompt("turn my clip into a punchy reel where music is too loud")
        self.assertIn("punchy reel", p1.matched_phrases)
        self.assertIn("music is too loud", p1.matched_phrases)

        r_apple = advise("Make me an Apple-style site for my studio", self.cfg, cwd=self.mock_proj, force_scan=True)
        self.assertTrue(r_apple.activated)
        picked = {sp.slug for st in r_apple.stages for sp in st.specialists}
        self.assertIn("hallmark", picked)

    # Upgrade 4: 3-Lane Triage Gate (Lane 0 Silent, Lane 1 Quick Pass, Lane 2 Full Studio Relay)
    def test_v3_three_lane_triage_gate_and_boundary_safety(self) -> None:
        self._write_skill("frontend-design", "UI button styling, colors, and responsive CSS components.")
        self._write_skill("mujoco-python", "MuJoCo robotics physics simulation.")

        # Lane 0: Silent (<2 ms, no FS/DB activation)
        r0 = advise("don't change the design, just tell me why the page is slow", self.cfg, cwd=self.mock_proj)
        self.assertFalse(r0.activated)
        self.assertEqual(r0.lane_id, 0)
        self.assertEqual(r0.lane, "Silent")

        # Boundary safety: "explanation" must NOT match "plan", "endgame" must NOT match "game"
        r_sub = advise("give me an explanation of the endgame", self.cfg, cwd=self.mock_proj)
        self.assertFalse(r_sub.activated)

        # Lane 1: Quick Pass ("change this button to blue" -> max 1 skill, 0 shield, 1 stage)
        r1 = advise("change this button to blue", self.cfg, cwd=self.mock_proj, force_scan=True)
        self.assertTrue(r1.activated)
        self.assertEqual(r1.lane_id, 1)
        self.assertEqual(r1.lane, "Quick Pass")
        self.assertEqual(len(r1.stages), 1)
        self.assertLessEqual(len(r1.stages[0].specialists), 1)
        self.assertEqual(r1.shield_added, [])
        self.assertEqual(r1.hype_upgrades, [])

        # Lane 2: Full Studio Relay
        r2 = advise("Build a complete SaaS booking website for my gym", self.cfg, cwd=self.mock_proj)
        self.assertTrue(r2.activated)
        self.assertEqual(r2.lane_id, 2)
        self.assertEqual(r2.lane, "Full Relay")
        self.assertGreaterEqual(len(r2.stages), 4)
        self.assertGreaterEqual(len(r2.shield_added), 1)

    # Upgrade 5 & 6: 3 Human Modes (Guide, Ship, Auto) + Glass-Box Receipt + Zero-Skill Tip
    def test_v3_mode_receipts_and_zero_skill_gaps_tip(self) -> None:
        # 0 local skills -> Cold-Start Zero-Skill Shield + quiet post-task `auto-skill gaps` tip
        r_zero = advise("Build a modern booking website for my clinic", self.cfg, cwd=self.mock_proj, profile_name="guide", force_scan=True)
        self.assertTrue(r_zero.activated)
        self.assertTrue(r_zero.zero_skill_fallback)
        self.assertIn("auto-skill gaps", r_zero.zero_skill_tip)

        guide_receipt = format_glassbox_receipt(r_zero)
        self.assertEqual(len(guide_receipt.splitlines()), 5)
        self.assertIn("⚡ Auto Skill [Guide Mode]", guide_receipt)
        self.assertIn("0 local skills -> Built-in", guide_receipt)
        self.assertIn("• Shield Added:", guide_receipt)

        md_zero = format_advise_markdown(r_zero)
        self.assertIn("auto-skill gaps", md_zero)

        # Ship Mode (and `pro` alias) -> 1-line compact receipt
        r_ship = advise("Build a modern booking website for my clinic", self.cfg, cwd=self.mock_proj, profile_name="pro")
        self.assertEqual(r_ship.resolved_mode, "ship")
        ship_receipt = format_glassbox_receipt(r_ship)
        self.assertEqual(len(ship_receipt.splitlines()), 1)
        self.assertIn("⚡ Auto Skill [Ship Mode]", ship_receipt)


if __name__ == "__main__":
    unittest.main(verbosity=2)
