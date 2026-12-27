"""Backwards-compatible re-export shim for `engine.db` -> `engine.registry`."""

from __future__ import annotations

from .registry import SCHEMA_VERSION, SYNC_COOLDOWN_SEC, SkillRegistryDB, SyncStats

__all__ = ["SCHEMA_VERSION", "SYNC_COOLDOWN_SEC", "SkillRegistryDB", "SyncStats"]
