from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from ..models import CompanyProfile, CostCalculation, Language, LLMDraftOutput, LLMExtraction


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

    def generate_draft(
        self,
        profile: CompanyProfile,
        calculation: CostCalculation,
        language: Language,
    ) -> LLMDraftOutput:
        """Write the BSFZ draft sections."""
        ...
