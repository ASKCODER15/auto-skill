<div align="center">

<img src="assets/autoskill-hero.svg" alt="Auto Skill — One Prompt. Every Specialist. Zero Chaos." width="100%" />

<br />
<br />

<p>
  <a href="https://askcoder15.github.io/auto-skill/">
    <img src="https://img.shields.io/badge/Live_Site-askcoder15.github.io-2D6A4F?style=for-the-badge&logo=githubpages&logoColor=white" alt="Live Site" />
  </a>
  <img src="https://img.shields.io/badge/Version-3.2.0-18181B?style=for-the-badge" alt="Version 3.2.0" />
  <img src="https://img.shields.io/badge/Tests-58%2F58_Passing-2D6A4F?style=for-the-badge" alt="58/58 Tests Passing" />
  <img src="https://img.shields.io/badge/Warm_Latency-9.9ms_avg-52B788?style=for-the-badge" alt="Warm Latency" />
  <img src="https://img.shields.io/badge/Dependencies-Zero-B45309?style=for-the-badge" alt="Zero Dependencies" />
  <img src="https://img.shields.io/badge/License-MIT-1D4ED8?style=for-the-badge" alt="MIT License" />
</p>

<p>
  <strong>One prompt. Every specialist. Zero chaos.</strong><br />
  A calm, zero-dependency skill orchestrator for <strong>Antigravity, Claude Code, Codex, OpenCode, Cursor, Windsurf &amp; Gemini CLI</strong>.
</p>

<p>
  <a href="#quick-install">Quick Install</a> ·
  <a href="#why-auto-skill">Why</a> ·
  <a href="#how-it-works">Pipeline</a> ·
  <a href="#3-human-modes">Modes</a> ·
  <a href="#built-in-skill-forge--cli">CLI &amp; Forge</a> ·
  <a href="#verified-benchmarks">Benchmarks</a> ·
  <a href="#security--privacy">Security</a>
</p>

</div>

---

## Why Auto Skill?

Modern builders install dozens (or hundreds) of `SKILL.md` packages — and then forget which one to call. Stuffing every skill into an AI agent's context burns tokens and causes silent drop-off.

**Auto Skill (`v3.2.0`)** sits quietly beside your coding agent so you **never have to memorize a skill name again**:

| Capability | What It Does for You |
| :--- | :--- |
| **True Intent & Negation Guard** | Cancels double negations (*"don't skip tests"*), blocks negated domains (*"without animations or login"*), handles Hinglish & casual typos, and expands **268 plain-English phrases**. |
| **3-Lane Triage Gate** | Stays **Silent (`0` tokens)** on greetings & read-only questions, runs a **1-skill Quick Pass** for small tweaks, and launches a **Full Studio Relay** for real builds. |
| **15 Domains · 11 Studio Blueprints** | Routes Video, Photo & Image Gen, Podcast Audio, Web/SaaS, Backend API, Flutter, 3D/Game, Security Audit, Data/SQL, Writing, and AI Agents. |
| **Zero-Skill Cold-Start Shield** | Works on Day 0 even with **`0` local skills installed** using built-in senior SOP checklists (`3.9–5.1 ms` warm). |
| **Boss-Mode Glass-Box Receipt** | Shows *what* fired, *why*, active Taste Locks, a direct **`▶ Start:`** pointer, and instant brake pedals (`"skip shield"`, `"stop after Plan/QA"`). |

---

## How It Works

<img src="assets/autoskill-pipeline.svg" alt="Auto Skill 4-Stage Modular Backend Pipeline" width="100%" />

> Deep dives: [ARCHITECTURE.md](./ARCHITECTURE.md) · [RESEARCH_FOUNDATION.md](./RESEARCH_FOUNDATION.md) *(grounded in `RAG-MCP`, `ScaleMCP`, `AnyTool`, `MetaGPT`, `Voyager`, `Proactive Agent`, `PPP`, plus `AutoSkill`, `CoEvoSkills`, `SkillOS`, `Skillsvote`, `SkillDAG`, and `SkillsBench`)*.

---

## Quick Install

Requires only **Python 3.10+** — zero `pip install`, zero background daemons, no admin rights.

**Windows (PowerShell)**
```powershell
irm https://raw.githubusercontent.com/ASKCODER15/auto-skill/main/installers/bootstrap.ps1 | iex
```

**macOS / Linux / WSL**
```bash
curl -fsSL https://raw.githubusercontent.com/ASKCODER15/auto-skill/main/installers/bootstrap.sh | sh
```

Auto-detects and links `~/.agents`, Antigravity, Claude Code *(hook-first, zero double-invocation)*, Codex, OpenCode, Cursor, and Windsurf with backup-safe Always-On triggers and a **Setup Recognition Card**. Clean uninstall anytime: `install.ps1 -Uninstall` or `sh ./installers/install.sh --uninstall`.

---

## 3 Human Modes

Set your default with `auto-skill config --set-mode <mode>` or override per prompt with `--mode`:

| Mode | Best For | Output Style |
| :---: | :--- | :--- |
| **`guide`** *(default)* | Beginners, creators & collaborative builders | Full **4-line Glass-Box Receipt**, Beginner Shield ON, `▶ Start:` pointer, plain-English notes, and Level-Up upgrades. |
| **`ship`** | Experienced engineers who want zero noise | Crisp **1-line compact receipt** and lean direct specialist pointers. |
| **`auto`** | Hands-off end-to-end execution | Full **4-line Glass-Box Receipt**, autonomous Specialist Relay, and proactive Level-Up upgrades. |

<sub>All legacy aliases (`beginner`, `creator`, `pro`, `advanced`, `lean`, `autopilot`, `swarm`, `deep`) remain 100% supported.</sub>

---

## Built-In Skill-Forge & CLI

```bash
# Route any task (pipe safely with --stdin from scripts/agents)
auto-skill advise "Build a modern booking website for my studio"
echo "fix the $HOME CSS bug" | auto-skill advise --stdin --mode ship --format receipt

# Create a spec-compliant SKILL.md and index it instantly (bypasses cooldown)
auto-skill forge create release-notes --summary "Generate semantic release notes from git commits" --domain engineering

# Validate against agentskills.io + secret scan + live FTS5 confusability check
auto-skill forge validate skill/auto-skill/SKILL.md

# Verify Always-On triggers, detect stale paths & DB-vs-disk drift
auto-skill setup-check
auto-skill trigger --status

# Audit duplicates, cross-agent silos, >500-line skills & missing CLIs
auto-skill doctor
auto-skill audit

# Hybrid meaning-search (zero-dep; auto-upgrades with fastembed)
auto-skill search "make my app look less cheap"

# Self-evolving lesson capture & distilled SKILL.md rule proposals
auto-skill learn "Verify zero VO overlap before export" --domain sound-audio --skill audio-mixing
auto-skill distill

# Run the local Golden-Eval Flywheel (P50/P95 latency + Day-0 Shield health)
auto-skill eval
```

---

## Verified Benchmarks

| Verification Gate | `v3.2.0` Result |
| :--- | :--- |
| **Full Automated Test Suite** (`tests/`) | **58 / 58 PASS** *(incl. fuzzing, invariants & chaos regressions)* |
| **20-Case Universal Stress Harness** | **20 / 20 PASS** *(100% structural & semantic)* |
| **Warm Routing Latency (589 skills)** | **`9.98 ms` avg · `19.23 ms` p95 · `19.57 ms` max** |
| **0-Skill Cold-Start Shield (Warm)** | **`3.9 – 5.1 ms`** *(full 11-blueprint SOP fallback)* |
| **Lane 0 Silent / Read-Only Exit** | **`< 0.5 ms`** *(0 disk/SQLite I/O)* |
| **1,000-Skill Discovery (`scanner.py`)** | **`22.7 ms` p50** *(4.3× faster via zero dead `resolve()` syscalls)* |
| **WAL Concurrency & Chaos** | **0 lock errors · 0 DB wipes** *(transient locks never trigger recovery)* |

---

## Visual Identity (Unified Calm Editorial Palette)

Every badge, hero card, and pipeline diagram shares one calm, high-contrast palette:

| Token | Hex | Role |
| :--- | :--- | :--- |
| **Warm Paper** | `#FAF9F6` | Hero & diagram canvas |
| **Charcoal Ink** | `#18181B` | Primary headings & Version badge |
| **Forest Sage** | `#2D6A4F` | Primary accent, Live Site & Pass badges |
| **Mint Leaf** | `#52B788` | Speed / warm-latency highlight |
| **Amber Bronze** | `#B45309` | Zero-Deps & negated-blocklist callouts |
| **Cobalt** | `#1D4ED8` | Shield & MIT License badge |

---

## Security & Privacy

Full audit in [SECURITY.md](./SECURITY.md):
- **100% Offline & Local:** Zero telemetry, zero outbound calls, zero idle RAM.
- **Zero Dangerous Primitives:** No `shell=True`, `eval()`, `exec()`, `os.system()`, or `pickle`; strictly parameterized SQLite queries.
- **Lock-Safe WAL Concurrency:** `PRAGMA journal_mode=WAL`, `busy_timeout=5000`, atomic PID-scoped `env_cache.json` writes, and corruption-only recovery (never wipes on transient locks).
- **Secret-Leak Guardrail:** `forge validate` flags exposed API keys (`sk-`, `AIza`, `ghp_`, `AKIA`) and hardcoded user home paths.

---

<div align="center">

Designed & engineered by **[Anmol Dubey (`ASKCODER15`)](https://github.com/ASKCODER15)** · Live at **[askcoder15.github.io/auto-skill](https://askcoder15.github.io/auto-skill/)**

</div>
