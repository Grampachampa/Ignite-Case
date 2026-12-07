"""Opt-in tests against the real Anthropic API: ``uv run pytest -m live``."""

import pytest
from dotenv import load_dotenv

from fzulg import intake, service
from fzulg.llm.anthropic_client import AnthropicLLM
from fzulg.models import Source

from .conftest import make_profile

pytestmark = pytest.mark.live

DESCRIPTION = """
Beispiel Robotik GmbH (Munich, Handelsregister HRB 123456) builds machine-vision systems for industrial robots.
We have 48 employees and revenue of €7.5M in 2025. Our R&D project: a self-calibrating vision system for
bin picking of reflective metal parts. Structured-light sensors fail on specular surfaces; it is unclear whether
fusing polarisation imaging with multi-exposure depth can reach sub-millimetre accuracy within 300 ms.
Six engineers work on it, roughly 70% of their time. Personnel costs this year are about €540k.
"""


@pytest.fixture(scope="module")
def llm():
    load_dotenv()
    return AnthropicLLM()


def test_live_extract(llm):
    res = intake.extract(llm, [], DESCRIPTION, None)
    p = res.profile
    assert "Robotik" in p.company_name.value
    assert p.employees.value == 48
    assert p.registered_in_germany.value is True
    assert p.annual_revenue_eur.value == pytest.approx(7_500_000)
    assert p.contractor_costs_eur.missing  # not in the text -> must stay null
    assert p.project_description.value
    # English source -> English values, no stray JSON fragments in strings
    assert " für " not in p.project_description.value
    assert "estimate_note" not in p.company_name.value


def test_live_estimate_and_draft(llm):
    profile = intake.extract(llm, [], DESCRIPTION, None).profile
    profile = intake.estimate(llm, profile).profile
    for key in profile.estimated_fields():
        assert profile.field(key).estimate_note
    draft = service.generate_draft(llm, profile, "de")
    assert draft.technical_uncertainty.content
    assert draft.rd_activities.items


def test_live_no_invented_description(llm):
    res = intake.extract(llm, [], "ACME Ltd is a bakery in Leeds with 12 staff.", None)
    assert res.profile.project_description.missing
    assert res.profile.registered_in_germany.value in (False, None)
    est = intake.estimate(llm, make_profile(company_name="ACME Ltd")).profile
    assert est.project_description.missing
    assert est.company_name.source == Source.user


WEBSITE_TEXT = """
Muster Handel GmbH (Hamburg) sells garden furniture online, 35 employees, €9M revenue.
This year we are redesigning our website: a new responsive layout in React with a headless CMS,
updated branding, faster page loads and a simplified checkout based on customer interviews.
Four people (two developers, a designer, a product owner) work on it about half of their time;
personnel costs are about €160k and we pay an agency €40k for UX research.
"""


def test_live_routine_project_is_kept_and_assessed(llm):
    profile = intake.extract(llm, [], WEBSITE_TEXT, None).profile
    # extraction must not discard a routine project description
    assert profile.project_description.value
    assert "checkout" in profile.project_description.value.lower()
    draft = service.generate_draft(llm, profile, "en")
    assert draft.kind == "assessment"
    assert draft.calculation is None and draft.rd_activities is None
    assert draft.assessment.why_not_rd


def test_live_estimate_notes_are_english(llm):
    from fzulg.llm.fake_client import SAMPLE_PROJECT

    profile = make_profile(
        company_name="Beispiel Robotik GmbH",
        company_activity="Entwickelt Bildverarbeitungssysteme für Industrieroboter.",  # German value on purpose
        employees=48,
        project_description=SAMPLE_PROJECT,
        project_headcount=6,
    )
    est = intake.estimate(llm, profile).profile
    notes = " ".join(est.field(k).estimate_note or "" for k in est.estimated_fields())
    assert notes, "expected at least one estimate"
    for german in (" die ", " und ", " der ", "Schätzung"):
        assert german not in notes, notes
