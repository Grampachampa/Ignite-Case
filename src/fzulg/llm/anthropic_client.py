"""``LLMClient`` implementation backed by Claude (Anthropic SDK, structured outputs)."""

from __future__ import annotations

import base64
import logging
from typing import TypeVar

import anthropic
from pydantic import BaseModel

from ..models import (
    CompanyProfile,
    CostCalculation,
    Language,
    LLMAssessmentMemo,
    LLMDraftOutput,
    LLMExtraction,
    LLMRDAssessment,
)
from . import prompts
from .base import LLMError, SourceDocument

log = logging.getLogger(__name__)

DEFAULT_MODEL = "claude-haiku-5-5"
T = TypeVar("T", bound=BaseModel)


def _document_blocks(documents: list[SourceDocument]) -> list[dict]:
    """Turn uploads into message content blocks: PDFs as native document blocks, text inline.

    Args:
        documents: Uploaded files.

    Returns:
        Anthropic content blocks, one per document.
    """
    blocks: list[dict] = []
    for doc in documents:
        if doc.media_type == "application/pdf":
            blocks.append(
                {
                    "type": "document",
                    "source": {
                        "type": "base64",
                        "media_type": "application/pdf",
                        "data": base64.standard_b64encode(doc.data).decode("ascii"),
                    },
                    "title": doc.name,
                }
            )
        else:
            text = doc.data.decode("utf-8", errors="replace")
            blocks.append({"type": "text", "text": f'<document name="{doc.name}">\n{text}\n</document>'})
    return blocks


class AnthropicLLM:
    """LLM client backed by Claude via the official SDK and structured outputs.

    Every task is one ``messages.parse`` call whose ``output_format`` is a Pydantic model, so the
    response is validated before it reaches the rest of the app. See ``LLMClient`` for the task methods.
    """

    def __init__(self, client: anthropic.Anthropic | None = None, model: str = DEFAULT_MODEL) -> None:
        """Create the client.

        Args:
            client: SDK client to use. Defaults to one reading ``ANTHROPIC_API_KEY`` from the environment.
            model: Model ID. Defaults to Claude Haiku 5.5.
        """
        self._client = client or anthropic.Anthropic()
        self._model = model

    def _parse(self, *, system: str, content: list[dict], output: type[T], effort: str, max_tokens: int) -> T:
        """Make one structured-output call and return the parsed model.

        Args:
            system: System prompt for the task.
            content: User message content blocks.
            output: Pydantic model the response must match.
            effort: ``"low"``, ``"medium"`` or ``"high"``.
            max_tokens: Output token limit.

        Returns:
            The validated ``output`` instance.

        Raises:
            LLMError: On API or connection errors, refusals, truncated output or unparseable output.
        """
        try:
            response = self._client.messages.parse(
                model=self._model,
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": content}],
                output_format=output,
                output_config={"effort": effort},
            )
        except anthropic.APIStatusError as e:
            log.exception("Anthropic API error")
            raise LLMError(f"The AI service returned an error ({e.status_code}). Please try again.") from e
        except anthropic.APIConnectionError as e:
            raise LLMError("Could not reach the AI service. Check your network connection.") from e

        if response.stop_reason == "refusal":
            raise LLMError("The AI model declined to process this input.")
        if response.stop_reason == "max_tokens":
            raise LLMError("The AI response was cut off (too long). Try shorter input.")
        if response.parsed_output is None:
            raise LLMError("The AI response could not be parsed.")
        return response.parsed_output

    def extract(
        self, documents: list[SourceDocument], text: str | None, known: CompanyProfile | None
    ) -> LLMExtraction:
        """See ``LLMClient.extract``. Low effort: the task is reading, not reasoning."""
        content = _document_blocks(documents)
        content.append({"type": "text", "text": prompts.extract_user_text(text, known)})
        return self._parse(
            system=prompts.EXTRACT_SYSTEM, content=content, output=LLMExtraction, effort="low", max_tokens=16000
        )

    def estimate(self, profile: CompanyProfile) -> LLMExtraction:
        """See ``LLMClient.estimate``. Low effort."""
        content = [{"type": "text", "text": prompts.estimate_user_text(profile)}]
        return self._parse(
            system=prompts.ESTIMATE_SYSTEM, content=content, output=LLMExtraction, effort="low", max_tokens=16000
        )

    def assess(self, profile: CompanyProfile, language: Language) -> LLMRDAssessment:
        """See ``LLMClient.assess``. Medium effort."""
        content = [{"type": "text", "text": prompts.assess_user_text(profile, language)}]
        return self._parse(
            system=prompts.ASSESS_SYSTEM, content=content, output=LLMRDAssessment, effort="medium", max_tokens=8000
        )

    def generate_draft(
        self,
        profile: CompanyProfile,
        calculation: CostCalculation,
        language: Language,
        assessment: LLMRDAssessment,
    ) -> LLMDraftOutput:
        """See ``LLMClient.generate_draft``. Medium effort."""
        content = [{"type": "text", "text": prompts.draft_user_text(profile, calculation, language, assessment)}]
        return self._parse(
            system=prompts.DRAFT_SYSTEM, content=content, output=LLMDraftOutput, effort="medium", max_tokens=16000
        )

    def generate_memo(self, profile: CompanyProfile, language: Language, reasons: list[str]) -> LLMAssessmentMemo:
        """See ``LLMClient.generate_memo``. Medium effort."""
        content = [{"type": "text", "text": prompts.memo_user_text(profile, language, reasons)}]
        return self._parse(
            system=prompts.MEMO_SYSTEM, content=content, output=LLMAssessmentMemo, effort="medium", max_tokens=8000
        )
