from __future__ import annotations

import os

from .base import LLMClient, LLMError, SourceDocument
from .fake_client import FakeLLM


def llm_mode() -> str:
    return os.getenv("LLM_MODE", "anthropic").strip().lower()


def create_llm() -> LLMClient:
    """Build the LLM client selected by ``LLM_MODE`` (``anthropic`` default, ``fake`` for demo/tests)."""
    if llm_mode() == "fake":
        return FakeLLM()
    from .anthropic_client import AnthropicLLM

    return AnthropicLLM()


__all__ = ["LLMClient", "LLMError", "SourceDocument", "FakeLLM", "create_llm", "llm_mode"]
