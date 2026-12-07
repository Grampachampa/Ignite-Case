import pytest

from fzulg import intake, service
from fzulg.llm import FakeLLM

from .conftest import CURRENT_YEAR, make_profile


def test_draft_blocked_without_description(fake_llm):
    with pytest.raises(service.DraftBlockedError):
        service.generate_draft(fake_llm, make_profile(company_name="X"), "en")
    assert fake_llm.calls == []


def test_draft_assembly(fake_llm, full_profile):
    full_profile.claim_year.value = CURRENT_YEAR - 2
    full_profile.project_headcount.value = 100
    draft = service.generate_draft(fake_llm, full_profile, "de")
    assert draft.language == "de"
    assert fake_llm.calls[-1][1]["language"] == "de"
    assert draft.eligibility.verdict == "eligible"
    assert draft.calculation.sme_status == "sme"
    texts = [n.text for n in draft.notes]
    assert any("Retroactive claim" in t for t in texts)
    assert any("exceeds" in t for t in texts)
    assert any(n.origin == "llm" for n in draft.notes)


def test_draft_notes_list_missing_and_estimated(fake_llm):
    profile = make_profile(project_description="Something technical")
    profile = intake.estimate(fake_llm, profile).profile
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


def test_out_of_window_claim_year_blocks_draft(fake_llm, full_profile):
    full_profile.claim_year.value = CURRENT_YEAR - 6
    with pytest.raises(service.DraftBlockedError, match=f"{CURRENT_YEAR - 4}–{CURRENT_YEAR} claim window"):
        service.generate_draft(fake_llm, full_profile, "en")
    assert fake_llm.calls == []


def test_future_claim_year_allowed_with_note(fake_llm, full_profile):
    full_profile.claim_year.value = CURRENT_YEAR + 1
    draft = service.generate_draft(fake_llm, full_profile, "en")
    assert draft.calculation.claim_year_status == "future"
    assert any("for planning" in note.text for note in draft.notes)


def test_sme_and_overhead_check_notes(fake_llm, full_profile):
    texts = " ".join(n.text for n in service.generate_draft(fake_llm, full_profile, "en").notes)
    assert "balance sheet" in texts
    assert "allowance for overheads" in texts
