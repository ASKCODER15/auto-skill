"""Isolated tests for Negation Scrubber, Negative Anti-Leak Guard & Read-Only Question Gate."""

from __future__ import annotations

import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.config_loader import load_config, save_user_config
from engine.negation import scrub_negations
from engine.router import advise


class NegationAndReadOnlyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmp.name)
        self.state_dir = self.tmp_path / "state"
        self.cfg = load_config(repo_root=ROOT, state_dir=self.state_dir)

        self.mock_global = self.tmp_path / "global_skills"
        self.mock_proj = self.tmp_path / "my_project"
        self.mock_global.mkdir(parents=True, exist_ok=True)
        self.mock_proj.mkdir(parents=True, exist_ok=True)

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

        # Seed representative specialist skills across domains
        self._write_skill(
            "frontend-design",
            "Distinctive UI/UX visual design, CSS styling, Tailwind layouts, and web aesthetics.",
            "# Frontend Design\nBuild responsive CSS and UI layouts.",
        )
        self._write_skill(
            "kinetic-typography",
            "Kinetic typography, animated fonts, and motion graphics title sequences.",
            "# Kinetic Typography\nAnimate expressive headline typography.",
        )
        self._write_skill(
            "motion-graphics",
            "GSAP animations, Remotion video motion graphics, and animated launch reels.",
            "# Motion Graphics\nCreate animated video motion graphics.",
        )
        self._write_skill(
            "sqlite-backend",
            "SQLite FTS5 database query optimization, timeout debugging, backend APIs, and Python refactoring.",
            "# SQLite Backend\nOptimize SQLite queries, indexes, and backend helpers.",
        )
        self._write_skill(
            "security-audit",
            "Security audit, vulnerability scanning, OWASP checks, and auth hardening.",
            "# Security Audit\nAudit authentication and security controls.",
        )
        self._write_skill(
            "web-landing-builder",
            "Build clean HTML/React landing pages, forms, and 404 pages with zero-dependency architecture.",
            "# Web Landing Builder\nBuild production web landing pages and forms.",
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _write_skill(self, slug: str, desc: str, body: str) -> None:
        sdir = self.mock_global / slug
        sdir.mkdir(parents=True, exist_ok=True)
        (sdir / "SKILL.md").write_text(
            f"---\nname: {slug}\ndescription: >\n  {desc}\n---\n\n{body}\n",
            encoding="utf-8",
        )

    def _all_picked_slugs(self, res) -> set[str]:
        core = {sp.slug for st in res.stages for sp in st.specialists}
        hype = {h.slug for h in res.hype_upgrades}
        return core | hype

    # 1. Original real-world bug report
    def test_01_negated_design_plus_readonly_question_is_silent(self) -> None:
        res = advise(
            "don't change the design, just tell me why the page is slow",
            self.cfg,
            cwd=self.mock_proj,
        )
        self.assertFalse(res.activated)
        self.assertEqual(res.stages, [])

    # 2. Negated CSS + positive SQLite backend fix
    def test_02_do_not_touch_css_fix_sqlite_timeout(self) -> None:
        res = advise(
            "do not touch the CSS, just fix the SQLite query timeout",
            self.cfg,
            cwd=self.mock_proj,
        )
        self.assertTrue(res.activated)
        picked = self._all_picked_slugs(res)
        self.assertIn("sqlite-backend", picked)
        self.assertNotIn("frontend-design", picked)
        self.assertNotIn("kinetic-typography", picked)
        self.assertNotIn("design-ui", res.active_domains)

    # 3. Positive web build without animations or video
    def test_03_build_landing_page_without_animations_or_video(self) -> None:
        res = advise(
            "build a landing page without animations or video",
            self.cfg,
            cwd=self.mock_proj,
        )
        self.assertTrue(res.activated)
        picked = self._all_picked_slugs(res)
        self.assertNotIn("motion-graphics", picked)
        self.assertNotIn("kinetic-typography", picked)
        self.assertNotIn("video-motion", res.active_domains)

    # 4. Skip security audit, refactor auth helper
    def test_04_skip_security_audit_refactor_auth_helper(self) -> None:
        res = advise(
            "skip security audit for now, just refactor the auth helper",
            self.cfg,
            cwd=self.mock_proj,
        )
        self.assertTrue(res.activated)
        picked = self._all_picked_slugs(res)
        self.assertNotIn("security-audit", picked)
        self.assertNotIn("security", res.active_domains)
        self.assertNotIn("security", [st.stage_id for st in res.stages])

    # 5. Protected technical phrase: "404 not found"
    def test_05_protected_404_not_found_routes_normally(self) -> None:
        neg = scrub_negations("fix the 404 not found page")
        self.assertIn("404 not found", neg.cleaned_prompt.lower())
        self.assertEqual(neg.negated_clauses, [])
        res = advise("fix the 404 not found page", self.cfg, cwd=self.mock_proj)
        self.assertTrue(res.activated)

    # 6. Protected technical phrases: "no-code" & "zero-dependency"
    def test_06_protected_nocode_and_zero_dependency(self) -> None:
        prompt = "build a no-code form builder with zero-dependency backend"
        neg = scrub_negations(prompt)
        self.assertIn("no-code", neg.cleaned_prompt.lower())
        self.assertIn("zero-dependency", neg.cleaned_prompt.lower())
        self.assertEqual(neg.negated_clauses, [])
        res = advise(prompt, self.cfg, cwd=self.mock_proj)
        self.assertTrue(res.activated)

    # 7. Pure read-only explanation question
    def test_07_explain_react_rerenders_is_silent(self) -> None:
        res = advise("explain why React re-renders here", self.cfg, cwd=self.mock_proj)
        self.assertFalse(res.activated)

    # 8. Pure read-only "what does ... do?" question
    def test_08_what_does_sqlite_fts5_do_is_silent(self) -> None:
        res = advise(
            "what does this SQLite FTS5 query do under the hood?",
            self.cfg,
            cwd=self.mock_proj,
        )
        self.assertFalse(res.activated)

    # 9. Diagnostic question WITH an explicit action verb ("fix") MUST still activate
    def test_09_question_with_fix_action_verb_activates(self) -> None:
        res = advise(
            "why is my SQLite query slow? fix the missing index",
            self.cfg,
            cwd=self.mock_proj,
        )
        self.assertTrue(res.activated)
        self.assertIn("sqlite-backend", self._all_picked_slugs(res))

    # 10. "leave ... alone, instead ..." contrastive pivot
    def test_10_leave_typography_alone_instead_optimize_backend(self) -> None:
        res = advise(
            "leave the typography alone, instead optimize the backend SQLite API",
            self.cfg,
            cwd=self.mock_proj,
        )
        self.assertTrue(res.activated)
        picked = self._all_picked_slugs(res)
        self.assertNotIn("kinetic-typography", picked)
        self.assertIn("sqlite-backend", picked)

    # 11. "keep ... untouched, only ..." contrastive pivot
    def test_11_keep_styling_untouched_only_add_endpoint(self) -> None:
        res = advise(
            "keep the styling untouched, only add a SQLite export endpoint",
            self.cfg,
            cwd=self.mock_proj,
        )
        self.assertTrue(res.activated)
        picked = self._all_picked_slugs(res)
        self.assertNotIn("frontend-design", picked)
        self.assertIn("sqlite-backend", picked)

    # 12. Performance budget: <1 ms scrub overhead & <30 ms warm routing
    def test_12_performance_budget_under_1ms_scrub_and_30ms_warm_route(self) -> None:
        # Warm up SQLite index
        advise("build a landing page without animations", self.cfg, cwd=self.mock_proj)

        t0 = time.perf_counter()
        for _ in range(100):
            scrub_negations("don't change the design, just tell me why the page is slow")
        avg_scrub_ms = ((time.perf_counter() - t0) * 1000.0) / 100.0
        self.assertLess(avg_scrub_ms, 1.0, f"Scrubbing too slow: {avg_scrub_ms:.3f}ms")

        res = advise(
            "do not touch the CSS, just fix the SQLite query timeout",
            self.cfg,
            cwd=self.mock_proj,
        )
        self.assertLess(res.elapsed_ms, 30.0, f"Warm routing too slow: {res.elapsed_ms}ms")


if __name__ == "__main__":
    unittest.main(verbosity=2)
