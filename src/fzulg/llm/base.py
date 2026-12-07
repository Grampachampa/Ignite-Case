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
    """An uploaded file. PDFs are sent to the model natively; text files are decoded."""

    name: str
    media_type: str  # "application/pdf" or "text/plain"
    data: bytes


class LLMError(RuntimeError):
    """Raised when the model call fails or returns no usable structured output."""


class LLMClient(Protocol):
    def extract(
        self,
        documents: list[SourceDocument],
        text: str | None,
        known: CompanyProfile | None,
    ) -> LLMExtraction:
        """Read the sources and return every field (null where unknown)."""
        ...

    def estimate(self, profile: CompanyProfile) -> LLMExtraction:
        """Estimate still-missing fields from what is already known."""
        ...

    def assess(self, profile: CompanyProfile, language: Language) -> LLMRDAssessment:
        """Screen whether the project looks like genuine R&D (decides claim draft vs. assessment memo)."""
        ...

    def generate_draft(
        self,
        profile: CompanyProfile,
        calculation: CostCalculation,
        language: Language,
        assessment: LLMRDAssessment,
    ) -> LLMDraftOutput:
        """Write the BSFZ claim draft sections."""
        ...

    def generate_memo(self, profile: CompanyProfile, language: Language, reasons: list[str]) -> LLMAssessmentMemo:
        """Write the assessment memo for a project that does not support a claim."""
        ...
