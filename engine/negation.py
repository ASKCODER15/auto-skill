"""Backwards-compatible re-export shim for `engine.negation` -> `engine.preprocess` & `engine.triage`."""

from __future__ import annotations

from .preprocess import PreprocessedPrompt as NegationResult
from .preprocess import preprocess_prompt, scrub_negations
from .triage import is_read_only_question

__all__ = ["NegationResult", "is_read_only_question", "preprocess_prompt", "scrub_negations"]
