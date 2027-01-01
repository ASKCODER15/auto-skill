"""Property-based fuzzing, mathematical invariants & swarm-bug regression suite (v4.0)."""

from __future__ import annotations

import io
import os
import random
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.config_loader import load_config
from engine.forge import forge_create_skill
from engine.registry import SkillRegistryDB
from engine.router import advise

AUTO_SKILL_DIR = Path(__file__).resolve().parent.parent


class TestFuzzAndInvariants(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.cfg = load_config()
        cls.cwd = AUTO_SKILL_DIR
        advise("build a landing page", cls.cfg, cwd=cls.cwd, profile_name="guide")

    def test_invariant_50_random_gibberish_strings_zero_false_positives(self) -> None:
        rng = random.Random(42)
        alphabet = "bcdfghjklmnpqrstvwxz"
        prefixes = ["", "build ", "make ", "create ", "fix "]
        for i in range(50):
            words = [
                "".join(rng.choice(alphabet) for _ in range(rng.randint(4, 7)))
                for _ in range(rng.randint(3, 6))
            ]
            prompt = prefixes[i % len(prefixes)] + " ".join(words)
            res = advise(prompt, self.cfg, cwd=self.cwd, profile_name="guide")
            self.assertEqual(
                res.lane_id,
                0,
                f"Gibberish false positive on {prompt!r}: lane={res.lane_id} dom={res.active_domains}",
            )

    def test_invariant_double_negations_stay_positive(self) -> None:
        cases = [
            "don't skip tests when building my web app",
            "never avoid security audits on this REST API",
            "don't leave out audio mixing for my reel",
            "don't omit CSS styling on this landing page",
            "don't skip shield, build a landing page",
        ]
        for p in cases:
            res = advise(p, self.cfg, cwd=self.cwd, profile_name="guide")
            self.assertTrue(res.activated, f"Double negation wrongly silenced: {p!r}")
            self.assertNotEqual(res.override_control, "skip_shield", f"False skip_shield on {p!r}")

    def test_invariant_negation_bypasses_and_positive_subtraction(self) -> None:
        # "skip css but keep tailwind" must NOT nuke tailwind/design-ui
        r_tw = advise("build a landing page, skip css but keep tailwind", self.cfg, cwd=self.cwd)
        self.assertTrue(r_tw.activated)
        self.assertNotIn("tailwind", r_tw.negated_terms)

        # "zero video", "minus auth", Hinglish "video mat bana"
        r_zero = advise("build a website with zero video or motion effects", self.cfg, cwd=self.cwd)
        slugs_zero = [sp.slug for st in r_zero.stages for sp in st.specialists]
        self.assertFalse(any("video" in s or "motion" in s or "remotion" in s for s in slugs_zero), slugs_zero)

        r_minus = advise("build a landing page minus the auth and login", self.cfg, cwd=self.cwd)
        slugs_minus = [sp.slug for st in r_minus.stages for sp in st.specialists]
        self.assertFalse(any("auth" in s or "login" in s for s in slugs_minus), slugs_minus)

        r_hi = advise("build a portfolio website, video mat bana", self.cfg, cwd=self.cwd)
        slugs_hi = [sp.slug for st in r_hi.stages for sp in st.specialists]
        self.assertFalse(any("video" in s for s in slugs_hi), slugs_hi)

    def test_invariant_fast_tasks_lane0_and_lane1(self) -> None:
        lane0_prompts = [
            "sounds good, thanks!",
            "cool, go ahead",
            "git branch",
            "run npm test",
            "how do I fix a CORS error in Express",
            "explain how to edit a video in ffmpeg",
        ]
        for p in lane0_prompts:
            r = advise(p, self.cfg, cwd=self.cwd, profile_name="guide")
            self.assertEqual(r.lane_id, 0, f"Expected Lane 0 on {p!r}, got L{r.lane_id} ({r.archetype_id})")

        lane1_prompts = [
            "center this div",
            "make button blue",
            "add loading spinner",
            "fix a null pointer bug in auth.py",
            "remove unused import in app.py",
            "fix the broken link in footer",
            "change this button to blue and add hover glow",
        ]
        for p in lane1_prompts:
            r = advise(p, self.cfg, cwd=self.cwd, profile_name="guide")
            self.assertEqual(r.lane_id, 1, f"Expected Lane 1 on {p!r}, got L{r.lane_id} ({r.archetype_id})")

    def test_invariant_determinism_and_warm_latency(self) -> None:
        prompt = "build a gym booking website with class schedule"
        baseline = advise(prompt, self.cfg, cwd=self.cwd, profile_name="guide")
        base_slugs = [sp.slug for st in baseline.stages for sp in st.specialists]
        for _ in range(4):
            r = advise(prompt, self.cfg, cwd=self.cwd, profile_name="guide")
            self.assertEqual(r.lane_id, baseline.lane_id)
            self.assertEqual(r.archetype_id, baseline.archetype_id)
            self.assertEqual([sp.slug for st in r.stages for sp in st.specialists], base_slugs)
            self.assertLess(r.elapsed_ms, 30.0)

    def test_invariant_cli_fuzz_and_db_lock_safety(self) -> None:
        with tempfile.TemporaryDirectory(prefix="autoskill_cli_fuzz_") as td:
            env = dict(os.environ, AUTO_SKILL_HOME=td)
            # 1. hook on non-dict JSON must exit 0 cleanly (no AttributeError)
            for payload in ("[1, 2, 3]", "42", "null", '"hello"'):
                proc = subprocess.run(
                    [sys.executable, str(AUTO_SKILL_DIR / "auto_skill.py"), "hook"],
                    input=payload,
                    text=True,
                    capture_output=True,
                    env=env,
                    timeout=10,
                )
                self.assertEqual(proc.returncode, 0, f"hook crashed on {payload}: {proc.stderr}")

            # 2. learn "   " must exit 1 with clean ERROR (no traceback)
            proc_l = subprocess.run(
                [sys.executable, str(AUTO_SKILL_DIR / "auto_skill.py"), "learn", "   "],
                text=True,
                capture_output=True,
                env=env,
                timeout=10,
            )
            self.assertEqual(proc_l.returncode, 1)
            self.assertNotIn("Traceback", proc_l.stderr)

            # 3. forge create with symbol/emoji-only name must raise ValueError
            zcfg = load_config()
            zcfg.state_dir = Path(td)
            for bad_name in ("!!!", "🚀✨🔥"):
                with self.assertRaises(ValueError):
                    forge_create_skill(zcfg, raw_name=bad_name, summary="test", target="project", cwd=Path(td))

            # 4. Transient OperationalError("database is locked") must NOT wipe registry.db
            db = SkillRegistryDB(zcfg)
            db.close()
            self.assertTrue(zcfg.db_path.exists())
            with patch.object(SkillRegistryDB, "_connect_raw", side_effect=sqlite3.OperationalError("database is locked")):
                with self.assertRaises(sqlite3.OperationalError):
                    SkillRegistryDB(zcfg)
            self.assertTrue(zcfg.db_path.exists())
            self.assertFalse(zcfg.db_path.with_suffix(".db.bak").exists())


if __name__ == "__main__":
    unittest.main()
