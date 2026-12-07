"""Server-side input boundary: profiles with invalid values are rejected everywhere."""

import pytest
from pydantic import ValidationError

from fzulg.models import CompanyProfile


def _profile(key, value):
    return {key: {"value": value, "source": "user", "estimate_note": None}}


@pytest.mark.parametrize(
    ("key", "value", "message"),
    [
        ("personnel_costs_eur", -1, "must not be negative"),
        ("employees", -3, "must not be negative"),
        ("employees", 4.5, "whole number"),
        ("project_time_share_pct", 120, "between 0 and 100"),
        ("annual_revenue_eur", "a lot", "must be a number"),
        ("contractor_costs_eur", True, "must be a number"),
        ("registered_in_germany", "yes", "true or false"),
        ("company_name", 42, "must be text"),
        ("depreciation_eur", float("inf"), "must be a number"),
    ],
)
def test_invalid_values_rejected(key, value, message):
    with pytest.raises(ValidationError, match=message):
        CompanyProfile.model_validate(_profile(key, value))


def test_valid_values_are_normalised():
    p = CompanyProfile.model_validate(
        {**_profile("employees", 12.0), **_profile("personnel_costs_eur", 5), **_profile("project_time_share_pct", 0)}
    )
    assert p.employees.value == 12 and isinstance(p.employees.value, int)
    assert p.personnel_costs_eur.value == 5.0 and isinstance(p.personnel_costs_eur.value, float)
    assert p.project_time_share_pct.value == 0


def test_api_rejects_negative_cost(client):
    r = client.post("/api/calculate", json={"profile": _profile("personnel_costs_eur", -100_000)})
    assert r.status_code == 422
    assert "must not be negative" in r.text


@pytest.mark.parametrize("path", ["/api/estimate", "/api/draft"])
def test_other_endpoints_validate_too(client, path):
    r = client.post(path, json={"profile": _profile("project_time_share_pct", 150)})
    assert r.status_code == 422


def test_extract_validates_profile_form_field(client):
    import json

    r = client.post("/api/extract", data={"text": "x", "profile": json.dumps(_profile("employees", -1))})
    assert r.status_code == 422


@pytest.mark.parametrize("year", [26, 10000, 2025.5, "unknown"])
def test_claim_year_must_be_a_year(year):
    with pytest.raises(ValidationError):
        CompanyProfile.model_validate(_profile("claim_year", year))


def test_legacy_claim_year_strings_are_upgraded():
    from datetime import date

    assert CompanyProfile.model_validate({"claim_year": "current"}).claim_year.value == date.today().year
    assert CompanyProfile.model_validate({"claim_year": "past"}).claim_year.missing


def test_api_blocks_draft_for_unclaimable_year(client):
    r = client.post("/api/draft", json={"profile": {**_profile("project_description", "Some project"), **_profile("claim_year", 2015)}})
    assert r.status_code == 422
    assert "2015" in r.json()["detail"]
