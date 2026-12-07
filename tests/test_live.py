"""Opt-in tests against the real Anthropic API: ``uv run pytest -m live``."""

import pytest
from dotenv import load_dotenv

from fzulg import service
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
    res = service.extract(llm, [], DESCRIPTION, None)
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
    profile = service.extract(llm, [], DESCRIPTION, None).profile
    profile = service.estimate(llm, profile).profile
    for key in profile.estimated_fields():
        assert profile.field(key).estimate_note
    draft = service.generate_draft(llm, profile, "de")
    assert draft.technical_uncertainty.content
    assert draft.rd_activities.items


def test_live_no_invented_description(llm):
    res = service.extract(llm, [], "ACME Ltd is a bakery in Leeds with 12 staff.", None)
    assert res.profile.project_description.missing
    assert res.profile.registered_in_germany.value in (False, None)
    est = service.estimate(llm, make_profile(company_name="ACME Ltd")).profile
    assert est.project_description.missing
    assert est.company_name.source == Source.user
