"""Regression tests for Auto Skill v3.0.1 deep audit fixes."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from engine.config_loader import load_config
from engine.forge import forge_create_skill
from engine.registry import SYNC_COOLDOWN_SEC, SkillRegistryDB
from engine.router import advise

AUTO_SKILL_DIR = Path(__file__).resolve().parent.parent


class TestAuditRegressions(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.cfg = load_config()
        cls.cwd = AUTO_SKILL_DIR
        # Warm index once
        advise("build a landing page", cls.cfg, cwd=cls.cwd, profile_name="guide")

    def test_bm25_six_column_weights_and_cooldown(self) -> None:
        self.assertGreaterEqual(SYNC_COOLDOWN_SEC, 300.0)
        db = SkillRegistryDB(self.cfg)
        try:
            cols = [r[1] for r in db.conn.execute("PRAGMA table_info(skills_fts)").fetchall()]
            self.assertEqual(len(cols), 6)
            self.assertEqual(cols[0], "slug")
        finally:
            db.close()

    def test_negation_blocks_login_and_auth_leak_case12(self) -> None:
        res = advise(
            "build a landing page without animations or login",
            self.cfg,
            cwd=self.cwd,
            profile_name="guide",
        )
        self.assertEqual(res.lane_id, 2)
        all_slugs = [sp.slug for st in res.stages for sp in st.specialists] + [h.slug for h in res.hype_upgrades]
        for bad in ("animation", "motion", "video", "remotion", "gsap", "auth", "login", "turnstile"):
            leaks = [s for s in all_slugs if bad in s.lower()]
            self.assertEqual(leaks, [], f"Negated term '{bad}' leaked into {leaks}")

    def test_typo_rescue_and_gibberish_silence_case14(self) -> None:
        res = advise(
            "buid a websit for my coffe shop with dark them and animatons",
            self.cfg,
            cwd=self.cwd,
            profile_name="guide",
        )
        self.assertEqual(res.lane_id, 2)
        self.assertTrue(any(d in res.active_domains for d in ("design-ui", "engineering")))

        # Gibberish must remain Lane 0 Silent (0% false positive)
        gib = advise("asdf qwer zxcv hjkl blarg", self.cfg, cwd=self.cwd, profile_name="guide")
        self.assertEqual(gib.lane_id, 0)
        self.assertFalse(gib.activated)

    def test_vague_three_word_prompt_case15(self) -> None:
        res = advise("make it pop", self.cfg, cwd=self.cwd, profile_name="guide")
        self.assertEqual(res.lane_id, 2)
        self.assertTrue(res.activated)

    def test_lane1_quick_pass_with_adjectives_cases_08_10(self) -> None:
        r8 = advise("fix the mobile UI overflow on my Flutter profile screen", self.cfg, cwd=self.cwd, profile_name="guide")
        self.assertEqual(r8.lane_id, 1)

        r10 = advise("fix this slow PostgreSQL query causing timeouts in production", self.cfg, cwd=self.cwd, profile_name="guide")
        self.assertEqual(r10.lane_id, 1)
        picks10 = [sp.slug for st in r10.stages for sp in st.specialists]
        self.assertFalse(any("mongodb" in s for s in picks10))

    def test_photo_image_and_audio_archetypes_cases_02_03_05(self) -> None:
        r2 = advise("retouch my portrait photo and apply warm film color grading", self.cfg, cwd=self.cwd, profile_name="guide")
        self.assertEqual(r2.archetype_id, "photo_image_studio")
        self.assertNotIn("video-motion", r2.active_domains)

        r3 = advise("generate a photorealistic product hero image for my coffee brand", self.cfg, cwd=self.cwd, profile_name="guide")
        self.assertEqual(r3.archetype_id, "photo_image_studio")
        picks3 = [sp.slug for st in r3.stages for sp in st.specialists]
        self.assertFalse(any(bad in s for s in picks3 for bad in ("launch-video", "motionmaxxing")))

        r5 = advise("polish my podcast audio, remove background noise, and normalize loudness to -14 LUFS", self.cfg, cwd=self.cwd, profile_name="guide")
        self.assertEqual(r5.archetype_id, "audio_podcast_studio")
        picks5 = [sp.slug for st in r5.stages for sp in st.specialists]
        self.assertFalse(any("video" in s for s in picks5))

    def test_python_csv_no_video_or_geo_leak_case09(self) -> None:
        r9 = advise(
            "write a Python automation script to scrape invoices and export clean CSV reports",
            self.cfg,
            cwd=self.cwd,
            profile_name="guide",
        )
        picks9 = [sp.slug for st in r9.stages for sp in st.specialists]
        self.assertFalse(any(s.startswith("aef-") or "moviepy" in s for s in picks9))

    def test_hybrid_multi_domain_merge_case20(self) -> None:
        r20 = advise(
            "build a portfolio site and edit a 15s promo video",
            self.cfg,
            cwd=self.cwd,
            profile_name="guide",
        )
        self.assertEqual(r20.lane_id, 2)
        self.assertIn("+", r20.archetype_label)
        self.assertIn("video-motion", r20.active_domains)
        self.assertTrue("design-ui" in r20.active_domains or "engineering" in r20.active_domains)

    def test_zero_skill_warm_caching_and_forge_force_sync(self) -> None:
        with tempfile.TemporaryDirectory(prefix="autoskill_zero_test_") as td:
            tmp = Path(td)
            (tmp / ".git").mkdir()
            zcfg = load_config()
            zcfg.state_dir = tmp
            zcfg.roots_cfg = {
                "global_roots": [],
                "project_relative_roots": [{"rel": ".agents/skills", "agent": "universal", "priority": 100}],
            }
            zcfg.user_cfg = dict(zcfg.user_cfg, extra_vault_roots=[], eval_trace_logging=False)

            r_cold = advise("build a gym booking website with class schedule", zcfg, cwd=tmp, profile_name="guide")
            self.assertTrue(r_cold.zero_skill_fallback)
            self.assertEqual(r_cold.unique_skills_indexed, 0)

            # Second call should hit warm cooldown cache (<30ms) even with 0 skills
            r_warm = advise("build a gym booking website with class schedule", zcfg, cwd=tmp, profile_name="guide")
            self.assertTrue(r_warm.zero_skill_fallback)
            self.assertLess(r_warm.elapsed_ms, 30.0)

            # Forge creates a new project skill and MUST bypass cooldown (force=True)
            forged = forge_create_skill(
                cfg=zcfg,
                raw_name="invoice-csv-cleaner",
                summary="Clean and normalize scraped invoice CSV files.",
                domain="data-productivity",
                target="project",
                cwd=tmp,
            )
            self.assertTrue(forged["ok"])
            self.assertEqual(forged["indexed_unique_skills"], 1)


if __name__ == "__main__":
    unittest.main()
