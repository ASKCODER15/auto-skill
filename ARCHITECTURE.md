# Auto Skill — System Architecture & Algorithm Specification

Auto Skill is a **zero-daemon, zero-dependency, cross-agent Proactive Side Semi-Agent** built in 100% Python standard library + SQLite FTS5. It solves context truncation and skill fragmentation across Antigravity, Claude Code, OpenAI Codex, OpenCode, Cursor, Windsurf, and Gemini CLI.

---

## 1. The Core Problem

Modern AI builders, creators, designers, marketers, and non-coders install dozens to hundreds of `SKILL.md` packages across isolated agent directories (`~/.agents`, `~/.gemini`, `~/.claude`, `~/.codex`, `~/.opencode`, `~/.cursor`, `~/.windsurf`, plus project folders):

1. **Silent Context Drop-Off:** No LLM can hold 500+ skill descriptions in its prompt without dropping hundreds silently or suffering attention dilution (*RAG-MCP*, `arXiv:2505.03275`).
2. **Cross-Agent Silos:** Skills installed for one coding agent are invisible to others.
3. **Literal Execution for Beginners:** When a non-coder writes *"make me a gym booking website"* or *"edit this reel"*, the main agent skips hidden professional craft layers (Storytelling, Typography, `-14 LUFS` Sound Design, Security, Accessibility, and Final QA).
4. **Skill Soup:** Loading 8 overlapping skills at once causes contradictory instructions and wasted tokens.

---

## 2. Three Architectural Guardrails

| Trap | Failure Mode | Auto Skill Solution |
|---|---|---|
| **Prompt-Only Scanning** | Telling an LLM to `ls` hundreds of folders burns 10k+ tokens and hallucinates names. | **Deterministic Local Engine (`Python` + `SQLite FTS5`)** scans & ranks in `<30 ms` for `0` LLM tokens. |
| **Always-On Daemon** | Background vector servers waste RAM & complicate installation. | **Zero Daemon.** Single local `~/.auto-skill/registry.db` wakes on command and exits immediately. |
| **Skill Soup & Nagging** | Interrupting greetings or loading 8 clashing skills ruins UX. | **Triage Gate** (`0` tokens on trivial prompts) + **2-Pass Quota Specialist Relay** + **Conflict Blocker**. |

---

## 3. End-to-End Pipeline

```text
User Prompt (1 line, plain language — no skill names required)
      │
      ▼
[0. Always-On Zero-Memory Trigger + Triage Gate]
  • Greeting / typo / quick Q? ──► Silent (0 tokens)
  • Real build / creative / data / writing task? ──► Wakes in < 30 ms
      │
      ▼
[1. Multi-Root Harvester + Env & Project DNA Prober]
  • Incremental mtime + SHA-256 sync across all 10+ global & project roots
  • Probes PATH binaries (ffmpeg, node, python, uv, blender, rg...) & MCP configs
  • Reads current folder Project DNA (package.json, pubspec.yaml, media, etc.)
      │
      ▼
[2. Hidden-Need Expander ("Beginner Shield")]
  • Maps plain prompt to full SOP stage blueprint:
    Plan/Story -> Design/Type -> Build/Edit -> Polish/Sound -> Security -> QA
      │
      ▼
[3. Hierarchical FTS5 TDWA Ranker + Conflict Blocker]
  • Field-weighted BM25 (name 10x, triggers 7x, desc 4x, headings 2.5x, body 1x)
  • Strict Gated-Domain pruning (bio-science & robotics never leak)
  • Brand-lock workspace isolation + 2-Pass Quota Allocator (QA/Security never starved)
      │
      ▼
[4. Compact Director Brief (~450-650 tokens)]
  • Stage-by-Stage Specialist Relay with explicit `> Out:` handoff contracts
  • 1-2 Proactive "Level-Up" Surprise Upgrades
  • Missing CLI / Market Skill Pack recommendations
```

---

## 4. Module Map

```text
auto-skill/
├── auto_skill.py                   # Top-level CLI entrypoint
├── bin/
│   ├── auto-skill                  # macOS / Linux / WSL launcher
│   └── auto-skill.cmd              # Windows launcher (avoids python3 Store stub)
├── engine/
│   ├── config_loader.py            # Config & ~/.auto-skill user-state loader
│   ├── env_probe.py                # 300s-cached CLI, MCP, Taste & Project DNA prober
│   ├── scanner.py                  # Multi-root SKILL.md harvester & fingerprinter
│   ├── db.py                       # SQLite FTS5 TDWA index + UCB bandit feedback store
│   ├── analyzer.py                 # Triage Gate + Hidden-Need Expander
│   ├── router.py                   # Hierarchical ranker, conflict blocker & SOP relay
│   ├── doctor.py                   # Duplicate, silo & environment health auditor
│   ├── forge.py                    # Built-In Skill-Forge scaffold + agentskills.io validator
│   ├── eval_loop.py                # Local Golden-Eval Flywheel & Day-0 Zero-Skill check
│   ├── triggers.py                 # Backup-safe Always-On Zero-Memory trigger manager
│   └── cli.py                      # CLI commands, 4-Line Glass-Box Receipt & stdin hook
├── config/
│   ├── roots.json                  # Cross-platform agent discovery roots
│   ├── taxonomy.json               # 14 domains, 6 SOP stages & 9 universal archetypes
│   ├── builtin_playbooks.json      # Zero-Skill Shield Day-0 SOP checklists
│   ├── conflicts.json              # Mutual-exclusion & negative-constraint rules
│   └── profiles.json               # 3 simple modes (guide/auto/deep) + 7 legacy aliases + catalog
├── .github/workflows/ci.yml        # Multi-OS (Ubuntu, macOS, Windows) automated CI matrix
├── skill/
│   ├── auto-skill/
│   │   ├── SKILL.md                # Universal portable skill (all coding agents)
│   │   └── scripts/run_auto_skill.py # Zero-restart self-locating bridge
│   └── hooks/                      # Ready-to-use hook & rule snippets
├── installers/
│   ├── install.ps1 / install.sh    # 1-click local installers (junctions/symlinks + triggers)
│   └── bootstrap.ps1 / bootstrap.sh # 1-line remote installers
└── tests/
    ├── test_unit.py                # Isolated unit tests (zero host assumptions)
    └── test_universal_benchmark.py # 36-scenario portable cross-field benchmark (+ --live)
```
