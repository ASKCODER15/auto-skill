# Contributing to Auto Skill

Thank you for helping make **Auto Skill** better for beginners, creators, and engineers everywhere!

## Core Engineering Rules
1. **Zero External Dependencies:** Keep the core engine 100% Python 3.10+ standard library + SQLite FTS5.
2. **Zero Idle RAM & 100% Offline:** Never introduce background daemons or outbound network calls in `engine/`.
3. **Speed Budget:** Preserve `<30 ms` warm routing latency.
4. **Backwards Compatibility:** Never break existing CLI flags, hooks, or legacy mode aliases.

## Running Checks Locally
```bash
python -m compileall -q auto_skill.py engine tests skill
python tests/test_unit.py
python tests/test_universal_benchmark.py
python auto_skill.py forge validate skill/auto-skill/SKILL.md --no-confusability
python auto_skill.py eval
```

## Submitting a Pull Request
1. Fork `ASKCODER15/auto-skill` and create a clear feature branch.
2. Add or update unit tests in `tests/test_unit.py` for any new behavior.
3. Ensure all checks pass before opening your PR.
