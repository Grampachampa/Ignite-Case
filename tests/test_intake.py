import io

from pypdf import PdfWriter

from fzulg import intake
from fzulg.llm import SourceDocument
from fzulg.llm.fake_client import SAMPLE_EXTRACTION
from fzulg.models import ExtractedFloat, ExtractedInt, ExtractedStr, LLMExtraction, Source

from .conftest import make_profile


def _extraction(**overrides) -> LLMExtraction:
    data = SAMPLE_EXTRACTION.model_copy(deep=True)
    for k, v in overrides.items():
        setattr(data, k, v)
    return data


def test_merge_from_blank_sets_provenance():
    res = intake.merge_extraction(None, SAMPLE_EXTRACTION, estimating=False)
    p = res.profile
    assert p.company_name.source == Source.extracted
    assert p.company_name.estimate_note is None
    # a conversion note keeps the value 'extracted' (it is stated in the source)
    assert p.annual_revenue_eur.source == Source.extracted
    assert "Converted" in p.annual_revenue_eur.estimate_note
    assert p.estimated_fields() == []
    assert p.contractor_costs_eur.missing
    assert "contractor_costs_eur" not in res.filled_fields
    assert "company_name" in res.filled_fields


def test_merge_never_overwrites_existing_values():
    known = make_profile(company_name="Client-entered name", employees=12)
    res = intake.merge_extraction(known, SAMPLE_EXTRACTION, estimating=False)
    assert res.profile.company_name.value == "Client-entered name"
    assert res.profile.company_name.source == Source.user
    assert res.profile.employees.value == 12
    assert "company_name" not in res.filled_fields
    assert "personnel_costs_eur" in res.filled_fields


def test_merge_drops_invalid_values():
    bad = _extraction(
        employees=ExtractedInt(source_excerpt=None, value=-5, estimate_note=None),
        project_time_share_pct=ExtractedFloat(source_excerpt=None, value=150, estimate_note=None),
        company_activity=ExtractedStr(source_excerpt=None, value="   ", estimate_note=None),
    )
    res = intake.merge_extraction(None, bad, estimating=False)
    assert res.profile.employees.missing
    assert res.profile.project_time_share_pct.missing
    assert res.profile.company_activity.missing


def test_estimate_never_invents_description_or_name(fake_llm):
    profile = make_profile(employees=10)
    res = intake.estimate(fake_llm, profile)
    p = res.profile
    assert p.project_description.missing
    assert p.company_name.missing
    assert p.personnel_costs_eur.source == Source.estimated
    assert p.personnel_costs_eur.estimate_note
    assert p.employees.value == 10 and p.employees.source == Source.user


def test_estimate_guard_applies_even_if_model_returns_description():
    sneaky = _extraction(project_description=ExtractedStr(source_excerpt=None, value="Invented", estimate_note="made up"))
    res = intake.merge_extraction(make_profile(), sneaky, estimating=True)
    assert res.profile.project_description.missing


def test_estimate_without_note_gets_default_note():
    res = intake.merge_extraction(make_profile(), _extraction(employees=ExtractedInt(source_excerpt=None, value=5, estimate_note=None)), estimating=True)
    assert res.profile.employees.source == Source.estimated
    assert res.profile.employees.estimate_note


def test_claim_year_is_never_estimated():
    sneaky = _extraction(claim_year=ExtractedInt(source_excerpt=None, value=2025, estimate_note="guess"))
    res = intake.merge_extraction(make_profile(), sneaky, estimating=True)
    assert res.profile.claim_year.missing


def test_source_excerpt_kept_only_if_it_occurs_in_the_source(fake_llm):
    # FakeLLM quotes "claiming for 2026" for the claim year
    kept = intake.extract(fake_llm, [], "Acme GmbH. We are claiming  for 2026 with this project.", None)
    assert kept.profile.claim_year.source_excerpt == "claiming for 2026"
    changed_case = intake.extract(fake_llm, [], "Acme GmbH. We are Claiming for 2026.", None)
    assert changed_case.profile.claim_year.source_excerpt is None
    dropped = intake.extract(fake_llm, [], "Acme GmbH, claim year twenty-six.", None)
    assert dropped.profile.claim_year.value == 2026
    assert dropped.profile.claim_year.source_excerpt is None


def test_unreadable_pdf_does_not_bypass_excerpt_verification(fake_llm):
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    stream = io.BytesIO()
    writer.write(stream)
    pdf = SourceDocument("scan.pdf", "application/pdf", stream.getvalue())
    txt = SourceDocument("enquiry.txt", "text/plain", b"We are claiming for\n2026.")

    kept = intake.extract(fake_llm, [pdf, txt], None, None)
    assert kept.profile.claim_year.source_excerpt == "claiming for 2026"

    dropped = intake.extract(fake_llm, [pdf], "Acme GmbH", None)
    assert dropped.profile.claim_year.source_excerpt is None


def test_estimates_have_no_source_excerpt(fake_llm):
    res = intake.estimate(fake_llm, make_profile(project_description="x"))
    assert all(res.profile.field(k).source_excerpt is None for k in res.filled_fields)
