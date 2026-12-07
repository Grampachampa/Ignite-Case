import pytest

from fzulg import service
from fzulg.llm.fake_client import SAMPLE_EXTRACTION
from fzulg.models import ExtractedFloat, ExtractedInt, ExtractedStr, LLMExtraction, Source

from .conftest import make_profile


def _extraction(**overrides) -> LLMExtraction:
    data = SAMPLE_EXTRACTION.model_copy(deep=True)
    for k, v in overrides.items():
        setattr(data, k, v)
    return data


def test_merge_from_blank_sets_provenance():
    res = service.merge_extraction(None, SAMPLE_EXTRACTION, estimating=False)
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
    res = service.merge_extraction(known, SAMPLE_EXTRACTION, estimating=False)
    assert res.profile.company_name.value == "Client-entered name"
    assert res.profile.company_name.source == Source.user
    assert res.profile.employees.value == 12
    assert "company_name" not in res.filled_fields
    assert "personnel_costs_eur" in res.filled_fields


def test_merge_drops_invalid_values():
    bad = _extraction(
        employees=ExtractedInt(value=-5, estimate_note=None),
        project_time_share_pct=ExtractedFloat(value=150, estimate_note=None),
        company_activity=ExtractedStr(value="   ", estimate_note=None),
    )
    res = service.merge_extraction(None, bad, estimating=False)
    assert res.profile.employees.missing
    assert res.profile.project_time_share_pct.missing
    assert res.profile.company_activity.missing


def test_estimate_never_invents_description_or_name(fake_llm):
    profile = make_profile(employees=10)
    res = service.estimate(fake_llm, profile)
    p = res.profile
    assert p.project_description.missing
    assert p.company_name.missing
    assert p.personnel_costs_eur.source == Source.estimated
    assert p.personnel_costs_eur.estimate_note
    assert p.employees.value == 10 and p.employees.source == Source.user


def test_estimate_guard_applies_even_if_model_returns_description():
    sneaky = _extraction(project_description=ExtractedStr(value="Invented", estimate_note="made up"))
    res = service.merge_extraction(make_profile(), sneaky, estimating=True)
    assert res.profile.project_description.missing


def test_estimate_without_note_gets_default_note():
    res = service.merge_extraction(make_profile(), _extraction(employees=ExtractedInt(value=5, estimate_note=None)), estimating=True)
    assert res.profile.employees.source == Source.estimated
    assert res.profile.employees.estimate_note


def test_draft_blocked_without_description(fake_llm):
    with pytest.raises(service.DraftBlockedError):
        service.generate_draft(fake_llm, make_profile(company_name="X"), "en")
    assert fake_llm.calls == []


def test_draft_assembly(fake_llm, full_profile):
    full_profile.claim_year = "past"
    full_profile.project_headcount.value = 100
    draft = service.generate_draft(fake_llm, full_profile, "de")
    assert draft.language == "de"
    assert fake_llm.calls[-1][1]["language"] == "de"
    assert draft.eligibility.verdict == "eligible"
    assert draft.calculation.sme_status == "sme"
    texts = [n.text for n in draft.notes]
    assert any("previous four years" in t for t in texts)
    assert any("exceeds" in t for t in texts)
    assert any(n.origin == "llm" for n in draft.notes)


def test_draft_notes_list_missing_and_estimated(fake_llm):
    profile = make_profile(project_description="Something technical")
    profile = service.estimate(fake_llm, profile).profile
    draft = service.generate_draft(fake_llm, profile, "en")
    texts = " ".join(n.text for n in draft.notes)
    assert "Missing value: Company name" in texts
    assert "AI estimate" in texts
    assert draft.eligibility.verdict == "unsure"  # registered_in_germany unknown


WEBSITE_REDESIGN = (
    "We are redesigning our customer website: a new responsive layout built with React and a headless CMS, "
    "updated branding, faster page loads and an improved checkout flow based on user interviews."
)


def test_routine_project_produces_assessment_memo(full_profile):
    from fzulg.llm import FakeLLM

    llm = FakeLLM()
    full_profile.project_description.value = WEBSITE_REDESIGN
    draft = service.generate_draft(llm, full_profile, "en")
    assert draft.kind == "assessment"
    assert draft.eligibility.verdict == "not_eligible"
    assert draft.assessment.why_not_rd
    # no claim content and no (illustrative) cost figures
    assert draft.calculation is None
    assert draft.rd_activities is None and draft.technical_uncertainty is None
    assert not any("counted as 0" in n.text or "Eligible costs" in n.text for n in draft.notes)
    # the screening runs before (and instead of) the claim draft
    assert [c[0] for c in llm.calls] == ["assess", "generate_memo"]
    # the description itself is preserved untouched
    assert draft.profile.project_description.value == WEBSITE_REDESIGN


def test_not_registered_in_germany_produces_memo(fake_llm, full_profile):
    full_profile.registered_in_germany.value = False
    draft = service.generate_draft(fake_llm, full_profile, "en")
    assert draft.kind == "assessment"
    assert "not registered in Germany" in fake_llm.calls[-1][1]["reasons"][0]


def test_unsure_produces_claim_with_warning(full_profile):
    from fzulg.llm import FakeLLM

    llm = FakeLLM(genuine_rd="unsure")
    draft = service.generate_draft(llm, full_profile, "en")
    assert draft.kind == "claim"
    assert draft.eligibility.verdict == "unsure"
    assert draft.notes[0].text.startswith("R&D character uncertain")
    assert llm.calls[-1][1]["assessment"].genuine_rd == "unsure"


def test_zero_activities_allowed_and_flagged(fake_llm, full_profile):
    original = fake_llm.generate_draft

    def no_activities(*a, **k):
        out = original(*a, **k)
        out.rd_activities.items = []
        return out

    fake_llm.generate_draft = no_activities
    draft = service.generate_draft(fake_llm, full_profile, "en")
    assert draft.kind == "claim" and draft.rd_activities.items == []
    assert any("No qualifying R&D activities" in n.text for n in draft.notes)


def test_refresh_calculation_ignores_client_figures(fake_llm, full_profile):
    draft = service.generate_draft(fake_llm, full_profile, "en")
    tampered = draft.model_copy(deep=True)
    tampered.calculation.tax_credit = 99_999_999
    assert service.refresh_calculation(tampered).calculation.tax_credit == draft.calculation.tax_credit
