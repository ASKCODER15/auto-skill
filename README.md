<div align="center">

<img src="assets/autoskill-hero.svg" alt="Auto Skill — One Prompt. Every Specialist. Zero Chaos." width="100%" />

<br /><br />

<p>
  <a href="https://askcoder15.github.io/auto-skill/">
    <img src="https://img.shields.io/badge/LIVE_DEMO-askcoder15.github.io-2D6A4F?style=for-the-badge&logo=githubpages&logoColor=white" alt="Live Site" />
  </a>
  <img src="https://img.shields.io/badge/VERSION-3.2.0-18181B?style=for-the-badge" alt="Version 3.2.0" />
  <img src="https://img.shields.io/badge/TESTS-58%2F58_PASS-2D6A4F?style=for-the-badge" alt="58/58 Tests Passing" />
  <img src="https://img.shields.io/badge/LATENCY-9.9MS_AVG-18181B?style=for-the-badge" alt="Warm Latency" />
  <img src="https://img.shields.io/badge/DEPS-ZERO-2D6A4F?style=for-the-badge" alt="Zero Dependencies" />
  <img src="https://img.shields.io/badge/LICENSE-MIT-18181B?style=for-the-badge" alt="MIT License" />
</p>

<p>
  <strong>One prompt. Every specialist. Zero chaos.</strong><br />
  A quiet, zero-dependency skill orchestrator for <strong>Antigravity, Claude Code, Codex, OpenCode, Cursor, Windsurf &amp; Gemini CLI</strong>.
</p>

<p>
  <a href="#see-it-in-action">Preview</a> ·
  <a href="#quick-install">Install</a> ·
  <a href="#how-it-works">Pipeline</a> ·
  <a href="#modes">Modes</a> ·
  <a href="#verified-benchmarks">Benchmarks</a> ·
  <a href="#security">Security</a>
</p>

<br />

<img src="assets/autoskill-metrics.svg" alt="Auto Skill Metrics — 9.9ms avg warm, 58/58 tests passing, 0 dependencies, 100% offline" width="100%" />

</div>

<br />

---

## See It in Action

Most AI builders install dozens — or hundreds — of `SKILL.md` playbooks, then forget which one to call. **Auto Skill** sits silently beside your agent, reads plain English *(including what you forbade)*, and hands over the exact specialist playbook in **under 10 ms**.

<div align="center">
  <img src="assets/autoskill-receipt.svg" alt="Auto Skill 3-Lane Triage and Live Glass-Box Receipt" width="100%" />
</div>

<br />

| What Makes It Different | How It Works |
| :--- | :--- |
| **True Intent & Negation Guard** | Cancels double negations (*"don't skip tests"*), blocks negated domains (*"without animations or login"*), rescues Hinglish & casual typos, and expands **268 everyday phrases**. |
| **15 Domains · 11 Studio Blueprints** | Covers Video, Photo & Image Gen, Podcast Audio, Web/SaaS, Backend API, Flutter, 3D/Game, Security Audit, Data/SQL, Writing & AI Agents. |
| **Day-0 Zero-Skill Shield** | Works even with **`0` local skills installed** using built-in senior SOP checklists (`3.9–5.1 ms` warm). |
| **Boss-Mode Receipt** | Inline **Taste Lock** badge, direct **`▶ Start:`** pointer, preserved QA skill, and instant brake pedals (`"skip shield"`, `"stop after Plan/QA"`). |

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

> Auto-links `~/.agents`, Antigravity, Claude Code *(hook-first, zero double-invocation)*, Codex, OpenCode, Cursor, and Windsurf with backup-safe Always-On triggers. Clean uninstall anytime: `install.ps1 -Uninstall` or `sh ./installers/install.sh --uninstall`.

---

## How It Works

<div align="center">
  <img src="assets/autoskill-pipeline.svg" alt="Auto Skill 4-Stage Modular Backend Pipeline" width="100%" />
</div>

<p align="center">
  <sub>Grounded in <code>RAG-MCP</code>, <code>ScaleMCP</code>, <code>AnyTool</code>, <code>MetaGPT</code>, <code>Voyager</code>, <code>Proactive Agent</code>, <code>PPP</code>, <code>AutoSkill</code>, <code>CoEvoSkills</code>, <code>SkillOS</code>, <code>Skillsvote</code>, <code>SkillDAG</code> &amp; <code>SkillsBench</code> — see <a href="./ARCHITECTURE.md">ARCHITECTURE.md</a> and <a href="./RESEARCH_FOUNDATION.md">RESEARCH_FOUNDATION.md</a>.</sub>
</p>

---

## Modes

| Mode | Best For | Output Style |
| :---: | :--- | :--- |
| **`guide`** *(default)* | Beginners, creators & collaborative builders | Full **4-line Glass-Box Receipt**, Beginner Shield ON, `▶ Start:` pointer, plain-English notes, and Level-Up upgrades. |
| **`ship`** | Engineers who want speed & zero noise | Crisp **1-line compact receipt** and lean direct specialist pointers. |
| **`auto`** | Hands-off end-to-end execution | Full **4-line Glass-Box Receipt**, autonomous Specialist Relay, and proactive Level-Up upgrades. |

<details>
<summary><strong>CLI & Built-In Skill-Forge Commands</strong></summary>

<br />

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

<sub>Legacy mode aliases (<code>beginner</code>, <code>creator</code>, <code>pro</code>, <code>advanced</code>, <code>lean</code>, <code>autopilot</code>, <code>swarm</code>, <code>deep</code>) remain 100% supported.</sub>

</details>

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

## Security

Full policy in [SECURITY.md](./SECURITY.md) — **100% offline**, zero telemetry, zero dangerous primitives (`shell=True`, `eval`, `exec`, `os.system`, `pickle`), lock-safe SQLite WAL concurrency, atomic PID-scoped cache writes, and automatic secret-leak scanning in `forge validate`.

---

<div align="center">

<sub>Engineered by <a href="https://github.com/ASKCODER15"><strong>Anmol Dubey (ASKCODER15)</strong></a> · Live at <a href="https://askcoder15.github.io/auto-skill/"><strong>askcoder15.github.io/auto-skill</strong></a> · MIT License</sub>

</div>
