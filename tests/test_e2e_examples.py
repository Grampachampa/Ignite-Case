"""End-to-end runs of the example enquiries through the HTTP API with the real model.

Opt-in (costs a few cents): ``uv run pytest -m live tests/test_e2e_examples.py``

Why these cases:
- vibration_sensors.txt: the challenge's sample enquiry. Every input is stated, so the whole chain must be
  exact: extraction with verbatim evidence, the deterministic figures (EUR 335,000 eligible, SME 35%,
  EUR 117,250 credit), a claim draft, and all four exports.
- website_redesign.txt: routine work (a framework migration whose only "uncertainty" is management
  approval). The description must be kept, and the outcome must be an assessment memo, not a claim.
- PARTIAL_ENQUIRY: a real R&D project with no figures and no claim year. Shows the gaps are flagged,
  estimates are marked and kept out of the headline credit, and a draft is still produced.
"""

from datetime import date
from pathlib import Path

import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient

from fzulg import calc, claim_year
from fzulg.api import app, get_llm

pytestmark = pytest.mark.live

EXAMPLES = Path(__file__).parent / "example_inputs"

PARTIAL_ENQUIRY = """
Kleinwerk Präzision GmbH (Leipzig) builds micro-milling machines for medical implants.
We want to find out whether a self-learning controller can compensate the thermal drift of the spindle
during multi-hour runs. Nobody has shown this for spindles below 5 mm; we are building a test bench
to compare a physics-based model with a learned one. Three of our engineers work on it.
"""


@pytest.fixture(scope="module")
def client():
    load_dotenv()
    from fzulg.llm.anthropic_client import AnthropicLLM

    llm = AnthropicLLM()
    app.dependency_overrides[get_llm] = lambda: llm

    class BriefDate(date):
        @classmethod
        def today(cls):
            return cls(2026, 12, 7)

    try:
        # Keep the brief's 2026 enquiry claimable when the suite runs in later years.
        with pytest.MonkeyPatch.context() as patch, TestClient(app) as client:
            patch.setattr(calc, "date", BriefDate)
            patch.setattr(claim_year, "date", BriefDate)
            yield client
    finally:
        app.dependency_overrides.pop(get_llm)


def _upload(client, name: str) -> dict:
    path = EXAMPLES / name
    r = client.post("/api/extract", files=[("files", (path.name, path.read_bytes(), "text/plain"))])
    assert r.status_code == 200, r.text
    return r.json()


def _value(profile: dict, key: str):
    return profile[key]["value"]


def _export_all(client, draft: dict) -> None:
    for fmt, magic in (("pdf", b"%PDF"), ("docx", b"PK")):
        for mode in ("review", "clean"):
            r = client.post(f"/api/export/{fmt}?mode={mode}", json=draft)
            assert r.status_code == 200, (fmt, mode, r.text[:200])
            assert r.content.startswith(magic)
            assert f"_{mode}.{fmt}" in r.headers["content-disposition"]


def test_sample_enquiry_end_to_end(client):
    profile = _upload(client, "vibration_sensors.txt")["profile"]
    source = " ".join((EXAMPLES / "vibration_sensors.txt").read_text(encoding="utf-8").split())

    expected = {
        "employees": 85,
        "annual_revenue_eur": 14_000_000,
        "project_headcount": 4,
        "project_time_share_pct": 60,
        "personnel_costs_eur": 280_000,
        "contractor_costs_eur": 50_000,
        "depreciation_eur": 20_000,
        "claim_year": 2026,
    }
    for key, value in expected.items():
        assert _value(profile, key) == pytest.approx(value), key
        assert profile[key]["source"] == "extracted", key
    assert "Musterfeld" in _value(profile, "company_name")
    assert _value(profile, "registered_in_germany") is True  # GmbH in Augsburg
    assert "pump" in _value(profile, "project_description").lower()
    excerpts = {key: field["source_excerpt"] for key, field in profile.items() if field["source_excerpt"]}
    assert excerpts.keys() & {"personnel_costs_eur", "contractor_costs_eur", "depreciation_eur"}
    assert all(" ".join(excerpt.split()) in source for excerpt in excerpts.values())

    r = client.post("/api/calculate", json={"profile": profile})
    assert r.status_code == 200, r.text
    calc = r.json()
    assert calc["eligible_costs"] == pytest.approx(335_000)
    assert calc["sme_status"] == "sme"
    assert calc["tax_credit"] == pytest.approx(117_250)
    assert calc["estimated_inputs"] == [] and calc["scenario"] is None
    assert calc["claim_year_status"] == "ok"

    r = client.post("/api/draft", json={"profile": profile, "language": "en"})
    assert r.status_code == 200, r.text
    draft = r.json()
    assert draft["kind"] == "claim"
    assert draft["eligibility"]["verdict"] == "eligible"
    activities = draft["rd_activities"]["items"]
    assert activities and all(item["maps_to"].strip() for item in activities)
    uncertainty = draft["technical_uncertainty"]["content"].lower()
    assert all(term in uncertainty for term in ("bearing", "pump", "noise"))
    assert "impulse-like" not in uncertainty and "broadband" not in uncertainty, uncertainty
    assert draft["calculation"]["tax_credit"] == pytest.approx(117_250)
    _export_all(client, draft)


def test_routine_enquiry_end_to_end(client):
    profile = _upload(client, "website_redesign.txt")["profile"]
    description = _value(profile, "project_description")
    assert description and "react" in description.lower()  # kept, not discarded as "not R&D"
    assert _value(profile, "claim_year") == 2026

    r = client.post("/api/draft", json={"profile": profile, "language": "en"})
    assert r.status_code == 200, r.text
    draft = r.json()
    assert draft["kind"] == "assessment"
    assert draft["eligibility"]["genuine_rd"] == "no"
    assert draft["calculation"] is None and draft["rd_activities"] is None
    assert draft["assessment"]["why_not_rd"]
    _export_all(client, draft)


def test_partial_enquiry_end_to_end(client):
    r = client.post("/api/extract", data={"text": PARTIAL_ENQUIRY})
    assert r.status_code == 200, r.text
    profile = r.json()["profile"]
    assert _value(profile, "project_headcount") == 3
    for key in ("personnel_costs_eur", "annual_revenue_eur", "claim_year"):
        assert profile[key]["value"] is None, key  # not in the text -> missing, not guessed

    r = client.post("/api/estimate", json={"profile": profile})
    assert r.status_code == 200, r.text
    original = profile
    profile = r.json()["profile"]
    assert all(profile[k] == f for k, f in original.items() if f["value"] is not None)
    estimated = [k for k, f in profile.items() if isinstance(f, dict) and f.get("source") == "estimated"]
    assert estimated, "expected the model to estimate some figures"
    assert all(profile[k]["estimate_note"] for k in estimated)
    assert profile["claim_year"]["value"] is None  # never estimated
    assert profile["project_description"]["source"] == "extracted"

    r = client.post("/api/calculate", json={"profile": profile})
    assert r.status_code == 200, r.text
    calc = r.json()
    assert calc["claim_year_status"] == "missing"
    if "personnel_costs_eur" in estimated:
        assert calc["personnel_costs"] == 0  # unconfirmed estimate is not counted
        assert calc["scenario"]["eligible_costs"] > 0

    r = client.post("/api/draft", json={"profile": profile, "language": "de"})
    assert r.status_code == 200, r.text
    draft = r.json()
    assert draft["kind"] == "claim"
    texts = " ".join(n["text"] for n in draft["notes"])
    assert "No claim year given" in texts
    assert "unconfirmed AI estimate" in texts
    _export_all(client, draft)
