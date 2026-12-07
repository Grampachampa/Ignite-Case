"""The interface every LLM client implements, plus the shared input and error types."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from ..models import (
    CompanyProfile,
    CostCalculation,
    Language,
    LLMAssessmentMemo,
    LLMDraftOutput,
    LLMExtraction,
    LLMRDAssessment,
)


@dataclass(frozen=True)
class SourceDocument:
    """An uploaded file. PDFs are sent to the model natively; text files are decoded.

    Attributes:
        name: Original filename, shown to the model as the document title.
        media_type: ``"application/pdf"`` or ``"text/plain"``.
        data: Raw file bytes (text is decoded as UTF-8).
    """

    name: str
    media_type: str  # "application/pdf" or "text/plain"
    data: bytes


class LLMError(RuntimeError):
    """Raised when the model call fails or returns no usable structured output."""


class LLMClient(Protocol):
    """The five model tasks. Implemented by ``AnthropicLLM`` and by ``FakeLLM`` for tests and demos.

    Implementations raise ``LLMError`` when a call fails or returns no usable output.
    """

    def extract(
        self,
        documents: list[SourceDocument],
        text: str | None,
        known: CompanyProfile | None,
    ) -> LLMExtraction:
        """Read the sources and return every field (null where the sources don't state it).

        Args:
            documents: Uploaded PDF or text files.
            text: Pasted text, or None.
            known: Fields the consultant already has; the model focuses on the missing ones. None for
                a new enquiry.

        Returns:
            One value per field, each with an optional verbatim quote and conversion note.
        """
        ...

    def estimate(self, profile: CompanyProfile) -> LLMExtraction:
        """Estimate still-missing fields from what is already known.

        Args:
            profile: Current intake; only its missing fields are estimated.

        Returns:
            One value per field; each estimate carries a note explaining how it was derived.
        """
        ...

    def assess(self, profile: CompanyProfile, language: Language) -> LLMRDAssessment:
        """Screen whether the project looks like genuine R&D (decides claim draft vs. assessment memo).

        Args:
            profile: Intake with at least a project description.
            language: Language of the reasoning (``"en"`` or ``"de"``).

        Returns:
            A yes/no/unsure verdict with a short reasoning.
        """
        ...

    def generate_draft(
        self,
        profile: CompanyProfile,
        calculation: CostCalculation,
        language: Language,
        assessment: LLMRDAssessment,
    ) -> LLMDraftOutput:
        """Write the BSFZ claim draft sections.

        Args:
            profile: Intake including provenance and verified quotes.
            calculation: Computed figures; passed as context only, the model never restates amounts.
            language: Output language (``"en"`` or ``"de"``).
            assessment: Screening result; ``"unsure"`` makes the draft more cautious.

        Returns:
            Title, summary, technical uncertainty, work packages and questions for the client.
        """
        ...

    def generate_memo(self, profile: CompanyProfile, language: Language, reasons: list[str]) -> LLMAssessmentMemo:
        """Write the assessment memo for a project that does not support a claim.

        Args:
            profile: Intake used for the screening.
            language: Output language (``"en"`` or ``"de"``).
            reasons: Why the screening concluded there is no claim (eligibility reasoning).

        Returns:
            Title, neutral summary, why it is not R&D, what could change that, and notes.
        """
        ...
