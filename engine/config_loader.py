"""Configuration and user-state loader for Auto Skill (100% stdlib, cross-platform)."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


def get_repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def get_state_dir(custom_state_dir: Path | None = None) -> Path:
    if custom_state_dir is not None:
        custom_state_dir.mkdir(parents=True, exist_ok=True)
        return custom_state_dir
    env_override = os.environ.get("AUTO_SKILL_HOME")
    if env_override:
        p = Path(env_override).expanduser().resolve()
    else:
        p = Path.home() / ".auto-skill"
    p.mkdir(parents=True, exist_ok=True)
    return p


def expand_path(raw: str, base_cwd: Path | None = None) -> Path:
    expanded = os.path.expandvars(os.path.expanduser(raw))
    p = Path(expanded)
    if not p.is_absolute() and base_cwd is not None:
        p = base_cwd / p
    return p


@dataclass
class AppConfig:
    repo_root: Path
    state_dir: Path
    roots_cfg: dict[str, Any]
    taxonomy_cfg: dict[str, Any]
    conflicts_cfg: dict[str, Any]
    profiles_cfg: dict[str, Any]
    playbooks_cfg: dict[str, Any] = field(default_factory=dict)
    user_cfg: dict[str, Any] = field(default_factory=dict)

    @property
    def db_path(self) -> Path:
        return self.state_dir / "registry.db"

    @property
    def env_cache_path(self) -> Path:
        return self.state_dir / "env_cache.json"

    @property
    def user_config_path(self) -> Path:
        return self.state_dir / "user_config.json"

    @property
    def eval_traces_path(self) -> Path:
        return self.state_dir / "eval_traces.jsonl"


DEFAULT_USER_CONFIG: dict[str, Any] = {
    "default_profile": "guide",
    "extra_vault_roots": [],
    "taste_files": [],
    "disabled_skills": [],
    "eval_trace_logging": True,
}


def _read_json(path: Path, fallback: dict[str, Any] | None = None) -> dict[str, Any]:
    if not path.is_file():
        return dict(fallback or {})
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return dict(fallback or {})


def load_config(
    repo_root: Path | None = None,
    state_dir: Path | None = None,
) -> AppConfig:
    root = (repo_root or get_repo_root()).resolve()
    sdir = get_state_dir(state_dir)
    cfg_dir = root / "config"

    user_cfg_path = sdir / "user_config.json"
    user_cfg = dict(DEFAULT_USER_CONFIG)
    if user_cfg_path.is_file():
        user_cfg.update(_read_json(user_cfg_path, DEFAULT_USER_CONFIG))

    return AppConfig(
        repo_root=root,
        state_dir=sdir,
        roots_cfg=_read_json(cfg_dir / "roots.json"),
        taxonomy_cfg=_read_json(cfg_dir / "taxonomy.json"),
        conflicts_cfg=_read_json(cfg_dir / "conflicts.json"),
        profiles_cfg=_read_json(cfg_dir / "profiles.json"),
        playbooks_cfg=_read_json(cfg_dir / "builtin_playbooks.json"),
        user_cfg=user_cfg,
    )


def save_user_config(cfg: AppConfig) -> None:
    cfg.user_config_path.parent.mkdir(parents=True, exist_ok=True)
    cfg.user_config_path.write_text(
        json.dumps(cfg.user_cfg, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
