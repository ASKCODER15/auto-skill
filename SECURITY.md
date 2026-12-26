# Security & Data Privacy Policy

Auto Skill is designed from the ground up so **neither you nor anyone installing it can be harmed, tracked, or exposed**.

## 1. Zero-Telemetry & 100% Local Privacy Guarantee

- **100% Offline Execution:** The core Python engine (`engine/*.py`, `auto_skill.py`) makes **zero outbound network requests** (no `urllib`, `requests`, `http.client`, or `socket` calls).
- **Local-Only State:** All indexes (`~/.auto-skill/registry.db`), user settings (`~/.auto-skill/user_config.json`), and eval traces (`~/.auto-skill/eval_traces.jsonl`) stay strictly on your own disk.
- **Zero Personal Data in Repository:** Personal skill vaults and brand/taste guides are stored strictly outside the repository in `~/.auto-skill/user_config.json`.

## 2. Hard Security Invariants (Verified Before Every Release)

| Control | Implementation |
|---|---|
| **Zero Shell Injection** | Zero `shell=True`, `os.system()`, `eval()`, `exec()`, or `pickle` anywhere in the Python codebase. |
| **SQL Injection Prevention** | 100% parameterized `sqlite3` queries (`?` placeholders); FTS5 search expressions are strictly tokenized to `[a-z0-9]{2,}` before matching. |
| **Secret Leak Protection** | Built-in `auto-skill forge validate` scans `SKILL.md` files for API keys (`sk-`, `sk-ant-`, `AIza`, `ghp_`, `AKIA`) and hardcoded personal home paths before sharing. |
| **Non-Destructive Installation** | `install.ps1` and `install.sh` create a `.autoskill.bak` backup before merging `~/.claude/settings.json` hooks, isolate rule blocks inside `<!-- AUTO-SKILL:START --> ... <!-- AUTO-SKILL:END -->` markers, and provide clean 1-command rollback (`-Uninstall` / `--uninstall` / `auto-skill trigger --remove`). |
| **Zero External Dependencies** | 100% Python 3.10+ standard library eliminates supply-chain risk from third-party `pip` or `npm` packages. |
| **Brand & Domain Isolation** | Gated specialist domains (`bio-science`, `robotics`) and brand-locked vault prefixes never leak into unrelated workspaces. |

## 3. Verifying Integrity Yourself

Before running or sharing, anyone can independently verify the repository:

```bash
python tests/test_unit.py
python tests/test_universal_benchmark.py
python auto_skill.py forge validate skill/auto-skill/SKILL.md --no-confusability
python auto_skill.py eval
```

## 4. Reporting a Vulnerability

If you discover a security issue or privacy bug, please open a private GitHub Security Advisory on this repository rather than posting exploit details in a public issue.
