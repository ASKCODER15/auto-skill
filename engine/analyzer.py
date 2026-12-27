"""Backwards-compatible re-export shim for `engine.analyzer` -> `engine.triage`."""

from __future__ import annotations

from .triage import IntentAnalysis, analyze_intent, fast_lane0_precheck, is_read_only_question

__all__ = ["IntentAnalysis", "analyze_intent", "fast_lane0_precheck", "is_read_only_question"]
