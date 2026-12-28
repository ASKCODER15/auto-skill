# Scientific & Engineering Research Foundation (`Auto Skill`)

Auto Skill's production architecture translates **seven peer-reviewed / arXiv research breakthroughs** on large-scale tool retrieval, multi-agent Standard Operating Procedures (SOPs), and proactive mixed-initiative AI into a **zero-daemon, `<30 ms`, 100% deterministic local engine** that works across every coding agent (`Antigravity`, `Claude Code`, `Codex`, `OpenCode`, `Cursor`, `Gemini CLI`).

---

## 1. Why Stuffing 700+ Skills Into Prompts Fails (`RAG-MCP` & `ToolLLM`)

- **Papers:**
  - *RAG-MCP: Mitigating Prompt Bloat in LLM Tool Selection via Retrieval-Augmented Generation* — **arXiv:2505.03275** (https://arxiv.org/abs/2505.03275)
  - *ToolLLM: Facilitating Large Language Models to Master 16000+ Real-World APIs* — Qin et al., ICLR 2024, **arXiv:2307.16789** (https://arxiv.org/abs/2307.16789)
- **Empirical Finding:** Dumping dozens or hundreds of tool/skill descriptions into an LLM system prompt triggers *Attention Dilution ("Lost in the Middle")*, inflates prompt token usage by 50–80%+, and causes severe selection confusion across overlapping schemas. Offloading discovery to an external retriever and injecting strictly Top-$K$ ($K \le 3$) definitions dramatically increases selection accuracy.
- **How Auto Skill Uses It:**
  - Externalizes all `SKILL.md` discovery across 7+ agent directories into `~/.auto-skill/registry.db`.
  - Enforces a hard **`MAX_SKILLS_PER_STAGE = 3`** cap (`2` in `lean` mode), keeping injected context at ~300–450 tokens regardless of whether a laptop has 50 or 5,000 installed skills.

---

## 2. Auto-Synchronizing Hash CRUD & Field-Weighted Indexing (`ScaleMCP`)

- **Paper:**
  - *ScaleMCP: Dynamic and Auto-Synchronizing Model Context Protocol Tools for LLM Agents* — Lumer et al., 2025, **arXiv:2505.06416** (https://arxiv.org/abs/2505.06416)
- **Empirical Finding:**
  1. Static registries drift out of sync as users add/edit skills; content-hashed auto-synchronization keeps the index exact without manual rebuilds.
  2. **TDWA (Tool Document Weighted Average):** Treating every word in a skill document equally causes noisy body prose to outrank explicit skill names and trigger intents. Weighting `name` and `synthetic trigger phrases` higher than raw descriptions yields superior precision.
- **How Auto Skill Uses It:**
  - **Incremental `mtime` + `SHA-256` Auto-Sync:** Only modified or new `SKILL.md` files are re-parsed (`<15 ms` warm check).
  - **SQLite FTS5 TDWA Column Weighting:** Native FTS5 `bm25(skills_fts, 10.0, 7.0, 4.0, 2.5, 1.0)` weights `name_tokens (10.0)` > `synthetic_triggers & tags (7.0)` > `description (4.0)` > `headings (2.5)` > `body_excerpt (1.0)` with zero GPU/RAM daemon overhead.

---

## 3. Hierarchical Domain Pruning & Self-Reflection (`AnyTool`)

- **Paper:**
  - *AnyTool: Self-Reflective, Hierarchical Agents for Large-Scale API Calls* — Du et al., ICML 2024, **arXiv:2402.04253** (https://arxiv.org/abs/2402.04253)
- **Empirical Finding:** Flat retrieval across large heterogeneous catalogs suffers from *cross-domain lexical collisions* (e.g., words like `"sequence"`, `"align"`, `"model"`, `"map"`, or `"agent"` matching genomics or robotics tools during a video-editing or web-app task). A **divide-and-conquer hierarchy** (coarse domain classification first -> fine retrieval within active domains) paired with **self-reflective fallback** eliminates cross-domain hallucinations.
- **How Auto Skill Uses It:**
  - **Pass 1 (Domain Gating):** Classifies active user + Project-DNA domains (`video-motion`, `typography`, `sound-audio`, `design-ui`, `engineering`, `security`, `3d-game`, `storytelling`, `qa-ops`, `bio-science`, `robotics`) and suppresses off-domain specialist skills unless explicitly triggered.
  - **Pass 2 (Self-Reflective Relaxation & Gap Fallback):** If a required stage yields zero candidates above confidence threshold $\tau$, the router relaxes lexical constraints via domain synonym expansion; if still unmet, it triggers the **Market Gap Advisor** rather than forcing a bad match.

---

## 4. SOP Assembly Lines & Bounded Role Handoffs (`MetaGPT`)

- **Paper:**
  - *MetaGPT: Meta Programming for A Multi-Agent Collaborative Framework* — Hong et al., ICLR 2024, **arXiv:2308.00352** (https://arxiv.org/abs/2308.00352)
- **Empirical Finding:** Loading multiple instructions simultaneously causes role confusion. Encoding human **Standard Operating Procedures (SOPs)** — where each specialist acts only in its designated stage and passes a structured **Artifact Handoff** to the next specialist — prevents cascading errors.
- **How Auto Skill Uses It:**
  - **Specialist Relay Protocol:** Decomposes multi-disciplinary tasks into ordered SOP stages (`Plan/Story` -> `Design/Typography` -> `Build/Edit` -> `Sound/Polish` -> `Security/QA`).
  - Each stage emits an explicit **Artifact Handoff Contract** (what Stage $N$ produces before Stage $N+1$ loads its `SKILL.md` files).

---

## 5. Environment-Verified Composable Skill Libraries (`Voyager`)

- **Paper:**
  - *Voyager: An Open-Ended Embodied Agent with Large Language Models* — Wang et al., TMLR 2024, **arXiv:2305.16291** (https://arxiv.org/abs/2305.16291)
- **Empirical Finding:** Reusable skills must be verified against live environment affordances and composed modularly.
- **How Auto Skill Uses It:**
  - **`env_probe.py` Readiness Verification:** Probes `PATH` binaries (`ffmpeg`, `ffprobe`, `node`, `python`, `uv`, `git`, `rg`, `blender`, `playwright`, `opencode`, `codex`, `claude`) and MCP server configs + current workspace `Project DNA` (`package.json`, `remotion.config.*`, `*.mp4`, `*.blend`, `pyproject.toml`, `pubspec.yaml`, `wrangler.*`) before scoring skills.

---

## 6. Proactive Mixed-Initiative Assistance & Non-Expert Intent Expansion (`Proactive Agent` & `PPP`)

- **Papers:**
  - *Proactive Agent: Shifting LLM Agents from Reactive Responses to Active Assistance* — Lu et al., 2024, **arXiv:2410.12361** (https://arxiv.org/abs/2410.12361)
  - *Training Proactive and Personalized LLM Agents (PPP Framework)* — Sun et al., 2025, **arXiv:2511.02208** (https://arxiv.org/abs/2511.02208)
- **Empirical Finding:**
  1. **Intervention Calibration:** Proactive agents hurt UX if they interrupt trivial interactions (high false-alarm rate). They need a strict **Triage Gate** to stay silent when intervention adds no value.
  2. **Implicit Requirement Recovery:** Non-expert users omit critical engineering and creative dimensions (security, mobile responsiveness, accessibility, story hooks, audio loudness, final QA).
  3. **Mixed-Initiative + Personalization:** Separating required work from optional proactive suggestions — while adapting to user taste and historical feedback — maximizes both productivity and user trust.
- **How Auto Skill Uses It:**
  - **Triage Gate (`analyzer.py`):** Zero-token silence on greetings, quick factual questions, git status checks, or single-line typo fixes.
  - **Beginner Shield (Implicit Requirement Templates):** Automatically expands underspecified prompts from non-coders/creators to include hidden craft & safety gates (`Security`, `UI/UX`, `Typography`, `Storytelling`, `Sound/-14 LUFS`, `QA`).
  - **2-Lane Mixed-Initiative Output:** Separates **Core Specialist Relay** (essential steps) from **1–2 Hype / Surprise Level-Up Upgrades** (proactive creative options) + injects personal taste memory (`DESIGN_TASTE.md`) + updates ranking via **Laplace-smoothed UCB Bandit Feedback** (`auto-skill feedback`).

---

## 7. v3.1 Self-Evolving Skill OS Upgrades (2026 Research)

- **AutoSkill (`arXiv:2603.01145`, Mar 2026)** — *Experience-Driven Lifelong Learning via Skill Self-Evolution* -> Implemented in `engine/distill.py` (`auto-skill learn` / `auto-skill distill`, storing lessons in `~/.auto-skill/lessons.jsonl` and proposing human-approved rule updates).
- **CoEvoSkills / EvoSkill (`arXiv:2604.01687`, COLM 2026)** — *Co-Evolutionary Verification* -> `distill.py` generates paired surrogate pass/fail checklists alongside every proposed skill rule update.
- **SkillOS (`arXiv:2605.06614`, May 2026) & Skillsvote (`arXiv:2605.18401`, May 2026)** — *Skill Lifecycle Governance* -> Implemented in `engine/lifecycle.py` (`auto-skill audit`) to flag near-duplicate pairs, oversized `>500`-line `SKILL.md` files (Anthropic Progressive Disclosure spec), and weak trigger descriptions.
- **SkillDAG (`arXiv:2606.03056`, Jun 2026) & SkillsBench (`arXiv:2602.12670`, Feb 2026)** — Typed input/output skill chaining roadmap & with-skill vs. without-skill quality benchmarking.
- **Hybrid Meaning-Search (`engine/semantic.py`, `auto-skill search`)** — Zero-daemon concept-expanded lexical + char n-gram cosine similarity out-of-the-box, with automatic optional upgrade to local ONNX neural embeddings (`fastembed`, `BAAI/bge-small-en-v1.5`) when installed.
