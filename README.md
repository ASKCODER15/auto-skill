<div align="center">

<img src="assets/autoskill-hero.svg" alt="Auto Skill v3.0 — One Prompt. Every Specialist. Zero Chaos." width="100%" />

<br />
<br />

<p>
  <a href="https://askcoder15.github.io/auto-skill/">
    <img src="https://img.shields.io/badge/Live_Site-askcoder15.github.io-2D6A4F?style=for-the-badge&logo=githubpages&logoColor=white" alt="Live Site" />
  </a>
  <img src="https://img.shields.io/badge/Version-3.0.0-18181B?style=for-the-badge" alt="Version 3.0.0" />
  <img src="https://img.shields.io/badge/Warm_Latency-7.3ms_avg-52B788?style=for-the-badge" alt="Warm Latency" />
  <img src="https://img.shields.io/badge/Dependencies-Zero-B45309?style=for-the-badge" alt="Zero Dependencies" />
  <img src="https://img.shields.io/badge/License-MIT-1D4ED8?style=for-the-badge" alt="MIT License" />
</p>

<p>
  <strong>One prompt. Every specialist. Zero chaos.</strong><br />
  A calm, zero-dependency skill orchestrator for <strong>Antigravity, Claude Code, Codex, OpenCode, Cursor &amp; Windsurf</strong>.
</p>

<p>
  <a href="#quick-install">Quick Install</a> ·
  <a href="#architecture">How It Works</a> ·
  <a href="#3-human-modes">3 Modes</a> ·
  <a href="#built-in-skill-forge">Skill-Forge</a> ·
  <a href="#benchmarks">Benchmarks</a> ·
  <a href="#security--privacy">Security</a>
</p>

</div>

---

## Why Auto Skill?

Modern builders install dozens (or hundreds) of `SKILL.md` packages — and then forget which one to call. Stuffing every skill into an AI agent's context causes silent drop-off and bloated prompts.

**Auto Skill (`v3.0.0`)** sits quietly beside your coding agent:
- **Understands intent, not just keywords:** Strips negated clauses (*"don't change the design, just tell me why the page is slow"* → **Silent**), blocks forbidden domains, and expands **268 plain-English phrases** into pro-level queries.
- **3-Lane Triage Gate:** Stays **silent (`0` tokens)** on greetings and read-only questions, runs a **1-skill Quick Pass** for small edits, and launches a **Full Studio Relay** for real builds.
- **Zero-Skill Cold-Start Shield:** Works even with **`0` local skills installed** using built-in senior SOP checklists across 14 domains.
- **Transparent Glass-Box Receipt:** Shows *what* fired, *why*, and instant brake pedals (`"skip shield"` or `"stop after Plan"`).

---

## Architecture

<img src="assets/autoskill-pipeline.svg" alt="Auto Skill v3.0 4-Stage Modular Backend Pipeline" width="100%" />

Deep dives: [ARCHITECTURE.md](./ARCHITECTURE.md) · [RESEARCH_FOUNDATION.md](./RESEARCH_FOUNDATION.md) *(grounded in `RAG-MCP`, `ScaleMCP`, `AnyTool`, `MetaGPT`, `Voyager`, `Proactive Agent`, `PPP`, plus 2026 upgrades: `AutoSkill`, `CoEvoSkills`, `SkillOS`, `Skillsvote`, `SkillDAG`, and `SkillsBench`)*.

---

## Quick Install

Requires only **Python 3.10+** — zero `pip install`, zero background daemons, no admin rights required.

**Windows (PowerShell)**
```powershell
irm https://raw.githubusercontent.com/ASKCODER15/auto-skill/main/installers/bootstrap.ps1 | iex
```

**macOS / Linux / WSL**
```bash
curl -fsSL https://raw.githubusercontent.com/ASKCODER15/auto-skill/main/installers/bootstrap.sh | sh
```

Automatically links every detected agent (`~/.agents`, Antigravity, Claude Code, Codex, OpenCode, Cursor, Windsurf), installs backup-safe Always-On triggers, indexes local skills, and prints your **Setup Recognition Card**. Clean uninstall anytime: `install.ps1 -Uninstall` or `sh ./installers/install.sh --uninstall`.

---

## 3 Human Modes

Set your default once with `auto-skill config --set-mode <mode>` or override per prompt with `--mode`:

| Mode | Best For | Output Style |
| :---: | :--- | :--- |
| **`guide`** *(default)* | Beginners, creators & collaborative builders | Full **4-line Glass-Box Receipt**, Beginner Shield ON, plain-English notes, and 1–2 Level-Up upgrades. |
| **`ship`** | Experienced engineers who want zero noise | Crisp **1-line compact receipt** and lean direct specialist pointers. |
| **`auto`** | Hands-off end-to-end execution | Full **4-line Glass-Box Receipt**, autonomous Specialist Relay, and proactive 2-lane Level-Up upgrades. |

<sub>All legacy aliases (`beginner`, `creator`, `pro`, `advanced`, `lean`, `autopilot`, `swarm`, `deep`) remain 100% supported.</sub>

---

## Built-In Skill-Forge & Core Commands

```bash
# Route any task into a Glass-Box Specialist Relay
auto-skill advise "Build a modern booking website for my studio"

# Compact 1-line Ship Mode receipt
auto-skill advise "fix the SQLite query timeout" --mode ship --format receipt

# Create a spec-compliant SKILL.md and index it instantly
auto-skill forge create release-notes --summary "Generate semantic release notes from git commits" --domain engineering

# Validate against agentskills.io + secret scan + live confusability check
auto-skill forge validate skill/auto-skill/SKILL.md

# Audit duplicates, cross-agent silos & missing CLIs
auto-skill doctor

# Find missing tools or skill packs for any domain
auto-skill gaps "3d web game with shaders and sound design"

# Run the local Golden-Eval Flywheel (P50/P95 latency + Day-0 Shield health)
auto-skill eval

# 2026 Self-Evolving Skill OS commands (zero-daemon, human-in-the-loop)
# Hybrid meaning-search (works zero-dep; auto-upgrades with `pip install fastembed`)
auto-skill search "make my app look less cheap"

# SkillOS / Skillsvote read-only lifecycle audit (duplicates, >500-line SKILL.md, weak triggers)
auto-skill audit

# AutoSkill / CoEvoSkills lesson capture & proposed SKILL.md + verifier checklists
auto-skill learn "Verify zero VO overlap before export" --domain sound-audio --skill audio-mixing
auto-skill distill
```

---

## Benchmarks

| Verification Gate | `v3.0.0` Result |
| :--- | :--- |
| **Isolated Unit Suite** (`test_unit.py`, `test_negation_and_readonly.py`, `test_v3_backend.py`) | **32 / 32 PASS** *(3.18s)* |
| **Portable Cross-Field Benchmark** (`test_universal_benchmark.py`) | **26 / 26 PASS** · **`7.26 ms` avg warm** |
| **Live 514-Skill Multi-Agent Laptop (`621` files)** | **`8.6 – 11.4 ms` warm** · **`898 ms` cold sync** |
| **Lane 0 Silent / Read-Only Question Exit** | **`< 0.5 ms`** *(0 disk/SQLite I/O)* |
| **Self-Validation** (`forge validate skill/auto-skill/SKILL.md`) | **100 / 100** *(0 warnings)* |

---

## Security & Privacy

Full audit in [SECURITY.md](./SECURITY.md):
- **100% Offline & Local:** Zero telemetry, zero outbound calls, zero idle RAM.
- **Zero Dangerous Primitives:** No `shell=True`, `eval()`, `exec()`, `os.system()`, or `pickle`; strictly parameterized SQLite queries.
- **Safe WAL Concurrency:** `PRAGMA journal_mode=WAL` + `busy_timeout=5000` + corruption quarantine/recovery preserving user bandit feedback.
- **Secret-Leak Guardrail:** `forge validate` flags exposed API keys (`sk-`, `AIza`, `ghp_`, `AKIA`) and hardcoded user home paths.

---

<div align="center">

Designed & engineered by **[Anmol Dubey (`ASKCODER15`)](https://github.com/ASKCODER15)** · Live at **[askcoder15.github.io/auto-skill](https://askcoder15.github.io/auto-skill/)**

</div>
