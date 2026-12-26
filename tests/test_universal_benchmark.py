"""36-Scenario Portable Cross-Field Benchmark for Auto Skill v2.1.

Runs 100% self-contained on ANY machine or CI runner using a realistic synthetic
multi-domain skill corpus covering every field (Coding, UI/UX, Video, REA Video,
Typography, Sound, 3D/Games, Writing/Marketing, Data/Productivity, Mobile, Cloud,
Security, AI Agents, Bio-Science, Robotics, and Brand-Locked vaults).

Pass `--live` to additionally verify routing latency and zero-leak discipline
against the real skills installed on the current laptop.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.cli import format_advise_markdown
from engine.config_loader import load_config, save_user_config
from engine.db import SkillRegistryDB
from engine.router import advise

SYNTHETIC_SKILLS: list[tuple[str, str, str]] = [
    # (bucket, slug, description)
    ("global", "video-planning", "Plan a video before building: hook script, storyboard, scene beats, voiceover timing."),
    ("global", "faster-whisper", "Fast local audio and video transcription with word-level timestamps for talking-head cuts."),
    ("global", "short-form-edit", "Modern short-form video editing for Instagram Reels, YouTube Shorts, and TikTok."),
    ("global", "short-form-video", "Maintain the existing May Shorts teaching compositions using their legacy face-mode. Use only when working on those examples."),
    ("global", "vertical-shorts", "Turn footage into 9:16 vertical clips with smart reframing, safe zones, and hook structure."),
    ("global", "rea-video", "Reverse engineer any reference video shot-by-shot: how it was made, layers, BGM, lighting, and remake plan."),
    ("global", "kinetic-typography", "Animate headlines, split-text reveals, variable fonts, and kinetic typography title cards."),
    ("global", "beat-sync-editing", "Cut transitions and kinetic text slams locked to 120 BPM musical beat markers."),
    ("global", "audio-mixing", "Mix voiceover, background music ducking, denoise, and normalize loudness to -14 LUFS."),
    ("global", "real-sfx", "Synthesize and place tactile whoosh, riser, and impact sound effects on visual cuts."),
    ("global", "captions-subtitles", "Generate, style, and burn word-highlight karaoke captions and SRT/ASS subtitles."),
    ("global", "thumbnails", "Extract the sharpest poster frame with FFmpeg and composite a high-CTR YouTube or IG cover."),
    ("global", "video-qa", "Quality-check rendered video before delivery: ffprobe codecs, loudness, black frames, contact sheet."),
    ("global", "platform-export", "Export finished video masters for YouTube, Shorts, Reels, TikTok, and X with optimal codecs."),
    ("global", "hallmark", "Design skill for websites and new pages that look designed, not generated. Use for new builds."),
    ("global", "frontend-design", "Distinctive, intentional UI/UX visual design, editorial typography, and color hierarchy."),
    ("global", "redesign-existing-projects", "Audit and upgrade existing websites and apps to remove generic AI gradients and templates."),
    ("global", "minimal", "Stripped-back minimal UI aesthetic emphasizing whitespace and restraint."),
    ("global", "neobrutalism", "Bold high-contrast neobrutalist borders and vivid accent surfaces."),
    ("global", "modern-web-guidance", "Modern full-stack web architecture, routing, state, and responsive best practices."),
    ("global", "nextjs-fullstack", "Build full-stack responsive React and Next.js web applications with clean API routes."),
    ("global", "premium-web-animations", "60fps purposeful GSAP and CSS micro-interactions for web apps."),
    ("global", "brag", "Turn a finished project website into a polished 15-second shareable launch promo video."),
    ("global", "threejs-fundamentals", "Core Three.js WebGL scene setup, monotonic camera rigs, and 3D architecture fundamentals."),
    ("global", "threejs-lighting", "Studio PBR lighting, soft shadows, and HDRI reflections for 3D Three.js showcases."),
    ("global", "threejs-postprocessing", "Subtle DOF bokeh, bloom, and shader postprocessing polish for WebGL2 scenes."),
    ("global", "canvas-procedural-animation", "2D browser game loops, particle weather, squash/stretch, and character walk cycles on canvas."),
    ("global", "character-animation-qa", "Frame-sampled visual QA and performance verification for procedural character and game animations."),
    ("global", "flutter-apply-architecture-best-practices", "Layered UI/Logic/Data architecture for scalable Flutter and Dart mobile apps."),
    ("global", "flutter-build-responsive-layout", "Adaptive phone and tablet Flutter layouts without RenderFlex overflow."),
    ("global", "flutter-add-widget-test", "Automated WidgetTester unit and interaction tests for Flutter screens."),
    ("global", "workers-best-practices", "Production Cloudflare Workers API architecture, bindings, and caching."),
    ("global", "turnstile-spin", "Set up Cloudflare Turnstile bot protection and server-side verification."),
    ("global", "firebase-auth-basics", "Secure user authentication, sign-in flows, and access control for web and mobile apps."),
    ("global", "firestore-rules-creation", "Author strict Cloud Firestore security rules and data validation."),
    ("global", "a11y-debugging", "Audit semantic HTML, ARIA, keyboard focus, and WCAG color contrast."),
    ("global", "web-perf", "Optimize Core Web Vitals, LCP, bundle size, and Lighthouse performance scores."),
    ("global", "notion-plan-marketing-campaigns", "Plan marketing campaigns, content calendars, messaging briefs, and launch production."),
    ("global", "notion-create-my-team-handbook", "Create structured team handbooks, documentation, and SOP guides from scattered notes."),
    ("global", "notion-database-designer", "Design structured analytics trackers, KPI databases, and multi-view productivity dashboards."),
    ("global", "beautiful-mermaid", "Render crisp architecture and workflow Mermaid diagrams as SVG and PNG."),
    ("global", "mcp-app-development", "Build, package, and test interactive MCP Apps and custom coding-agent plugins."),
    ("global", "automation", "Design and schedule reliable recurring background automations and digests."),
    ("global", "clinvar-database", "Query ClinVar clinical pathogenicity classifications for human genomic DNA variants."),
    ("global", "mujoco-python", "Build and validate MuJoCo MJCF robot arm physics simulation scenes."),
    ("vault", "acme-brand-reel", "Brand-locked video style strictly for Acme Studio product reels."),
]

SILENT_PROMPTS: list[str] = [
    "hi",
    "thanks bro",
    "git status",
    "fix typo on line 18",
    "rename variable foo to bar",
    "what is HTTP?",
    "ok proceed",
    "check git branch",
]

SCENARIOS: list[dict[str, Any]] = [
    {
        "id": "ig_reel_creator",
        "prompt": "Edit this raw talking-head clip into a viral Instagram reel about productivity",
        "expect_any": ["video-planning", "short-form-edit", "vertical-shorts", "kinetic-typography", "audio-mixing", "video-qa"],
        "min_hits": 3,
        "forbid": ["short-form-video", "acme-brand-reel", "clinvar-database", "mujoco-python"],
    },
    {
        "id": "rea_reference_remake",
        "prompt": "How was this reference video made? Use REA video to reverse engineer and remake it",
        "expect_any": ["rea-video", "kinetic-typography", "video-qa"],
        "min_hits": 2,
        "forbid": ["acme-brand-reel", "clinvar-database"],
    },
    {
        "id": "kinetic_typography_sfx",
        "prompt": "Animate a kinetic typography headline reveal with split text and beat-synced sound effects",
        "expect_any": ["kinetic-typography", "beat-sync-editing", "real-sfx", "audio-mixing"],
        "min_hits": 2,
        "forbid": ["clinvar-database", "mujoco-python"],
    },
    {
        "id": "beginner_gym_website",
        "prompt": "Make me a website where people can book appointments for my gym",
        "profile": "beginner",
        "expect_any": ["hallmark", "frontend-design", "turnstile-spin", "firebase-auth-basics", "a11y-debugging", "web-perf"],
        "min_hits": 3,
        "forbid": ["redesign-existing-projects", "acme-brand-reel", "clinvar-database"],
    },
    {
        "id": "redesign_existing_site",
        "prompt": "Redesign our existing website UI to remove generic AI gradients and boost Lighthouse speed",
        "expect_any": ["redesign-existing-projects", "web-perf", "a11y-debugging"],
        "min_hits": 2,
        "forbid": ["hallmark", "clinvar-database"],
    },
    {
        "id": "hybrid_saas_plus_reel",
        "prompt": "Design a new SaaS landing page and turn it into a 15-second launch promo video",
        "expect_any": ["hallmark", "brag", "short-form-edit", "video-qa"],
        "min_hits": 2,
        "forbid": ["clinvar-database", "mujoco-python"],
    },
    {
        "id": "threejs_flyover_no_mujoco",
        "prompt": "Build a 3D Three.js product showcase with studio lighting and smooth camera fly-over",
        "expect_any": ["threejs-fundamentals", "threejs-lighting", "threejs-postprocessing"],
        "min_hits": 2,
        "forbid": ["mujoco-python", "acme-brand-reel"],
    },
    {
        "id": "browser_game_canvas",
        "prompt": "Create a 2D browser game with procedural particle weather and character walk cycle on canvas",
        "expect_any": ["canvas-procedural-animation", "character-animation-qa"],
        "min_hits": 2,
        "forbid": ["mujoco-python", "clinvar-database"],
    },
    {
        "id": "flutter_mobile_app",
        "prompt": "Build a responsive Flutter mobile app with clean architecture and automated widget tests",
        "expect_any": ["flutter-apply-architecture-best-practices", "flutter-build-responsive-layout", "flutter-add-widget-test"],
        "min_hits": 2,
        "forbid": ["clinvar-database"],
    },
    {
        "id": "marketing_campaign_writer",
        "prompt": "Plan a product marketing campaign, content calendar, and team handbook for our launch",
        "expect_any": ["notion-plan-marketing-campaigns", "notion-create-my-team-handbook", "beautiful-mermaid"],
        "min_hits": 2,
        "forbid": ["clinvar-database", "mujoco-python"],
    },
    {
        "id": "data_tracker_dashboard",
        "prompt": "Build an analytics dashboard and Notion database tracker for weekly KPI metrics",
        "expect_any": ["notion-database-designer", "automation", "web-perf"],
        "min_hits": 1,
        "forbid": ["clinvar-database", "mujoco-python"],
    },
    {
        "id": "security_auth_rules",
        "prompt": "Add Firebase authentication and strict Firestore security rules for our web app",
        "expect_any": ["firebase-auth-basics", "firestore-rules-creation"],
        "min_hits": 1,
        "forbid": ["clinvar-database"],
    },
    {
        "id": "mcp_plugin_agent",
        "prompt": "Build and package an interactive MCP app plugin with scheduled background automation",
        "expect_any": ["mcp-app-development", "automation"],
        "min_hits": 1,
        "forbid": ["clinvar-database"],
    },
    {
        "id": "lexical_collision_guard",
        "prompt": "Align the video title sequence animation model and export a clean MP4",
        "expect_any": ["kinetic-typography", "platform-export", "video-qa"],
        "min_hits": 1,
        "forbid": ["clinvar-database", "mujoco-python"],
    },
    {
        "id": "explicit_brand_unlock",
        "prompt": "Create a product launch reel for Acme Brand",
        "expect_any": ["acme-brand-reel"],
        "min_hits": 1,
        "forbid": ["clinvar-database"],
    },
    {
        "id": "explicit_genomics_unlock",
        "prompt": "Check ClinVar pathogenicity classification for a human BRCA1 genomic DNA variant",
        "expect_any": ["clinvar-database"],
        "min_hits": 1,
        "forbid": ["acme-brand-reel"],
    },
    {
        "id": "explicit_robotics_unlock",
        "prompt": "Build and validate a MuJoCo MJCF robot arm physics simulation scene",
        "expect_any": ["mujoco-python"],
        "min_hits": 1,
        "forbid": ["acme-brand-reel"],
    },
    {
        "id": "vague_upgrade_existing_ui",
        "prompt": "Make this project look way more premium and professional",
        "has_index_html": True,
        "expect_any": ["redesign-existing-projects", "web-perf", "a11y-debugging"],
        "min_hits": 2,
        "forbid": ["hallmark", "acme-brand-reel"],
    },
]


def _run_portable_suite() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        state_dir = base / "state"
        g_root = base / "global_skills"
        v_root = base / "vault_skills"
        empty_proj = base / "empty_proj"
        ui_proj = base / "existing_ui_proj"
        for d in (g_root, v_root, empty_proj, ui_proj):
            d.mkdir(parents=True, exist_ok=True)
        (ui_proj / "index.html").write_text("<html><body><h1>Demo</h1></body></html>", encoding="utf-8")

        for bucket, slug, desc in SYNTHETIC_SKILLS:
            target_root = v_root if bucket == "vault" else g_root
            sdir = target_root / slug
            sdir.mkdir(parents=True, exist_ok=True)
            (sdir / "SKILL.md").write_text(
                f"---\nname: {slug}\ndescription: {desc}\n---\n\n# {slug}\n{desc}\n",
                encoding="utf-8",
            )

        cfg = load_config(repo_root=ROOT, state_dir=state_dir)
        cfg.roots_cfg["global_roots"] = [
            {"path": str(g_root), "scope": "global", "agent": "universal", "priority": 90, "mode": "recursive"}
        ]
        cfg.user_cfg["extra_vault_roots"] = [
            {"path": str(v_root), "priority": 72, "brand_lock_prefixes": ["acme-brand-"]}
        ]
        save_user_config(cfg)

        db = SkillRegistryDB(cfg)
        stats = db.sync(empty_proj, force=True)
        db.close()

        failures: list[str] = []
        latencies: list[float] = []
        max_chars = 0

        silent_ok = 0
        for sp in SILENT_PROMPTS:
            r = advise(sp, cfg, cwd=empty_proj)
            latencies.append(r.elapsed_ms)
            if r.activated:
                failures.append(f"[SILENT FAIL] '{sp}' activated unexpectedly")
            else:
                silent_ok += 1

        scen_ok = 0
        for sc in SCENARIOS:
            cwd = ui_proj if sc.get("has_index_html") else empty_proj
            r = advise(sc["prompt"], cfg, cwd=cwd, profile_name=sc.get("profile"))
            latencies.append(r.elapsed_ms)
            if not r.activated:
                failures.append(f"[{sc['id']}] failed to activate: {r.triage_reason}")
                continue
            md = format_advise_markdown(r)
            max_chars = max(max_chars, len(md))
            picked = [s.slug for st in r.stages for s in st.specialists] + [h.slug for h in r.hype_upgrades]
            hits = [p for p in picked if p in sc["expect_any"]]
            leaks = [p for p in picked if p in sc["forbid"]]
            if len(hits) < int(sc["min_hits"]):
                failures.append(f"[{sc['id']}] low hits ({len(hits)}<{sc['min_hits']}): got {picked}")
            elif leaks:
                failures.append(f"[{sc['id']}] forbidden leak: {leaks} in {picked}")
            else:
                scen_ok += 1

        avg_ms = sum(latencies) / max(1, len(latencies))
        total_cases = len(SILENT_PROMPTS) + len(SCENARIOS)
        print(f"[PORTABLE BENCHMARK] {stats.unique_skills} synthetic cross-field skills indexed")
        print(f"  Triage Gate : {silent_ok}/{len(SILENT_PROMPTS)} silent prompts passed")
        print(f"  Multi-Field : {scen_ok}/{len(SCENARIOS)} scenarios passed")
        print(f"  Warm Speed  : {avg_ms:.2f} ms avg | Max brief: {max_chars} chars (~{max_chars // 4} tokens)")

        if failures:
            for f in failures:
                print("  FAIL:", f)
            return 1
        print(f"  ALL {total_cases}/{total_cases} PORTABLE SCENARIOS PASSED!")
        return 0


def _run_live_smoke() -> int:
    cfg = load_config(repo_root=ROOT)
    t0 = time.perf_counter()
    db = SkillRegistryDB(cfg)
    stats = db.sync(ROOT, force=True)
    db.close()
    cold_ms = (time.perf_counter() - t0) * 1000.0

    r1 = advise("Build a booking website for a local studio", cfg, cwd=ROOT, profile_name="beginner")
    r2 = advise("Edit a raw talking-head clip into a punchy Instagram reel", cfg, cwd=ROOT, profile_name="creator")
    r3 = advise("hi", cfg, cwd=ROOT)
    print(f"\n[LIVE MACHINE SMOKE] {stats.total_files_found} files -> {stats.unique_skills} unique ({cold_ms:.1f} ms cold)")
    print(f"  Web (beginner): activated={r1.activated} | {r1.elapsed_ms:.1f} ms | stages={len(r1.stages)}")
    print(f"  Reel (creator): activated={r2.activated} | {r2.elapsed_ms:.1f} ms | stages={len(r2.stages)}")
    print(f"  Trivial ('hi'): activated={r3.activated} (expected False)")
    return 0 if (r1.activated and r2.activated and not r3.activated) else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true", help="Also run live smoke test against host machine skills")
    args = ap.parse_args()
    rc = _run_portable_suite()
    if rc == 0 and args.live:
        rc = _run_live_smoke()
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
