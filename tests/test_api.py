import json

from .conftest import make_profile


def test_health(client):
    assert client.get("/api/health").json()["status"] == "ok"


def test_extract_from_text(client, fake_llm):
    r = client.post("/api/extract", data={"text": "Beispiel Robotik GmbH builds vision systems."})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["profile"]["company_name"]["value"] == "Beispiel Robotik GmbH"
    assert body["profile"]["company_name"]["source"] == "extracted"
    assert "company_name" in body["filled_fields"]
    assert fake_llm.calls[0][1]["text"].startswith("Beispiel")


def test_extract_with_files_and_known_profile(client, fake_llm):
    known = make_profile(company_name="Already Known AG")
    r = client.post(
        "/api/extract",
        data={"profile": known.model_dump_json()},
        files=[
            ("files", ("a.txt", b"some text", "text/plain")),
            ("files", ("b.pdf", b"%PDF-1.4 fake", "application/pdf")),
        ],
    )
    assert r.status_code == 200, r.text
    assert r.json()["profile"]["company_name"]["value"] == "Already Known AG"
    docs = fake_llm.calls[0][1]["documents"]
    assert [d.media_type for d in docs] == ["text/plain", "application/pdf"]


def test_extract_requires_input(client):
    assert client.post("/api/extract", data={}).status_code == 400


def test_extract_rejects_bad_files(client):
    r = client.post("/api/extract", files=[("files", ("x.exe", b"MZ", "application/octet-stream"))])
    assert r.status_code == 415
    r = client.post("/api/extract", files=[("files", ("x.pdf", b"not a pdf", "application/pdf"))])
    assert r.status_code == 400


def test_extract_rejects_bad_profile_json(client):
    r = client.post("/api/extract", data={"text": "x", "profile": "{not json"})
    assert r.status_code == 422


def test_estimate(client):
    r = client.post("/api/estimate", json={"profile": json.loads(make_profile(employees=3).model_dump_json())})
    assert r.status_code == 200
    body = r.json()
    assert body["profile"]["employees"]["value"] == 3
    assert body["profile"]["personnel_costs_eur"]["source"] == "estimated"


def test_calculate(client, full_profile):
    r = client.post("/api/calculate", json={"profile": json.loads(full_profile.model_dump_json())})
    assert r.status_code == 200
    assert r.json()["sme_status"] == "sme"


def test_draft_and_blocked_draft(client, full_profile):
    r = client.post("/api/draft", json={"profile": json.loads(full_profile.model_dump_json()), "language": "en"})
    assert r.status_code == 200, r.text
    assert r.json()["eligibility"]["verdict"] == "eligible"

    r = client.post("/api/draft", json={"profile": json.loads(make_profile().model_dump_json())})
    assert r.status_code == 422
    assert "project description" in r.json()["detail"]


def test_llm_error_maps_to_503(client, fake_llm, full_profile):
    from fzulg.llm import LLMError

    def boom(*a, **k):
        raise LLMError("model unavailable")

    fake_llm.generate_draft = boom
    r = client.post("/api/draft", json={"profile": json.loads(full_profile.model_dump_json())})
    assert r.status_code == 503
    assert r.json()["detail"] == "model unavailable"


def test_export_docx_and_pdf(client, full_profile):
    import pytest

    draft = client.post("/api/draft", json={"profile": json.loads(full_profile.model_dump_json())}).json()
    r = client.post("/api/export/docx", json=draft)
    assert r.status_code == 200
    assert r.content[:2] == b"PK"
    assert ".docx" in r.headers["content-disposition"]
    r = client.post("/api/export/pdf", json=draft)
    if r.status_code == 503:
        pytest.skip("Chromium not installed")
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    assert client.post("/api/export/txt", json=draft).status_code == 422
