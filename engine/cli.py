"""Command-line interface and lifecycle hook runner for Auto Skill v2.2."""

from __future__ import annotations

import argparse
import io
import json
import sys
from pathlib import Path
from typing import Any

from . import __version__
from .config_loader import AppConfig, load_config, save_user_config
from .doctor import DoctorReport, run_doctor
from .eval_loop import EvalSummary, run_eval_summary
from .forge import forge_create_skill, validate_skill_path
from .receipt import format_advise_markdown, format_glassbox_receipt
from .registry import SkillRegistryDB
from .router import AdviseResult, advise
from .triggers import (
    detect_trigger_status,
    install_auto_triggers,
    remove_auto_triggers,
    verify_trigger_health,
)

PRIMARY_MODES = ["guide", "ship", "auto"]
LEGACY_ALIASES = ["beginner", "creator", "pro", "advanced", "lean", "autopilot", "swarm", "deep"]
PROFILE_CHOICES = PRIMARY_MODES + LEGACY_ALIASES


def _ensure_utf8_stdout() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    elif isinstance(sys.stdout, io.TextIOWrapper):
        pass


def format_doctor_markdown(rep: DoctorReport) -> str:
    lines = [
        "# Auto Skill Doctor — Laptop & Cross-Agent Skill Audit",
        "",
        f"- **Raw `SKILL.md` files discovered:** `{rep.total_raw_files}`",
        f"- **Unique canonical skills:** `{rep.unique_canonical_skills}`",
        f"- **Duplicate skill clusters:** `{rep.duplicate_clusters_count}` (`{rep.redundant_file_copies}` redundant copies collapsed automatically)",
        f"- **Siloed in Claude-only (`~/.claude/skills`):** `{rep.siloed_claude_only_count}` (now unlocked for ALL agents via Auto Skill)",
        f"- **Siloed in Vault-only:** `{rep.siloed_vault_only_count}` (unlocked with Brand-Isolation protection)",
        f"- **Restricted / Legacy scaffolds penalized:** `{rep.restricted_or_legacy_count}`",
        "",
        "## Domain Coverage",
    ]
    for dom, cnt in rep.domain_distribution.items():
        lines.append(f"- `{dom}`: **{cnt}** skills")

    lines.append("\n## Environment Readiness")
    lines.append(f"- **Ready CLIs:** {', '.join(f'`{b}`' for b in rep.ready_binaries) or 'None'}")
    lines.append(f"- **Missing Optional CLIs:** {', '.join(f'`{b}`' for b in rep.missing_binaries) or 'None'}")
    if rep.mcp_servers_detected:
        lines.append(
            f"- **Detected MCP Servers ({len(rep.mcp_servers_detected)}):** {', '.join(f'`{m}`' for m in rep.mcp_servers_detected[:12])}"
        )
    if rep.taste_files_detected:
        lines.append(f"- **Taste / Brand Memory Files:** {', '.join(f'`{t}`' for t in rep.taste_files_detected)}")

    if rep.top_duplicates:
        lines.append("\n## Top Duplicate Clusters (Auto-Deduplicated by Priority)")
        for d in rep.top_duplicates[:10]:
            lines.append(
                f"- `{d['slug']}` ({d['copies']} copies across {', '.join(d['agents'])}) -> Winner: `{d['winner']}`"
            )

    return "\n".join(lines)


def format_eval_markdown(ev: EvalSummary) -> str:
    lines = [
        "# Auto Skill — Local Eval Flywheel Report",
        "",
        f"- **Local routing traces analyzed:** `{ev.traces_analyzed}`",
        f"- **Zero-Skill Shield Day-0 check:** `{'PASS' if ev.zero_skill_shield_check_passed else 'FAIL'}`",
        f"- **Activation rate:** `{ev.activation_rate_pct}%` | **Zero-skill fallback rate:** `{ev.zero_skill_fallback_pct}%`",
        f"- **User steering overrides:** `skip shield` = `{ev.skip_shield_overrides}` | `stop after` = `{ev.stop_after_overrides}`",
        f"- **Observed latency:** P50 = `{ev.p50_latency_ms} ms` | P95 = `{ev.p95_latency_ms} ms`",
    ]
    if ev.top_archetypes:
        lines.append("\n## Most-Used Pipelines")
        for item in ev.top_archetypes:
            lines.append(f"- `{item['archetype']}`: {item['runs']} runs")
    if ev.top_feedback_winners:
        lines.append("\n## Top Bandit-Verified Specialists")
        for w in ev.top_feedback_winners:
            lines.append(f"- `{w['slug']}`: {w['wins']}/{w['trials']} wins")
    if ev.recommended_forges:
        lines.append("\n## Suggested Skills to Forge (Closing Recurring Zero-Skill Gaps)")
        for cmd in ev.recommended_forges:
            lines.append(f"- `{cmd}`")
    return "\n".join(lines)


def _cmd_advise(args: argparse.Namespace, cfg: AppConfig) -> int:
    cwd = Path(args.cwd).resolve() if args.cwd else Path.cwd().resolve()
    chosen_mode = args.mode or args.profile
    prompt_text = args.prompt if args.prompt is not None else ""
    if getattr(args, "use_stdin", False) or (not prompt_text and not sys.stdin.isatty()):
        prompt_text = sys.stdin.read().strip()
    if not prompt_text:
        print("ERROR: Prompt is required (pass positional prompt or --stdin).", file=sys.stderr)
        return 2
    res = advise(
        prompt=prompt_text,
        cfg=cfg,
        cwd=cwd,
        profile_name=chosen_mode,
        force_scan=args.force_scan,
    )
    if args.format == "json":
        print(json.dumps(res.to_dict(), indent=2, ensure_ascii=False))
    elif args.format == "receipt":
        if res.activated:
            print(format_glassbox_receipt(res))
    else:
        text = format_advise_markdown(res)
        if text:
            print(text)
        elif args.verbose_triage:
            print(f"[AUTO-SKILL SILENT] {res.triage_reason}")
    return 0


def _cmd_hook(args: argparse.Namespace, cfg: AppConfig) -> int:
    """Universal UserPromptSubmit hook handler for Claude Code, Antigravity, etc."""
    raw = sys.stdin.read().strip()
    if not raw:
        return 0
    try:
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            return 0
        payload: dict[str, Any] = parsed
    except Exception:
        # Never turn malformed JSON (e.g. "{bad json\x00") into a slow full-relay prompt
        if raw.startswith(("{", "[")):
            return 0
        payload = {"prompt": raw}

    prompt_text = str(
        payload.get("prompt")
        or payload.get("user_prompt")
        or payload.get("message")
        or payload.get("input")
        or ""
    ).strip()
    if not prompt_text:
        return 0

    hook_cwd_raw = payload.get("cwd") or payload.get("workspace")
    cwd = Path(str(hook_cwd_raw)).resolve() if hook_cwd_raw else Path.cwd().resolve()

    res = advise(prompt=prompt_text, cfg=cfg, cwd=cwd, profile_name=args.mode or args.profile)
    if not res.activated:
        return 0

    brief = format_advise_markdown(res)
    if args.agent == "claude-json":
        out = {
            "hookSpecificOutput": {
                "hookEventName": "UserPromptSubmit",
                "additionalContext": brief,
            }
        }
        print(json.dumps(out, ensure_ascii=False))
    else:
        print(brief)
    return 0


def _cmd_scan(args: argparse.Namespace, cfg: AppConfig) -> int:
    cwd = Path(args.cwd).resolve() if args.cwd else Path.cwd().resolve()
    db = SkillRegistryDB(cfg)
    try:
        stats = db.sync(cwd=cwd, force=True)
    finally:
        db.close()
    print(
        json.dumps(
            {
                "ok": True,
                "roots_scanned": stats.roots_scanned,
                "total_files_found": stats.total_files_found,
                "unique_skills": stats.unique_skills,
                "reparsed_files": stats.reparsed_files,
                "cached_files": stats.cached_files,
                "elapsed_ms": round(stats.elapsed_ms, 2),
                "db_path": str(cfg.db_path),
            },
            indent=2,
        )
    )
    return 0


def _cmd_doctor(args: argparse.Namespace, cfg: AppConfig) -> int:
    cwd = Path(args.cwd).resolve() if args.cwd else Path.cwd().resolve()
    rep = run_doctor(cfg, cwd=cwd)
    if args.format == "json":
        print(json.dumps(rep.to_dict(), indent=2, ensure_ascii=False))
    else:
        print(format_doctor_markdown(rep))
    return 0


def _cmd_gaps(args: argparse.Namespace, cfg: AppConfig) -> int:
    cwd = Path(args.cwd).resolve() if args.cwd else Path.cwd().resolve()
    synthetic_prompt = f"Build and optimize {args.goal}"
    res = advise(prompt=synthetic_prompt, cfg=cfg, cwd=cwd, profile_name="guide")
    if args.format == "json":
        print(
            json.dumps(
                {
                    "goal": args.goal,
                    "active_domains": res.active_domains,
                    "missing_tools": res.missing_tools,
                    "gaps": [item for item in res.to_dict()["gaps"]],
                },
                indent=2,
                ensure_ascii=False,
            )
        )
    else:
        print(f"[AUTO-SKILL GAP ADVISOR] Goal: {args.goal}")
        print(f"Detected Domains: {', '.join(res.active_domains)}")
        if not res.gaps:
            print("All core specialist skills and required CLIs for this goal are already installed!")
        else:
            for g in res.gaps:
                print(f"- [{g.kind}] {g.title}\n  Why: {g.why}\n  Get: {g.install_command}")
    return 0


def _cmd_inspect(args: argparse.Namespace, cfg: AppConfig) -> int:
    db = SkillRegistryDB(cfg)
    try:
        db.sync()
        sk = db.get_skill(args.slug)
    finally:
        db.close()
    if not sk:
        print(f"Skill '{args.slug}' not found in registry.", file=sys.stderr)
        return 1
    print(json.dumps(sk, indent=2, ensure_ascii=False))
    return 0


def _load_all_canonical_skills(cfg: AppConfig) -> list[dict]:
    db = SkillRegistryDB(cfg)
    try:
        db.sync()
        rows = db.conn.execute(
            "SELECT slug, name, description, primary_domain AS domain, triggers_text AS triggers, path "
            "FROM skills"
        ).fetchall()
        return [dict(r) for r in rows]
    except Exception:
        rows = db.conn.execute("SELECT * FROM skills").fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d.setdefault("domain", d.get("primary_domain", ""))
            d.setdefault("triggers", d.get("triggers_text", ""))
            out.append(d)
        return out
    finally:
        db.close()


def _cmd_search(args: argparse.Namespace, cfg: AppConfig) -> int:
    from engine.semantic import hybrid_search

    skills = _load_all_canonical_skills(cfg)
    results, engine_label = hybrid_search(
        args.query, skills, top_k=args.top_k, use_neural=not args.no_neural
    )
    if args.format == "json":
        print(json.dumps({"query": args.query, "engine": engine_label, "results": results}, indent=2, ensure_ascii=False))
        return 0
    print(f"[AUTO-SKILL v3.1 SEARCH] engine={engine_label} | query=\"{args.query}\"")
    if not results:
        print("No matching skills found.")
        return 0
    for i, r in enumerate(results, 1):
        print(f"  {i}. {r['slug']}  (score={r['score']:.3f}, domain={r['domain'] or 'general'})")
        if r["description"]:
            print(f"     {r['description']}")
    return 0


def _cmd_audit(args: argparse.Namespace, cfg: AppConfig) -> int:
    from engine.lifecycle import audit_skill_lifecycle

    skills = _load_all_canonical_skills(cfg)
    rep = audit_skill_lifecycle(skills, dup_threshold=args.dup_threshold, max_lines=args.max_lines)
    if args.format == "json":
        print(json.dumps(rep, indent=2, ensure_ascii=False))
        return 0
    sm = rep["summary"]
    print(f"[AUTO-SKILL v3.1 LIFECYCLE AUDIT] checked={rep['total_checked']} skills (read-only)")
    print(f"  Near-duplicate pairs : {sm['duplicate_pairs']}")
    print(f"  Oversized (> {sm['max_lines_budget']} lines): {sm['oversized_count']}")
    print(f"  Weak descriptions    : {sm['weak_trigger_count']}")
    if rep["near_duplicates"]:
        print("\nTop Merge Candidates:")
        for d in rep["near_duplicates"][:8]:
            print(f"  - {d['a']}  <->  {d['b']}  (sim={d['similarity']})")
    if rep["oversized_skills"]:
        print("\nTop Oversized SKILL.md (split into /references/):")
        for o in rep["oversized_skills"][:8]:
            print(f"  - {o['slug']}  ({o['lines']} lines)")
    return 0


def _cmd_learn(args: argparse.Namespace, cfg: AppConfig) -> int:
    from engine.distill import record_lesson

    try:
        entry = record_lesson(
            args.lesson,
            domain=args.domain,
            skill_slug=args.skill,
            kind=args.kind,
            lessons_path=cfg.state_dir / "lessons.jsonl",
        )
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(json.dumps({"ok": True, **entry}, indent=2, ensure_ascii=False))
    return 0


def _cmd_distill(args: argparse.Namespace, cfg: AppConfig) -> int:
    from engine.distill import distill_proposals

    rep = distill_proposals(domain=args.domain, lessons_path=cfg.state_dir / "lessons.jsonl")
    if args.format == "json":
        print(json.dumps(rep, indent=2, ensure_ascii=False))
        return 0
    print(f"[AUTO-SKILL v3.1 DISTILL] lessons={rep['total_lessons']} | proposals={rep['group_count']} (review before applying)")
    for p in rep["proposals"]:
        print(f"\n### Target: {p['target']} ({p['lesson_count']} rule(s))")
        print(p["proposed_rules_md"])
        print("Surrogate checks (CoEvoSkills):")
        print(p["surrogate_checks_md"])
    return 0


def _cmd_feedback(args: argparse.Namespace, cfg: AppConfig) -> int:
    db = SkillRegistryDB(cfg)
    try:
        rec = db.record_feedback(args.slug, success=not args.loss)
    finally:
        db.close()
    print(json.dumps({"ok": True, **rec}))
    return 0


def _cmd_forge(args: argparse.Namespace, cfg: AppConfig) -> int:
    if args.forge_action == "create":
        cwd = Path(args.cwd).resolve() if args.cwd else Path.cwd().resolve()
        try:
            res = forge_create_skill(
                cfg=cfg,
                raw_name=args.name,
                summary=args.summary,
                domain=args.domain,
                target=args.target,
                cwd=cwd,
                do_not_use_for=args.do_not_use_for,
                overwrite=args.overwrite,
            )
        except (ValueError, FileExistsError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    if args.forge_action == "validate":
        cand = Path(args.target)
        if not cand.exists():
            db = SkillRegistryDB(cfg)
            try:
                db.sync()
                sk = db.get_skill(args.target)
            finally:
                db.close()
            if sk:
                cand = Path(sk["path"])
        rep = validate_skill_path(cfg, cand, check_confusability=not args.no_confusability)
        if args.format == "json":
            print(json.dumps(rep.to_dict(), indent=2, ensure_ascii=False))
        else:
            status = "PASS" if rep.valid else "FAIL"
            print(f"[SKILL-FORGE VALIDATOR | {status} | Score: {rep.score}/100 | {rep.line_count} lines]")
            print(f"  Path: {rep.path}")
            for err in rep.errors:
                print(f"  ERROR: {err}")
            for warn in rep.warnings:
                print(f"  WARN : {warn}")
            if not rep.errors and not rep.warnings:
                print("  Perfect Agent Skills (agentskills.io) compliance — zero warnings!")
        return 0 if rep.valid else 1

    return 1


def _cmd_eval(args: argparse.Namespace, cfg: AppConfig) -> int:
    ev = run_eval_summary(cfg)
    if args.format == "json":
        print(json.dumps(ev.to_dict(), indent=2, ensure_ascii=False))
    else:
        print(format_eval_markdown(ev))
    return 0 if ev.zero_skill_shield_check_passed else 1


def _cmd_config(args: argparse.Namespace, cfg: AppConfig) -> int:
    changed = False
    chosen_def = args.set_mode or args.set_profile
    if chosen_def:
        cfg.user_cfg["default_profile"] = chosen_def
        changed = True
    if args.add_vault:
        vp = str(Path(args.add_vault).expanduser().resolve())
        vaults: list[Any] = cfg.user_cfg.setdefault("extra_vault_roots", [])
        prefixes = [p.strip().lower() for p in (args.brand_prefix or []) if p.strip()]
        existing_paths = {(v["path"] if isinstance(v, dict) else str(v)) for v in vaults}
        if vp not in existing_paths:
            vaults.append({"path": vp, "priority": 72, "brand_lock_prefixes": prefixes})
            changed = True
    if args.add_taste:
        tp = str(Path(args.add_taste).expanduser().resolve())
        tastes: list[str] = cfg.user_cfg.setdefault("taste_files", [])
        if tp not in tastes:
            tastes.append(tp)
            changed = True

    if changed:
        save_user_config(cfg)
    print(json.dumps(cfg.user_cfg, indent=2, ensure_ascii=False))
    return 0


def _cmd_trigger(args: argparse.Namespace, cfg: AppConfig) -> int:
    if args.remove:
        res = remove_auto_triggers()
        print(json.dumps({"ok": True, "action": "remove", "results": res}, indent=2))
    elif args.status:
        st = detect_trigger_status()
        health = verify_trigger_health(cfg)
        print(json.dumps({"ok": True, "action": "status", "triggers": st, "health": health}, indent=2))
    else:
        res = install_auto_triggers(cfg)
        print(json.dumps({"ok": True, "action": "install", "results": res}, indent=2))
    return 0


def _cmd_setup_check(args: argparse.Namespace, cfg: AppConfig) -> int:
    cwd = Path(args.cwd).resolve() if args.cwd else Path.cwd().resolve()
    rep = run_doctor(cfg, cwd=cwd)
    trig = detect_trigger_status()
    health = verify_trigger_health(cfg)
    active_trigs = [k for k, v in trig.items() if v]
    stale_trigs = [k for k, v in health.items() if v in ("stale-path", "invalid-json")]
    db_count = 0
    try:
        db_chk = SkillRegistryDB(cfg)
        try:
            db_count = int(db_chk.conn.execute("SELECT COUNT(*) FROM skills").fetchone()[0])
        finally:
            db_chk.close()
    except Exception:
        db_count = rep.unique_canonical_skills

    home = Path.home()
    linked_agents = []
    for label, rel in (
        ("Universal (~/.agents)", ".agents/skills/auto-skill/SKILL.md"),
        ("Antigravity / Gemini CLI", ".gemini/config/skills/auto-skill/SKILL.md"),
        ("Claude Code", ".claude/skills/auto-skill/SKILL.md"),
        ("OpenAI Codex", ".codex/skills/auto-skill/SKILL.md"),
        ("OpenCode", ".opencode/skills/auto-skill/SKILL.md"),
        ("Cursor", ".cursor/skills/auto-skill/SKILL.md"),
        ("Windsurf", ".windsurf/skills/auto-skill/SKILL.md"),
    ):
        if (home / rel).is_file():
            linked_agents.append(label)

    top_doms = ", ".join(f"{k} ({v})" for k, v in list(rep.domain_distribution.items())[:6])
    print("============================================================")
    print(f"  AUTO SKILL v{__version__} — SETUP RECOGNITION CARD")
    print("============================================================")
    print(f"  Linked Agents    : {', '.join(linked_agents) if linked_agents else 'None yet (run installer)'}")
    print(f"  Always-On Trigger: {'ACTIVE (' + ', '.join(active_trigs) + ')' if active_trigs else 'OFF (run: auto-skill trigger --install)'}")
    print(f"  Skills Indexed   : {rep.unique_canonical_skills} unique ({rep.total_raw_files} files, {rep.redundant_file_copies} duplicates collapsed)")
    print(f"  Zero-Skill Shield: READY (works even with 0 local skills)")
    print(f"  Top Domains      : {top_doms or 'Built-in 9-archetype playbooks active'}")
    print(f"  Active Mode      : {cfg.user_cfg.get('default_profile', 'guide')}  (modes: guide | ship | auto)")
    print(f"  Tools Ready      : {', '.join(rep.ready_binaries[:10]) or 'python'}")
    if rep.missing_binaries:
        print(f"  Optional Missing : {', '.join(rep.missing_binaries[:6])}")
    if db_count and db_count != rep.unique_canonical_skills:
        print(f"  WARN Drift       : registry has {db_count} vs disk {rep.unique_canonical_skills} — run: auto-skill scan")
    if stale_trigs:
        print(f"  WARN Triggers    : {', '.join(stale_trigs)} (stale/invalid) — run: auto-skill trigger --install")
    print("------------------------------------------------------------")
    print("  Try it right now:")
    print('    auto-skill advise "Build a modern booking website for my studio"')
    print('    auto-skill forge create my-workflow --summary "Automate release notes"')
    print("============================================================")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="auto-skill",
        description=f"Auto Skill v{__version__} — Glass-Box Universal Skill Orchestrator & Skill-Forge",
    )
    p.add_argument("--version", action="version", version=f"auto-skill {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    for cmd_name, help_txt in (
        ("advise", "Proactively build a Glass-Box Specialist Relay for a user prompt"),
        ("route", "Alias for advise"),
    ):
        pa = sub.add_parser(cmd_name, help=help_txt)
        pa.add_argument("prompt", nargs="?", default=None, help="User prompt text (or pass --stdin)")
        pa.add_argument("--stdin", action="store_true", dest="use_stdin", help="Read prompt safely from stdin")
        pa.add_argument("--cwd", default=None, help="Target project directory")
        pa.add_argument("--mode", default=None, choices=PROFILE_CHOICES, help="Primary mode: guide | ship | auto")
        pa.add_argument("--profile", default=None, choices=PROFILE_CHOICES, help="Legacy alias for --mode")
        pa.add_argument("--format", default="md", choices=["md", "json", "receipt"])
        pa.add_argument("--force-scan", action="store_true")
        pa.add_argument("--verbose-triage", action="store_true")

    p_hook = sub.add_parser("hook", help="Stdin UserPromptSubmit hook handler")
    p_hook.add_argument("--agent", default="plain", choices=["plain", "claude-json"])
    p_hook.add_argument("--mode", default=None, choices=PROFILE_CHOICES)
    p_hook.add_argument("--profile", default=None, choices=PROFILE_CHOICES)

    p_forge = sub.add_parser("forge", help="Built-In Skill-Forge: create and validate portable SKILL.md files")
    fsub = p_forge.add_subparsers(dest="forge_action", required=True)

    p_fc = fsub.add_parser("create", help="Scaffold a spec-compliant SKILL.md and index it instantly")
    p_fc.add_argument("name", help="Skill name (normalized to kebab-case)")
    p_fc.add_argument("--summary", required=True, help="Clear 1-sentence description of what the skill does")
    p_fc.add_argument("--domain", default="engineering", help="Primary domain (e.g. video-motion, design-ui, engineering)")
    p_fc.add_argument("--target", default="global", choices=["global", "project"])
    p_fc.add_argument("--cwd", default=None)
    p_fc.add_argument("--do-not-use-for", default="", dest="do_not_use_for")
    p_fc.add_argument("--overwrite", action="store_true")

    p_fv = fsub.add_parser("validate", help="Lint a SKILL.md against Agent Skills spec + live confusability check")
    p_fv.add_argument("target", help="Path to SKILL.md, folder, or installed skill slug")
    p_fv.add_argument("--format", default="md", choices=["md", "json"])
    p_fv.add_argument("--no-confusability", action="store_true")

    p_eval = sub.add_parser("eval", help="Inspect local Golden-Eval telemetry, latency P50/P95, and Day-0 Shield health")
    p_eval.add_argument("--format", default="md", choices=["md", "json"])

    p_trig = sub.add_parser("trigger", help="Install, inspect, or remove Always-On Zero-Memory triggers")
    tgrp = p_trig.add_mutually_exclusive_group()
    tgrp.add_argument("--install", action="store_true", help="Install always-on hooks & rules (default)")
    tgrp.add_argument("--remove", action="store_true", help="Cleanly remove always-on hooks & rules")
    tgrp.add_argument("--status", action="store_true", help="Show active always-on trigger status")

    p_setup = sub.add_parser("setup-check", help="Print an instant Setup Recognition Card for this machine")
    p_setup.add_argument("--cwd", default=None)

    p_scan = sub.add_parser("scan", help="Force full or incremental skill registry sync")
    p_scan.add_argument("--cwd", default=None)

    p_doc = sub.add_parser("doctor", help="Audit duplicates, cross-agent silos, and CLI readiness")
    p_doc.add_argument("--cwd", default=None)
    p_doc.add_argument("--format", default="md", choices=["md", "json"])

    p_gaps = sub.add_parser("gaps", help="Find missing market tools or skill packs for a goal")
    p_gaps.add_argument("goal", help="Domain or project goal")
    p_gaps.add_argument("--cwd", default=None)
    p_gaps.add_argument("--format", default="md", choices=["md", "json"])

    p_ins = sub.add_parser("inspect", help="Inspect canonical metadata & locations for a skill")
    p_ins.add_argument("slug", help="Canonical skill slug")

    p_srch = sub.add_parser("search", help="Hybrid meaning-search over all skills (zero-daemon + optional fastembed)")
    p_srch.add_argument("query", help="Plain-English query (e.g. 'make my app look less cheap')")
    p_srch.add_argument("--top-k", type=int, default=8, dest="top_k")
    p_srch.add_argument("--no-neural", action="store_true", dest="no_neural")
    p_srch.add_argument("--format", default="md", choices=["md", "json"])

    p_aud = sub.add_parser("audit", help="SkillOS lifecycle report card (duplicates, >500-line SKILL.md, weak triggers)")
    p_aud.add_argument("--dup-threshold", type=float, default=0.72, dest="dup_threshold")
    p_aud.add_argument("--max-lines", type=int, default=500, dest="max_lines")
    p_aud.add_argument("--format", default="md", choices=["md", "json"])

    p_lrn = sub.add_parser("learn", help="Record a real correction or win into ~/.auto-skill/lessons.jsonl")
    p_lrn.add_argument("lesson", help="Concise 1-2 line rule/lesson to remember")
    p_lrn.add_argument("--domain", default="general")
    p_lrn.add_argument("--skill", default="")
    p_lrn.add_argument("--kind", default="correction", choices=["correction", "preference", "win"])

    p_dst = sub.add_parser("distill", help="Generate human-approved SKILL.md rule updates & verifier checklists")
    p_dst.add_argument("--domain", default=None)
    p_dst.add_argument("--format", default="md", choices=["md", "json"])

    p_fb = sub.add_parser("feedback", help="Record win/loss feedback for UCB bandit ranking")
    p_fb.add_argument("slug", help="Canonical skill slug")
    grp = p_fb.add_mutually_exclusive_group()
    grp.add_argument("--win", action="store_true", default=True)
    grp.add_argument("--loss", action="store_true", default=False)

    p_cfg = sub.add_parser("config", help="View or update user vaults, taste files, and default mode")
    p_cfg.add_argument("--set-mode", choices=PROFILE_CHOICES)
    p_cfg.add_argument("--set-profile", choices=PROFILE_CHOICES)
    p_cfg.add_argument("--add-vault", default=None, help="Extra skill folder path")
    p_cfg.add_argument("--brand-prefix", action="append", default=None, help="Brand-locked slug prefix (e.g. acme-)")
    p_cfg.add_argument("--add-taste", default=None, help="Taste/style memory markdown file path")
    p_cfg.add_argument("--show", action="store_true")

    return p


def main(argv: list[str] | None = None) -> int:
    _ensure_utf8_stdout()
    parser = build_parser()
    args = parser.parse_args(argv)
    cfg = load_config()

    dispatch = {
        "advise": _cmd_advise,
        "route": _cmd_advise,
        "hook": _cmd_hook,
        "forge": _cmd_forge,
        "eval": _cmd_eval,
        "trigger": _cmd_trigger,
        "setup-check": _cmd_setup_check,
        "scan": _cmd_scan,
        "doctor": _cmd_doctor,
        "gaps": _cmd_gaps,
        "inspect": _cmd_inspect,
        "search": _cmd_search,
        "audit": _cmd_audit,
        "learn": _cmd_learn,
        "distill": _cmd_distill,
        "feedback": _cmd_feedback,
        "config": _cmd_config,
    }
    return dispatch[args.command](args, cfg)


if __name__ == "__main__":
    raise SystemExit(main())
