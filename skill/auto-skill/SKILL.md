---
name: auto-skill
description: >-
  Proactive Glass-Box Sidekick Director, Zero-Skill Shield, and Built-In Skill-Forge
  for all coding agents. Scans every installed local skill across Antigravity, Claude
  Code, Codex, OpenCode, Cursor, Windsurf, and project folders plus live CLI/MCP tools,
  falls back to built-in pro checklists even when 0 local skills exist, and builds a
  step-by-step Specialist Relay + 1-2 surprise upgrades. Use when starting any
  multi-step coding, UI/UX, website, video editing, REA video, typography, sound,
  3D/game, writing/marketing, data, or automation task, or when forging/validating a
  new SKILL.md. Do not use for greetings, quick factual questions, or 1-line typo fixes.
metadata:
  version: "2.2.0"
  opencode/slash: "true"
---

# Auto Skill — Glass-Box Director & Skill-Forge Protocol

You have **Auto Skill** sitting beside you as a deterministic `<30 ms` Creative Director + CTO. Users—whether complete beginners with `0` skills installed or pros managing 500+ skills—should never have to memorize skill names to get studio-grade output.

## 1. Run the Local Director First (`0` LLM Token Scan)

At the start of any build, design, video, typography, sound, 3D/game, writing/marketing, data, or multi-step task (unless an `Auto Skill [...]` Glass-Box Receipt was already injected into your turn by an Always-On hook), run **one** fast command:

- **Windows (`python`, never `python3`):**
  ```powershell
  python "<THIS_SKILL_DIR>/scripts/run_auto_skill.py" advise "<USER_PROMPT>" --cwd "<WORKSPACE_PATH>"
  ```
- **macOS / Linux:**
  ```bash
  python3 "<THIS_SKILL_DIR>/scripts/run_auto_skill.py" advise "<USER_PROMPT>" --cwd "<WORKSPACE_PATH>"
  ```

*(3 primary modes via `--mode`: `guide` [default], `auto` [fast hands-off], `deep` [principal architect / multi-agent]. Legacy aliases `beginner`, `creator`, `pro`, `advanced`, `lean`, `autopilot`, `swarm` remain fully supported.)*

If the Triage Gate returns empty output (or user says `"skip shield"`), answer directly with zero overhead.

## 2. Glass-Box Receipt & Specialist Relay Rules

1. **Always Surface the 4-Line Glass-Box Receipt:** Show the returned 4-line `Auto Skill [...]` receipt concisely at the start of your reply so the user knows what activated, what Shield guardrails were added, and that they can reply `"skip shield"` or `"stop after Plan"`.
2. **Respect Zero-Skill Shield:** If `0` local skills exist for a stage, follow the stage's `[Built-In Shield]` checklist directly—never stall or deliver an empty plan.
3. **Honor Taste & Brand Locks:** If `TASTE LOCK` lists style guides (`DESIGN_TASTE.md`, `STYLE_GUIDE.md`, `BRAND.md`), read them before making visual, typography, color, or editing choices.
4. **Strict Stage-by-Stage Relay (Zero "Skill Soup"):**
   - Never read 8 `SKILL.md` files simultaneously.
   - Load **only** the active stage's `SKILL.md` path(s), produce its `> Out:` handoff artifact, then move to the next stage.
   - If the user said `"stop after Plan"` (or another stage), pause cleanly right after that stage for review.
5. **Proactive Level-Up & Final QA:** Offer the 1–2 `LEVEL-UP UPGRADES` naturally, and always run the final Security & QA verification stage before declaring work done.

## 3. Built-In Skill-Forge & Eval Commands

- **Forge a new reusable skill (instantly indexed across all agents):**
  ```bash
  python "<THIS_SKILL_DIR>/scripts/run_auto_skill.py" forge create <skill-name> --summary "<when to use>" --domain <domain>
  ```
- **Validate any `SKILL.md` against the official Agent Skills spec + live confusability check:**
  ```bash
  python "<THIS_SKILL_DIR>/scripts/run_auto_skill.py" forge validate <path-or-slug>
  ```
- **Run setup check, duplicate/silo doctor, market gaps, or local Eval Flywheel:**
  ```bash
  python "<THIS_SKILL_DIR>/scripts/run_auto_skill.py" setup-check
  python "<THIS_SKILL_DIR>/scripts/run_auto_skill.py" doctor
  python "<THIS_SKILL_DIR>/scripts/run_auto_skill.py" gaps "<goal>"
  python "<THIS_SKILL_DIR>/scripts/run_auto_skill.py" eval
  ```
