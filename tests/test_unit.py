"""Isolated deterministic unit tests for Auto Skill v2.0."""

from __future__ import annotations

import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.analyzer import analyze_intent
from engine.config_loader import load_config, save_user_config
from engine.db import SkillRegistryDB
from engine.env_probe import ProjectDNA, inspect_project_dna
from engine.router import advise
from engine.scanner import parse_frontmatter_and_body, parse_skill_file


class AutoSkillUnitTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmp.name)
        self.state_dir = self.tmp_path / "state"
        self.cfg = load_config(repo_root=ROOT, state_dir=self.state_dir)

        # Isolate roots so unit tests don't depend on host skill folders
        self.mock_global = self.tmp_path / "global_skills"
        self.mock_plugin = self.tmp_path / "plugin_skills"
        self.mock_vault = self.tmp_path / "vault_skills"
        self.mock_proj = self.tmp_path / "my_project"
        for d in (self.mock_global, self.mock_plugin, self.mock_vault, self.mock_proj):
            d.mkdir(parents=True, exist_ok=True)

        self.cfg.roots_cfg["global_roots"] = [
            {"path": str(self.mock_global), "scope": "global", "agent": "universal", "priority": 90, "mode": "direct"},
            {"path": str(self.mock_plugin), "scope": "plugin", "agent": "antigravity", "priority": 65, "mode": "recursive"},
        ]
        self.cfg.user_cfg["extra_vault_roots"] = [
            {"path": str(self.mock_vault), "priority": 72, "brand_lock_prefixes": ["secretbrand-"]}
        ]
        save_user_config(self.cfg)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _write_skill(self, root: Path, slug: str, desc: str, body: str = "# Heading\nWorkflow body.") -> Path:
        sdir = root / slug
        sdir.mkdir(parents=True, exist_ok=True)
        sk = sdir / "SKILL.md"
        sk.write_text(f"---\nname: {slug}\ndescription: >\n  {desc}\n---\n\n{body}\n", encoding="utf-8")
        return sk

    def test_frontmatter_multiline_and_bilingual(self) -> None:
        raw = "\ufeff---\nname: rea-video\ndescription: >\n  逆向拆解视频 Use when user asks \"how was this video made\".\n---\n# REA Heading\nStep 1.\n"
        meta, body, ok = parse_frontmatter_and_body(raw)
        self.assertTrue(ok)
        self.assertEqual(meta["name"], "rea-video")
        self.assertIn("how was this video made", meta["description"])
        self.assertIn("# REA Heading", body)

    def test_priority_deduplication(self) -> None:
        self._write_skill(self.mock_plugin / "pkg" / "skills", "video-qa", "Old plugin video qa")
        winner = self._write_skill(self.mock_global, "video-qa", "Global canonical video qa")

        db = SkillRegistryDB(self.cfg)
        try:
            stats = db.sync(self.mock_proj, force=True)
            self.assertEqual(stats.total_files_found, 2)
            self.assertEqual(stats.unique_skills, 1)
            sk = db.get_skill("video-qa")
            self.assertIsNotNone(sk)
            assert sk is not None
            self.assertEqual(Path(sk["path"]).resolve(), winner.resolve())
            self.assertEqual(sk["duplicate_count"], 2)
        finally:
            db.close()

    def test_triage_gate_silence_vs_activation(self) -> None:
        dna = inspect_project_dna(self.mock_proj)
        for silent_prompt in [
            "hi",
            "git status",
            "fix typo in readme",
            "rename variable x to count",
            "what is HTTP?",
        ]:
            intent = analyze_intent(silent_prompt, self.cfg, dna)
            self.assertFalse(intent.should_activate, f"Should stay silent on: {silent_prompt}")

        for active_prompt in [
            "Edit this raw clip into an Instagram reel with kinetic typography",
            "Build me a booking website for my gym",
            "Reverse engineer this reference video using REA",
        ]:
            intent = analyze_intent(active_prompt, self.cfg, dna)
            self.assertTrue(intent.should_activate, f"Should activate on: {active_prompt}")

    def test_brand_lock_and_gated_domain_isolation(self) -> None:
        self._write_skill(self.mock_vault, "secretbrand-reel", "Brand-locked reel video editor for secretbrand")
        self._write_skill(self.mock_vault, "kinetic-typography", "Animate headlines, split-text, kinetic typography video")
        self._write_skill(self.mock_global, "clinvar-database", "Genomics variant sequence pathogenicity lookup in ClinVar DNA")
        self._write_skill(self.mock_global, "video-qa", "Verify rendered video sequence with ffprobe and contact sheet")

        # Generic video sequence prompt MUST NOT leak secretbrand-reel or clinvar-database!
        res = advise("Edit a video sequence with animated kinetic text", self.cfg, cwd=self.mock_proj, force_scan=True)
        self.assertTrue(res.activated)
        chosen = {sp.slug for st in res.stages for sp in st.specialists}
        self.assertIn("kinetic-typography", chosen)
        self.assertNotIn("secretbrand-reel", chosen)
        self.assertNotIn("clinvar-database", chosen)

        # Explicit brand prompt MUST unlock secretbrand-reel!
        res_brand = advise("Make a secretbrand reel video", self.cfg, cwd=self.mock_proj)
        chosen_brand = {sp.slug for st in res_brand.stages for sp in st.specialists}
        self.assertIn("secretbrand-reel", chosen_brand)

        # Explicit genomics prompt MUST unlock clinvar-database!
        res_bio = advise("Check ClinVar pathogenicity for human genomics DNA variant", self.cfg, cwd=self.mock_proj)
        chosen_bio = {sp.slug for st in res_bio.stages for sp in st.specialists}
        self.assertIn("clinvar-database", chosen_bio)

    def test_conflict_blocking_and_redesign_rule(self) -> None:
        self._write_skill(self.mock_global, "minimal", "Minimal stripped-back UI design style for websites")
        self._write_skill(self.mock_global, "neobrutalism", "Neobrutalism bold borders vivid UI design style for websites")
        self._write_skill(self.mock_global, "hallmark", "Design skill for new websites from scratch")
        self._write_skill(self.mock_global, "redesign-existing-projects", "Redesign and upgrade existing websites UI")

        res_redesign = advise("Redesign my existing website UI with modern style", self.cfg, cwd=self.mock_proj, force_scan=True)
        chosen = {sp.slug for st in res_redesign.stages for sp in st.specialists}
        # Cannot contain both minimal AND neobrutalism, nor both hallmark AND redesign-existing-projects
        self.assertLessEqual(len(chosen & {"minimal", "neobrutalism"}), 1)
        self.assertIn("redesign-existing-projects", chosen)
        self.assertNotIn("hallmark", chosen)

    def test_bandit_feedback_monotonic(self) -> None:
        self._write_skill(self.mock_global, "audio-mixing", "Mix audio and music to -14 LUFS loudness")
        db = SkillRegistryDB(self.cfg)
        try:
            db.sync(self.mock_proj, force=True)
            w_before = db.get_feedback_weights().get("audio-mixing", 0.5)
            db.record_feedback("audio-mixing", success=True)
            db.record_feedback("audio-mixing", success=True)
            w_after = db.get_feedback_weights()["audio-mixing"]
            self.assertGreater(w_after, w_before)
        finally:
            db.close()

    def test_hook_stdin_claude_json(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(ROOT / "auto_skill.py"), "hook", "--agent", "claude-json"],
            input=json.dumps({"prompt": "hi"}),
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout.strip(), "")

    def test_always_on_triggers_install_and_clean_remove(self) -> None:
        from engine.triggers import detect_trigger_status, install_auto_triggers, remove_auto_triggers

        fake_home = self.tmp_path / "fake_home"
        (fake_home / ".claude").mkdir(parents=True)
        (fake_home / ".codex").mkdir(parents=True)
        (fake_home / ".gemini").mkdir(parents=True)

        # Pre-populate existing Claude settings to ensure zero clobbering
        claude_settings = fake_home / ".claude" / "settings.json"
        claude_settings.write_text(
            json.dumps({"theme": "dark", "hooks": {"PreToolUse": [{"matcher": "Bash"}]}}, indent=2),
            encoding="utf-8",
        )
        (fake_home / ".codex" / "AGENTS.md").write_text("# My Existing Rules\n", encoding="utf-8")

        res_in = install_auto_triggers(self.cfg, home_dir=fake_home)
        self.assertEqual(res_in["claude_hook (~/.claude/settings.json)"], "installed")
        st = detect_trigger_status(home_dir=fake_home)
        self.assertTrue(st["claude_hook"])
        self.assertTrue(st["codex_rule"])
        self.assertTrue(st["antigravity_gemini_rule"])

        # Existing settings & rules MUST remain intact
        saved = json.loads(claude_settings.read_text(encoding="utf-8"))
        self.assertEqual(saved["theme"], "dark")
        self.assertEqual(len(saved["hooks"]["PreToolUse"]), 1)
        self.assertIn("# My Existing Rules", (fake_home / ".codex" / "AGENTS.md").read_text(encoding="utf-8"))

        # Idempotent re-run
        res_again = install_auto_triggers(self.cfg, home_dir=fake_home)
        self.assertEqual(res_again["claude_hook (~/.claude/settings.json)"], "unchanged")

        # Clean uninstall removes ONLY Auto Skill blocks/hooks
        remove_auto_triggers(home_dir=fake_home)
        st_after = detect_trigger_status(home_dir=fake_home)
        self.assertFalse(st_after["claude_hook"])
        self.assertFalse(st_after["codex_rule"])
        saved_after = json.loads(claude_settings.read_text(encoding="utf-8"))
        self.assertEqual(saved_after["theme"], "dark")
        self.assertIn("# My Existing Rules", (fake_home / ".codex" / "AGENTS.md").read_text(encoding="utf-8"))

    def test_zero_skill_shield_day_zero_fallback(self) -> None:
        """Brand-new user with 0 installed skills MUST still receive full SOP checklists."""
        from engine.cli import format_advise_markdown, format_glassbox_receipt

        res = advise("Make me a booking website for my gym", self.cfg, cwd=self.mock_proj, profile_name="guide", force_scan=True)
        self.assertTrue(res.activated)
        self.assertTrue(res.zero_skill_fallback)
        self.assertGreaterEqual(len(res.stages), 5)
        for st in res.stages:
            self.assertEqual(len(st.specialists), 0)
            self.assertGreaterEqual(len(st.builtin_checklist), 1)
        receipt = format_glassbox_receipt(res)
        self.assertIn("0 local skills -> Built-in", receipt)
        self.assertIn('skip shield', receipt)
        md = format_advise_markdown(res)
        self.assertIn("[Built-In Shield]", md)

    def test_inline_steering_controls_and_dual_lane(self) -> None:
        self._write_skill(self.mock_global, "hallmark", "Design skill for websites and new pages")
        self._write_skill(self.mock_global, "web-perf", "Audit website performance and Lighthouse scores")

        # 1. "skip shield" -> silent 0-token bypass
        r_skip = advise("Build me a gym website skip shield", self.cfg, cwd=self.mock_proj, force_scan=True)
        self.assertFalse(r_skip.activated)
        self.assertEqual(r_skip.override_control, "skip_shield")

        # 2. "stop after Plan" -> truncates relay right after Plan stage
        r_stop = advise("Build me a gym website and stop after Plan", self.cfg, cwd=self.mock_proj)
        self.assertTrue(r_stop.activated)
        self.assertEqual(r_stop.stop_after_stage, "plan")
        self.assertEqual([st.stage_id for st in r_stop.stages], ["plan"])

        # 3. Focused edit -> Lane 1 Quick Pass (max 1 stage, max 1 specialist, no Beginner Shield)
        r_quick = advise("Add dark mode toggle to our website", self.cfg, cwd=self.mock_proj)
        self.assertTrue(r_quick.activated)
        self.assertEqual(r_quick.lane, "Quick Pass")
        self.assertEqual(r_quick.lane_id, 1)
        self.assertEqual(len(r_quick.stages), 1)
        self.assertLessEqual(sum(len(s.specialists) for s in r_quick.stages), 1)
        self.assertEqual(r_quick.shield_added, [])

    def test_three_modes_and_all_legacy_profile_aliases(self) -> None:
        from engine.router import resolve_mode_settings

        expected_map = {
            "guide": "guide",
            "ship": "ship",
            "auto": "auto",
            "beginner": "guide",
            "creator": "guide",
            "pro": "ship",
            "advanced": "ship",
            "lean": "ship",
            "autopilot": "auto",
            "swarm": "auto",
            "deep": "auto",
        }
        for alias, target_mode in expected_map.items():
            m = resolve_mode_settings(self.cfg, alias)
            self.assertEqual(m["resolved_mode"], target_mode, f"Alias {alias} failed mapping")
        self.assertTrue(resolve_mode_settings(self.cfg, "beginner")["plain_summaries"])
        self.assertTrue(resolve_mode_settings(self.cfg, "swarm")["swarm_split"])

    def test_skill_forge_create_and_validate_spec_and_secrets(self) -> None:
        from engine.forge import forge_create_skill, validate_skill_path

        created = forge_create_skill(
            self.cfg,
            raw_name="Release Notes Maker",
            summary="Generate crisp semantic release notes from git commits",
            domain="engineering",
            target="project",
            cwd=self.mock_proj,
        )
        self.assertTrue(created["ok"])
        self.assertEqual(created["slug"], "release-notes-maker")
        self.assertTrue(created["validation"]["valid"])
        self.assertGreaterEqual(created["validation"]["score"], 95)

        # Negative test: secret leak MUST fail validation
        bad_dir = self.mock_proj / ".agents" / "skills" / "leaky-skill"
        bad_dir.mkdir(parents=True, exist_ok=True)
        bad_md = bad_dir / "SKILL.md"
        bad_md.write_text(
            "---\nname: leaky-skill\ndescription: Use when testing secrets.\n---\n# Body\nAPI_KEY=sk-ant-1234567890abcdef\n",
            encoding="utf-8",
        )
        rep_bad = validate_skill_path(self.cfg, bad_md, check_confusability=False)
        self.assertFalse(rep_bad.valid)
        self.assertTrue(any("secret" in e.lower() for e in rep_bad.errors))

    def test_dogfood_own_auto_skill_md_passes_spec_100(self) -> None:
        from engine.forge import validate_skill_path

        rep = validate_skill_path(self.cfg, ROOT / "skill" / "auto-skill" / "SKILL.md", check_confusability=False)
        self.assertTrue(rep.valid, f"Own SKILL.md failed spec validation: {rep.errors}")
        self.assertEqual(rep.score, 100, f"Own SKILL.md warnings: {rep.warnings}")

    def test_eval_flywheel_summary(self) -> None:
        from engine.eval_loop import run_eval_summary

        advise("Make me a gym booking website", self.cfg, cwd=self.mock_proj, force_scan=True)
        advise("Build a site skip shield", self.cfg, cwd=self.mock_proj)
        ev = run_eval_summary(self.cfg)
        self.assertTrue(ev.zero_skill_shield_check_passed)
        self.assertGreaterEqual(ev.traces_analyzed, 2)
        self.assertEqual(ev.skip_shield_overrides, 1)


if __name__ == "__main__":
    unittest.main()
