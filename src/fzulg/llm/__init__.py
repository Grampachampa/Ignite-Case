"""LLM layer: the client interface, the Claude implementation, the fake and the prompts."""

from __future__ import annotations

import os

from .base import LLMClient, LLMError, SourceDocument
from .fake_client import FakeLLM


def llm_mode() -> str:
    """Return the configured LLM mode.

    Returns:
        ``LLM_MODE`` lower-cased: ``"anthropic"`` (default) or ``"fake"``.
    """
    return os.getenv("LLM_MODE", "anthropic").strip().lower()


def create_llm() -> LLMClient:
    """Build the LLM client selected by ``LLM_MODE``.

    Returns:
        ``FakeLLM`` when ``LLM_MODE=fake``, otherwise ``AnthropicLLM`` (needs ``ANTHROPIC_API_KEY``).
    """
    if llm_mode() == "fake":
        return FakeLLM()
    from .anthropic_client import AnthropicLLM

    return AnthropicLLM()


__all__ = ["LLMClient", "LLMError", "SourceDocument", "FakeLLM", "create_llm", "llm_mode"]
