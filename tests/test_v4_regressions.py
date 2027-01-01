"""Focused regression tests for Auto Skill v4 fixes, perf optimizations, and Boss-Mode upgrades."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.config_loader import load_config
from engine.env_probe import _ENV_MEM_CACHE, ProjectDNA, _probe_env_cached
from engine.receipt import _clean_summary, format_advise_markdown, format_glassbox_receipt
from engine.router import AdviseResult, RankedSpecialist, _score_candidate, advise
from engine.shield import RelayStagePlan
from engine.triage import analyze_intent
from engine.triggers import build_rule_block, verify_trigger_health


def _make_empty_dna() -> ProjectDNA:
    return ProjectDNA(
        cwd=Path("."),
        project_root=Path("."),
        detected_stacks=[],
        inferred_domains=[],
        has_existing_ui=False,
        media_files_present=False,
        brand_tokens=[],
    )


class TestV4Regressions(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)
        os.environ["AUTO_SKILL_HOME"] = str(self.tmp_dir / "state")
        self.cfg = load_config()
        self.dna = _make_empty_dna()

    def tearDown(self) -> None:
        os.environ.pop("AUTO_SKILL_HOME", None)
        self._tmp.cleanup()

    def test_stop_after_qa_override(self) -> None:
        intent = analyze_intent(
            "Build a modern landing page for my studio, stop after QA",
            self.cfg,
            self.dna,
        )
        self.assertTrue(intent.should_activate)
        self.assertEqual(intent.stop_after_stage, "qa")

    def test_lane1_compress_multiword_tail(self) -> None:
        intent = analyze_intent(
            "Compress this mp4 file so it fits under 25MB",
            self.cfg,
            self.dna,
        )
        self.assertTrue(intent.should_activate)
        self.assertEqual(intent.lane_id, 1)

    def test_lane1_noise_hinglish_reorder(self) -> None:
        for prompt in (
            "🎨 CHANGE THIS BUTTON COLOR TO DARK BLUE!!!",
            "is button ka color dark blue kar de",
            "to dark blue, change this button color",
            "login bug fix kar do jahan form crash ho raha hai",
        ):
            intent = analyze_intent(prompt, self.cfg, self.dna)
            self.assertEqual(intent.lane_id, 1, f"Expected Lane 1 for: {prompt}")

    def test_no_flutter_or_video_hijack_on_backend_or_python(self) -> None:
        fastapi = analyze_intent(
            "Create a Python FastAPI backend with JWT authentication and Postgres",
            self.cfg,
            self.dna,
        )
        self.assertNotEqual(fastapi.archetype_id, "mobile_flutter_app")

        py_script = analyze_intent(
            "Write a Python script that watches a folder and organizes downloaded PDFs automatically",
            self.cfg,
            self.dna,
        )
        self.assertNotEqual(py_script.archetype_id, "short_video_reel")

        sec = analyze_intent(
            "Review my REST API endpoints for security vulnerabilities and auth bugs",
            self.cfg,
            self.dna,
        )
        self.assertNotEqual(sec.archetype_id, "mobile_flutter_app")

    def test_3d_low_poly_activates_3d_game(self) -> None:
        intent = analyze_intent(
            "Model a stylized low-poly desk lamp and render a turntable animation for my portfolio",
            self.cfg,
            self.dna,
        )
        self.assertTrue(intent.should_activate)
        self.assertIn("3d-game", intent.active_domains)

    def test_marketing_site_no_writing_marketing_leak(self) -> None:
        intent = analyze_intent(
            "Add smooth scroll animations and spring micro-interactions to our React marketing site",
            self.cfg,
            self.dna,
        )
        self.assertTrue(intent.should_activate)
        self.assertNotIn("writing-marketing", intent.active_domains)

    def test_router_guards_gemini_api_and_dt_obs(self) -> None:
        from engine.env_probe import EnvSnapshot

        env = EnvSnapshot(binaries={"python": True}, mcp_servers=[], taste_files=[], project_dna=self.dna)
        intent_audio = analyze_intent("Mix my podcast audio to -14 LUFS", self.cfg, self.dna)
        gemini_skill = {
            "slug": "gemini-api-dev",
            "name": "gemini-api-dev",
            "domains": ["sound-audio", "ai-agents"],
            "roles": ["build"],
            "required_tools": [],
            "priority": 80,
            "raw_bm25": 5.0,
            "description": "Gemini API SDK for voice and audio",
        }
        sc, _ = _score_candidate(gemini_skill, 5.0, "build", intent_audio, env, {}, {}, set())
        self.assertEqual(sc, -1.0)

        intent_ui = analyze_intent("Center this navbar logo", self.cfg, self.dna)
        dt_skill = {
            "slug": "dt-obs-hosts",
            "name": "dt-obs-hosts",
            "domains": ["qa-ops"],
            "roles": ["build"],
            "required_tools": [],
            "priority": 80,
            "raw_bm25": 5.0,
            "description": "Dynatrace observability hosts",
        }
        sc_dt, _ = _score_candidate(dt_skill, 5.0, "build", intent_ui, env, {}, {}, set())
        self.assertEqual(sc_dt, -1.0)

    def test_env_cache_rejects_bad_timestamps_and_empty_bins(self) -> None:
        cache_path = self.cfg.env_cache_path
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        for bad_payload in (
            '{"ts": Infinity, "binaries": {"python": true}, "mcp_servers": []}',
            '{"ts": 9999999999, "binaries": {"python": true}, "mcp_servers": []}',
            json.dumps({"ts": time.time(), "binaries": {}, "mcp_servers": []}),
        ):
            _ENV_MEM_CACHE.pop(str(cache_path), None)
            cache_path.write_text(bad_payload, encoding="utf-8")
            with patch("engine.env_probe.shutil.which", return_value="C:/bin/python.exe"):
                bins, _mcps = _probe_env_cached(self.cfg, force_refresh=False)
            self.assertGreater(len(bins), 0)

    def test_trigger_dedup_and_health_verifier(self) -> None:
        entry_py = (self.cfg.repo_root / "auto_skill.py").resolve()
        hook_block = build_rule_block(entry_py, has_hook=True)
        self.assertIn("do NOT re-run", hook_block)
        plain_block = build_rule_block(entry_py, has_hook=False)
        self.assertIn("--stdin", plain_block)

        fake_home = self.tmp_dir / "home"
        (fake_home / ".claude").mkdir(parents=True)
        (fake_home / ".gemini").mkdir(parents=True)
        (fake_home / ".claude" / "settings.json").write_text("{bad json", encoding="utf-8")
        (fake_home / ".gemini" / "GEMINI.md").write_text(
            "<!-- AUTO-SKILL:START -->\nC:/old/moved/auto_skill.py\n<!-- AUTO-SKILL:END -->\n",
            encoding="utf-8",
        )
        health = verify_trigger_health(self.cfg, home_dir=fake_home)
        self.assertEqual(health["claude_hook"], "invalid-json")
        self.assertEqual(health["antigravity_gemini_rule"], "stale-path")
        self.assertEqual(health["codex_rule"], "missing")

    def test_boss_receipt_formatting(self) -> None:
        self.assertFalse(_clean_summary("alpha beta gamma delta epsilon", 14).endswith("d…"))
        specs = [
            RankedSpecialist(
                slug=f"skill-{i}",
                name=f"skill-{i}",
                path=f"/p/{i}/SKILL.md",
                score=0.9,
                domains=["design-ui"],
                roles=["build"],
                scope="global",
                summary="A very clear and concise summary describing this specialist tool well",
                missing_tools=(["dart"] if i == 0 else []),
            )
            for i in range(7)
        ]
        res = AdviseResult(
            activated=True,
            triage_reason="test",
            profile="guide",
            resolved_mode="guide",
            mode_label="Guide",
            interaction_mode="balanced",
            lane="Full Relay",
            lane_id=2,
            stop_after_stage="",
            override_control="",
            zero_skill_fallback=False,
            zero_skill_tip="",
            plain_summaries=True,
            swarm_split=False,
            elapsed_ms=4.2,
            total_files_indexed=10,
            unique_skills_indexed=7,
            archetype_id="security_audit",
            archetype_label="Security Audit",
            active_domains=["security"],
            shield_added=["QA"],
            detected_stacks=[],
            ready_tools=["python"],
            missing_tools=[],
            taste_locks=["DESIGN.md"],
            stages=[
                RelayStagePlan(
                    stage_id="design",
                    stage_label="Stage 1 — Design",
                    handoff_contract="Spec",
                    implicit_why="Lock visual direction",
                    swarm_owner="lead",
                    specialists=specs,
                    builtin_checklist=[],
                )
            ],
            hype_upgrades=[],
            gaps=[],
        )
        rcpt = format_glassbox_receipt(res)
        self.assertIn("Taste: 1 locked", rcpt)
        self.assertIn("skill-6", rcpt)
        self.assertIn('"stop after Design"', rcpt)
        md = format_advise_markdown(res)
        self.assertIn("▶ Start: skill-1 -> /p/1/SKILL.md", md)

    def test_cli_hook_malformed_json_and_advise_stdin(self) -> None:
        env = dict(os.environ)
        env["AUTO_SKILL_HOME"] = str(self.tmp_dir / "state")
        entry = str(ROOT / "auto_skill.py")

        p_bad = subprocess.run(
            [sys.executable, entry, "hook", "--agent", "claude-json"],
            input="{bad json\x00",
            text=True,
            capture_output=True,
            env=env,
            timeout=10,
        )
        self.assertEqual(p_bad.returncode, 0)
        self.assertEqual(p_bad.stdout.strip(), "")

        p_stdin = subprocess.run(
            [sys.executable, entry, "advise", "--stdin", "--format", "json"],
            input='Build a modern SaaS landing page with "quotes" and $dollars',
            text=True,
            capture_output=True,
            env=env,
            timeout=15,
        )
        self.assertEqual(p_stdin.returncode, 0, p_stdin.stderr)
        data = json.loads(p_stdin.stdout)
        self.assertTrue(data["activated"])


if __name__ == "__main__":
    unittest.main()
