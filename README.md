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
  <a href="#the-problem">Why</a> ·
  <a href="#see-it-in-action">Live Output</a> ·
  <a href="#how-it-works">Pipeline</a> ·
  <a href="#quick-install">Install</a> ·
  <a href="#3-human-modes">Modes</a> ·
  <a href="#cli--skill-forge">CLI &amp; Forge</a> ·
  <a href="#verified-benchmarks">Benchmarks</a>
</p>

</div>

---

## The Problem

Modern AI builders install dozens — or hundreds — of `SKILL.md` playbooks across multiple coding agents. Then two things break:

1. **You forget which skill to invoke** — so you fall back to generic prompts and leave pro workflows unused.
2. **Dumping every skill into context kills quality** — wasting tokens and diluting instructions.

**Auto Skill (`v3.2.0`)** fixes both automatically. It runs locally in **under 10 ms**, reads your plain-English prompt, understands *what you want AND what you forbade*, and hands your AI agent the exact specialist playbook(s) — **zero skill names memorized, zero background daemons, zero API keys.**

---

## See It in Action

```text
> "build a landing page without animations or login"

⚡ Auto Skill [Guide Mode] • Routed in 11.6ms (589 skills indexed)
• Goal: Full-Stack Web / SaaS / Landing Page Studio Pipeline (Full Relay)
• Skills: frontend-design-direction, impeccable, hallmark, nextjs-on-cloudflare, a11y-debugging
• Shield Added: Anti-Slop UI, Mobile-First, A11y & Perf QA
• Controls: Reply "skip shield" for raw mode, or "stop after Plan" to review first.

▶ Start: frontend-design-direction -> ~/.agents/skills/frontend-design-direction/SKILL.md
```

- **Negation-Aware:** *"without animations or login"* automatically blocks `animation`, `motion`, `video`, `auth`, and `login` skills from leaking in.
- **Silent When Needed:** *"hi"*, *"git branch"*, *"fix this typo"*, or *"explain how to edit a video in ffmpeg"* exit in **`<0.5 ms`** with **`0` tokens spent**.
- **Works With 0 Skills Installed:** On Day 0, the built-in **Zero-Skill Shield** supplies senior SOP checklists across **11 blueprints** in **`3.9–5.1 ms`**.

---

## Key Capabilities

| Capability | What It Delivers |
| :--- | :--- |
| **3-Lane Triage Gate** | **Lane 0** Silent (`<0.5 ms`) · **Lane 1** 1-skill Quick Pass (`~4 ms`) · **Lane 2** Full Studio Relay (`~10 ms`). |
| **True Intent Understanding** | Double-negation cancellation (*"don't skip tests"*), Hinglish & casual typo rescue, and **268 plain-English → pro-jargon** expansions. |
| **15 Domains · 11 Blueprints** | Video, Photo & Image Gen, Podcast Audio, Web/SaaS, Backend API, Flutter, 3D/Game, Security Audit, Data/SQL, Writing & AI Agents. |
| **Boss-Mode Receipt** | Inline **Taste Lock** badge, direct **`▶ Start:`** pointer, preserved QA skill, and instant brake pedals (`"skip shield"`, `"stop after Plan/QA"`). |
| **Built-In Skill-Forge** | Scaffold and validate portable `agentskills.io`-compliant `SKILL.md` packages with secret scanning & live FTS5 confusability checks. |
| **Self-Evolving Loop** | Capture lessons (`learn`), distill human-reviewed rule proposals (`distill`), and track local P50/P95 speed (`eval`). |

---

## How It Works

<img src="assets/autoskill-pipeline.svg" alt="Auto Skill 4-Stage Modular Backend Pipeline" width="100%" />

> Deep dives: [ARCHITECTURE.md](./ARCHITECTURE.md) · [RESEARCH_FOUNDATION.md](./RESEARCH_FOUNDATION.md) *(grounded in `RAG-MCP`, `ScaleMCP`, `AnyTool`, `MetaGPT`, `Voyager`, `Proactive Agent`, `PPP`, `AutoSkill`, `CoEvoSkills`, `SkillOS`, `Skillsvote`, `SkillDAG`, and `SkillsBench`)*.

---

## Quick Install

Requires only **Python 3.10+** — zero `pip install`, zero daemons, no admin rights.

**Windows (PowerShell)**
```powershell
irm https://raw.githubusercontent.com/ASKCODER15/auto-skill/main/installers/bootstrap.ps1 | iex
```

**macOS / Linux / WSL**
```bash
curl -fsSL https://raw.githubusercontent.com/ASKCODER15/auto-skill/main/installers/bootstrap.sh | sh
```

Automatically links `~/.agents`, Antigravity, Claude Code *(hook-first, zero double-invocation)*, Codex, OpenCode, Cursor, and Windsurf with backup-safe Always-On triggers and a **Setup Recognition Card**. Clean uninstall anytime: `install.ps1 -Uninstall` or `sh ./installers/install.sh --uninstall`.

---

## 3 Human Modes

| Mode | Best For | Output Style |
| :---: | :--- | :--- |
| **`guide`** *(default)* | Beginners, creators & collaborative builders | Full **4-line Glass-Box Receipt**, Beginner Shield ON, `▶ Start:` pointer, plain-English notes, and Level-Up upgrades. |
| **`ship`** | Engineers who want maximum speed & zero noise | Crisp **1-line compact receipt** and lean direct specialist pointers. |
| **`auto`** | Hands-off end-to-end execution | Full **4-line Glass-Box Receipt**, autonomous Specialist Relay, and proactive Level-Up upgrades. |

<sub>Legacy aliases (`beginner`, `creator`, `pro`, `advanced`, `lean`, `autopilot`, `swarm`, `deep`) remain 100% supported.</sub>

---

## CLI & Skill-Forge

```bash
# Route any task (use --stdin for safe shell-free piping)
auto-skill advise "Build a modern booking website for my studio"
echo "fix the $HOME CSS bug" | auto-skill advise --stdin --mode ship --format receipt

# Create & validate a reusable SKILL.md (immediately indexed)
auto-skill forge create release-notes --summary "Generate semantic release notes from git commits" --domain engineering
auto-skill forge validate skill/auto-skill/SKILL.md

# Verify Always-On triggers, stale paths & DB-vs-disk drift
auto-skill setup-check
auto-skill trigger --status

# Audit duplicates, silos, >500-line skills & missing CLIs
auto-skill doctor
auto-skill audit

# Hybrid meaning-search, lesson capture & local eval flywheel
auto-skill search "make my app look less cheap"
auto-skill learn "Verify zero VO overlap before export" --domain sound-audio --skill audio-mixing
auto-skill distill
auto-skill eval
```

---

## Verified Benchmarks

| Verification Gate | `v3.2.0` Result |
| :--- | :--- |
| **Full Automated Test Suite** (`tests/`) | **58 / 58 PASS** *(fuzzing, invariants, chaos & regression suites)* |
| **20-Case Universal Stress Harness** | **20 / 20 PASS** *(100% structural & semantic)* |
| **Warm Routing Latency (589 skills)** | **`9.98 ms` avg · `19.23 ms` p95 · `19.57 ms` max** |
| **0-Skill Cold-Start Shield (Warm)** | **`3.9 – 5.1 ms`** *(full 11-blueprint SOP fallback)* |
| **Lane 0 Silent / Read-Only Exit** | **`< 0.5 ms`** *(0 disk/SQLite I/O)* |
| **1,000-Skill Discovery (`scanner.py`)** | **`22.7 ms` p50** *(4.3× faster via zero dead `resolve()` syscalls)* |
| **WAL Concurrency & Chaos** | **0 lock errors · 0 DB wipes** *(transient locks never trigger recovery)* |

---

## Security & Privacy

Full policy in [SECURITY.md](./SECURITY.md):
- **100% Offline & Local:** Zero telemetry, zero outbound calls, zero idle RAM.
- **Zero Dangerous Primitives:** No `shell=True`, `eval()`, `exec()`, `os.system()`, or `pickle`; strictly parameterized SQLite queries.
- **Lock-Safe WAL Concurrency:** `PRAGMA journal_mode=WAL`, `busy_timeout=5000`, atomic PID-scoped `env_cache.json` writes, and corruption-only recovery.
- **Secret-Leak Guardrail:** `forge validate` flags exposed API keys (`sk-`, `AIza`, `ghp_`, `AKIA`) and hardcoded user home paths.

---

<div align="center">

Engineered by **[Anmol Dubey (`ASKCODER15`)](https://github.com/ASKCODER15)** · Live at **[askcoder15.github.io/auto-skill](https://askcoder15.github.io/auto-skill/)**

</div>
