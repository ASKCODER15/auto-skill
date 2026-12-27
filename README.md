<p align="center">
  <img src="./assets/hero-banner.png" alt="Auto Skill — Universal Proactive Skill Orchestrator for All Coding Agents" width="100%" />
</p>

<p align="center">
  <img src="./assets/logo.png" alt="Auto Skill Emblem" width="84" />
</p>

<h1 align="center">Auto Skill</h1>

<p align="center">
  <strong>One Prompt. Every Specialist. Zero Chaos.</strong><br/>
  <em>The automatic Creative Director &amp; CTO side-agent that turns chaotic skill folders into a calm, studio-grade relay — crafted with precision, speed, and a spark of Indian craft.</em>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Dependencies-0%20(Python%20Stdlib)-FF8C1A?style=for-the-badge&logo=python&logoColor=white" alt="Zero Dependencies" />
  <img src="https://img.shields.io/badge/Warm%20Routing-%3C30ms-00B4A6?style=for-the-badge" alt="Under 30ms" />
  <img src="https://img.shields.io/badge/Idle%20RAM-0%20MB%20Offline-FF3B1D?style=for-the-badge" alt="Zero Idle RAM" />
  <img src="https://img.shields.io/badge/Works%20With-Antigravity%20%7C%20Claude%20%7C%20Codex%20%7C%20OpenCode%20%7C%20Cursor-1B223D?style=for-the-badge" alt="All Coding Agents" />
  <img src="https://img.shields.io/badge/License-MIT-FAF6EE?style=for-the-badge&labelColor=0B0D18" alt="MIT License" />
</p>

<p align="center">
  <a href="https://askcoder15.github.io/auto-skill/"><strong>🌐 Live Website</strong></a> •
  <a href="#-one-line-install">Quick Install</a> •
  <a href="#-glass-box-receipt">Glass-Box Receipt</a> •
  <a href="#-how-it-works">Animated Pipeline</a> •
  <a href="#-3-simple-modes">3 Simple Modes</a> •
  <a href="#-built-in-skill-forge">Skill-Forge</a> •
  <a href="#-security--privacy-first">Security &amp; Privacy</a>
</p>

---

## Why Auto Skill? *(Seedha Point)*

Modern creators, engineers, designers, video editors, students, and non-coders all hit the same wall: **too many AI skills exist, nobody remembers all their names, and stuffing hundreds of `SKILL.md` files into an AI agent causes silent context drop-off and "Skill Soup."**

When you type *"edit this raw clip into a fire Instagram reel"* or *"build a booking website for my gym"*, a regular coding agent does the literal bare minimum—while your best specialist skills sit untouched on disk (or a brand-new user with **0 skills** gets generic AI slop with zero security or QA).

**Auto Skill (`v3.0.0`)** fixes this at the root—like a sharp senior director sitting right beside your AI agent:

- **4-Line Glass-Box Receipt + Real Brake Pedals:** Always shows *what* fired, *why*, and lets you steer in one phrase (`"skip shield"` for instant 0-token raw mode, or `"stop after Plan"` to pause for review).
- **Zero-Skill Shield (Day-0 Magic):** Even with **`0` local skills installed**, Auto Skill delivers curated built-in senior SOP checklists across 9 fields on Day 1—never a blank screen.
- **Always-On Zero-Memory Trigger:** Wakes up automatically on real tasks (`<30 ms`, `0` LLM tokens to scan) and stays **100% silent (`0` tokens)** on greetings, quick questions, and 1-line typo fixes.
- **Stage-by-Stage Specialist Relay:** Loads only **1–2 specialists per stage** (`Plan/Story -> Design/Type -> Build/Edit -> Polish/Sound -> Security -> QA`), handing off a clean artifact at every step.
- **Built-In Skill-Forge (`auto-skill forge`):** Author, lint, secret-scan, and check live confusability for your own reusable `SKILL.md` files following the official `agentskills.io` standard.

---

## ⚡ One-Line Install

Requires only **Python 3.10+** — **zero `pip install`**, **zero background servers**, **no admin privileges needed**.

### Windows (PowerShell)
```powershell
# One-line instant install (clones, links all agents, activates Always-On Trigger & prints Setup Card):
irm https://raw.githubusercontent.com/ASKCODER15/auto-skill/main/installers/bootstrap.ps1 | iex
```
```powershell
# Or from a locally cloned folder:
powershell -ExecutionPolicy Bypass -File ".\installers\install.ps1"
```

### macOS / Linux / WSL
```bash
# One-line instant install:
curl -fsSL https://raw.githubusercontent.com/ASKCODER15/auto-skill/main/installers/bootstrap.sh | sh
```
```bash
# Or from a locally cloned folder:
sh ./installers/install.sh
```

The installer automatically discovers every coding agent on your machine (`Antigravity / Gemini CLI`, `Claude Code`, `OpenAI Codex`, `OpenCode`, `Cursor`, `Windsurf`, `~/.agents`), safely wires the **Always-On Zero-Memory Trigger** (creating `.autoskill.bak` backups first), indexes your local skills, and prints an instant **Setup Recognition Card** (`auto-skill setup-check`).

Clean 1-command rollback anytime: `install.ps1 -Uninstall` · `sh ./installers/install.sh --uninstall` · `auto-skill trigger --remove`.

---

## 🔍 Glass-Box Receipt

Every activation opens with a clean 4-line receipt so you are **always in total control**:

```text
Auto Skill [Guide Mode] • Routed in 24.8ms (580 skills indexed)
• Goal    : Full-Stack Web / SaaS / Landing Page Studio Pipeline (Full Relay)
• Skills  : modern-web-guidance, hallmark, netlify-frameworks, turnstile-spin, web-perf
• Shield  : Anti-Slop UI, Mobile-First, Auth & Input Shield, A11y & Perf QA
• Controls: Reply "skip shield" for raw mode, or "stop after Plan" to review first.
```

- **Brand-new user with `0` local skills?** Skills line seamlessly switches to `0 local skills -> Built-in <Pipeline>` with concrete senior checklists at every stage!
- **Focused tweak (e.g., *"add dark mode toggle"*)?** Automatically uses the lean **`Quick Pass`** lane instead of a heavy 6-stage ceremony.

---

## 🧭 How It Works

<p align="center">
  <img src="./assets/architecture.svg" alt="Auto Skill Animated Specialist Relay Architecture" width="100%" />
</p>

Deep-dive docs: [ARCHITECTURE.md](./ARCHITECTURE.md) · [RESEARCH_FOUNDATION.md](./RESEARCH_FOUNDATION.md) *(grounded in 7 peer-reviewed arXiv papers: `RAG-MCP`, `ToolLLM`, `ScaleMCP`, `AnyTool`, `MetaGPT`, `Voyager`, `Proactive Agent`, and `PPP`)*.

---

## 🎯 3 Simple Modes

Choose your comfort level once (`auto-skill config --set-mode <mode>`) or override per prompt with `--mode`:

| Mode | Made For | Behavior |
|---|---|---|
| **`guide`** *(default)* | **Beginners, creators & collaborative builders** | Shows the 4-line Glass-Box Receipt, runs full Beginner / Zero-Skill Shield, explains steps clearly, and offers 1–2 Level-Up surprise upgrades. |
| **`auto`** | **Fast, hands-off shipping** | Compact receipt, executes directly stage-by-stage with a lean token cap (`5` core skills, `1` upgrade). |
| **`deep`** | **Principal architects & multi-agent squads** | Up to 3 specialists on complex stages + strict Security, Performance & QA verification gates. |

<sub>100% backwards-compatible silent aliases: `--profile beginner | creator | pro | advanced | lean | autopilot | swarm` remain fully supported.</sub>

---

## 🌍 Built for Every Field (Basic to Advanced)

| Field | Just Type Naturally (Zero Skill Names Needed!) | Specialist Relay Auto-Activated |
|---|---|---|
| **Web Apps & SaaS** | *"Make me a website where people can book gym appointments"* | Architecture → Anti-Slop UI & Typography → Responsive Build → Micro-Animations → Security Shield → A11y/Perf QA + *Level-Up: Launch Video* |
| **Video & Social Reels** | *"Edit this raw clip into a viral Instagram reel"* | 2s Hook & Cuts → Kinetic Typography → 9:16 Short-Form Edit → `-14 LUFS` Audio & Captions → Video QA + *Level-Up: Beat SFX & Cover* |
| **REA Video Breakdown** | *"How was this reference video made? Reverse engineer & remake it"* | Shot-by-Shot Breakdown → Style/Color Match → Layered Rebuild → Beat-Sync Audio → Frame Parity QA |
| **Typography & Motion** | *"Animate a kinetic typography title card with beat-synced SFX"* | Art Direction → Kinetic Type → Frame-Accurate Motion → Beat-Sync SFX → Frame QA |
| **3D Websites & Games** | *"Build a 3D Three.js product fly-over with studio lighting"* | 3D Fundamentals → PBR Lighting → Controls/Physics → Postprocessing → 60fps Perf QA |
| **Writing & Marketing** | *"Plan a launch marketing campaign and team handbook"* | Research & Strategy → Visual Diagrams → Structured Copy → Citation & Clarity QA |
| **Data & Productivity** | *"Build a KPI analytics dashboard and weekly tracker"* | Schema Design → Executive Charts → Automated Pipeline → Accuracy & Speed QA |
| **Mobile & Cloud APIs** | *"Build a responsive Flutter app with auth and widget tests"* | Layered Arch → Adaptive UI → Typed API → Auth/Rules Security → Widget Tests |
| **Science & Robotics** *(Gated)* | *"Check ClinVar BRCA1 variant"* / *"Validate MuJoCo MJCF"* | Strictly blocked during general tasks (0 leaks); unlocks cleanly when genuinely requested |

---

## 🛠️ Built-In Skill-Forge & Power Commands

```bash
# 1. Route any task into a Glass-Box Specialist Relay
auto-skill advise "Build a modern booking site for my bakery"

# 2. Forge a brand-new portable SKILL.md (instantly indexed across all agents!)
auto-skill forge create release-notes --summary "Generate clean semantic release notes from git commits" --domain engineering

# 3. Validate any SKILL.md against the official agentskills.io spec + secret scan + live confusability check
auto-skill forge validate skill/auto-skill/SKILL.md

# 4. Audit duplicates, cross-agent silos & missing CLIs
auto-skill doctor

# 5. Find missing market tools or skill packs for any domain
auto-skill gaps "3d web game with shaders and sound design"

# 6. Run the local Golden-Eval Flywheel (Day-0 Zero-Skill Shield + P50/P95 latency + override calibration)
auto-skill eval

# 7. Reinforce winning specialists (Laplace-UCB Bandit Learning)
auto-skill feedback kinetic-typography --win
```

---

## 🛡️ Security & Privacy First

Auto Skill is engineered to **never harm, track, or expose any user anywhere in the world** (full audit in [SECURITY.md](./SECURITY.md)):

- **100% Offline Local Engine:** Zero outbound network calls (`0` telemetry, `0` cloud tracking).
- **Zero Dangerous Primitives:** Zero `shell=True`, `eval()`, `exec()`, `os.system()`, or `pickle` anywhere in the codebase; 100% parameterized SQLite queries.
- **Secret-Leak Guardrail:** `auto-skill forge validate` automatically blocks leaked API keys (`sk-`, `AIza`, `ghp_`, `AKIA`) and warns on hardcoded home paths.
- **Safe Reversible Install:** Automatically backs up `~/.claude/settings.json` (`.autoskill.bak`) and isolates rule blocks inside `<!-- AUTO-SKILL:START -->` markers for clean 1-command uninstall.

---

## ✅ Verified Benchmarks & CI Matrix

Automated multi-OS CI (`.github/workflows/ci.yml`) tests every commit on **Ubuntu, macOS, and Windows** across **Python 3.10, 3.12, and 3.13**:

| Verification Gate | Result |
|---|---|
| Isolated Unit Suite (`tests/test_unit.py`) | **14 / 14 PASS** *(Triage, Zero-Skill Shield, Controls, Aliases, Skill-Forge, Eval, Triggers)* |
| Portable Cross-Field Benchmark (`tests/test_universal_benchmark.py`) | **26 / 26 PASS** *(14 domains + Brand Isolation + 0% false alarms)* |
| Self-Validation (`auto-skill forge validate skill/auto-skill/SKILL.md`) | **100 / 100** *(`agentskills.io` compliant, 0 warnings)* |
| Stress Test on Real Multi-Agent Laptop (`766` files → `580` skills) | **~23–27 ms warm P50** · **`0` external dependencies** |

<details>
<summary><strong>Preview: Social Card Thumbnail (<code>assets/social-thumbnail.png</code>)</strong></summary>
<p align="center">
  <img src="./assets/social-thumbnail.png" alt="Auto Skill GitHub Social Preview Thumbnail" width="85%" />
</p>
</details>

---

<p align="center">
  Crafted with curiosity, discipline &amp; modern Indian pop by <a href="https://github.com/ASKCODER15"><strong>Anmol Dubey</strong></a> 🇮🇳<br/>
  <sub>Built for every creator, student, non-coder, and engineer trying to turn one simple idea into something extraordinary.</sub>
</p>
