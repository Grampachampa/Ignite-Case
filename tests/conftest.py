from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient

from fzulg.api import app, get_llm
from fzulg.llm import FakeLLM
from fzulg.llm.fake_client import SAMPLE_PROJECT
from fzulg.models import CompanyProfile, FieldValue, Source

CURRENT_YEAR = date.today().year


@pytest.fixture(autouse=True)
def _auth_off(monkeypatch: pytest.MonkeyPatch) -> None:
    """Run tests without sign-in, even if a developer's .env turns it on (tests that need it set it)."""
    monkeypatch.delenv("FZULG_REQUIRE_AUTH", raising=False)
    monkeypatch.delenv("K_SERVICE", raising=False)


@pytest.fixture
def fake_llm() -> FakeLLM:
    return FakeLLM()


@pytest.fixture
def client(fake_llm: FakeLLM):
    """API client with the LLM dependency replaced by the deterministic FakeLLM."""
    app.dependency_overrides[get_llm] = lambda: fake_llm
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def make_profile(**values) -> CompanyProfile:
    """Build a profile; plain values become user-entered fields, FieldValue instances are used as-is."""
    fields = {}
    for key, v in values.items():
        fields[key] = v if isinstance(v, FieldValue) else FieldValue(value=v, source=Source.user)
    return CompanyProfile(**fields)


@pytest.fixture
def full_profile() -> CompanyProfile:
    return make_profile(
        company_name="Beispiel Robotik GmbH",
        registered_in_germany=True,
        company_activity="Machine vision for robots",
        employees=48,
        annual_revenue_eur=7_500_000.0,
        project_description=SAMPLE_PROJECT,
        project_headcount=6,
        project_time_share_pct=70.0,
        personnel_costs_eur=500_000.0,
        contractor_costs_eur=100_000.0,
        depreciation_eur=20_000.0,
        claim_year=CURRENT_YEAR,
    )
