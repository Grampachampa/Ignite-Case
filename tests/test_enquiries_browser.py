"""Exercise the saved enquiry workflow against the built app in Chromium."""

import json
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

from fzulg.api import FRONTEND_DIST

from .conftest import CURRENT_YEAR, make_profile
from .render_samples import sample_draft

APP_URL = "http://localhost"


@pytest.fixture
def page(client):
    if not (FRONTEND_DIST / "index.html").is_file():
        pytest.skip("Build the frontend to run the browser tests")
    with sync_playwright() as playwright:
        if not Path(playwright.chromium.executable_path).exists():
            pytest.skip("Playwright Chromium is not installed")
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.set_default_timeout(10000)

        def serve(route):
            request = route.request
            headers = {k: v for k, v in request.headers.items() if k == "content-type"}
            response = client.request(
                request.method, request.url.removeprefix(APP_URL), headers=headers, content=request.post_data_buffer
            )
            route.fulfill(status=response.status_code, headers=dict(response.headers), body=response.content)

        page.route(f"{APP_URL}/**", serve)
        try:
            yield page
        finally:
            browser.close()


def open_queue(page):
    page.get_by_role("button", name="Enquiries", exact=True).click()
    expect(page.get_by_role("heading", name="Enquiries", exact=True)).to_be_visible()


def enquiry(page, company):
    return page.get_by_role("article").filter(has=page.get_by_role("heading", name=company, exact=True))


def start_manual(page):
    page.get_by_role("button", name="Fill in manually").click()


def test_claim_year_uses_rolling_window(page):
    page.goto(APP_URL)
    start_manual(page)
    page.locator("#field-project_description").fill("Testing whether a learned controller can reduce spindle drift.")
    first_year = CURRENT_YEAR - 4
    expect(page.get_by_text(f"Current claim window: {first_year}–{CURRENT_YEAR}", exact=True)).to_be_visible()
    year = page.get_by_role("textbox", name="Claim year", exact=True)
    year.fill(str(first_year - 1))
    expect(page.get_by_text(f"{first_year - 1} is outside the {first_year}–{CURRENT_YEAR} claim window.", exact=True)).to_have_count(1)
    generate = page.get_by_role("button", name="Generate draft", exact=True)
    expect(generate).to_be_disabled()
    year.fill(str(first_year))
    expect(generate).to_be_enabled()


def test_two_enquiries_and_draft_versions_survive_reload(page):
    page.goto(APP_URL)
    start_manual(page)
    company = page.get_by_role("textbox", name="Company name", exact=True)
    company.fill("Kleinwerk Präzision GmbH")

    page.get_by_role("button", name="New enquiry").click()
    start_manual(page)
    for key, value in {
        "company_name": "Musterfeld Sensorik GmbH",
        "company_activity": "Builds vibration sensors for industrial pumps",
        "employees": "85",
        "annual_revenue_eur": "14000000",
        "project_description": (
            "The team is testing whether early signs of bearing damage can be separated from "
            "pump noise under the computing limits of a battery-powered chip."
        ),
        "project_headcount": "4",
        "project_time_share_pct": "60",
        "personnel_costs_eur": "280000",
        "contractor_costs_eur": "50000",
        "depreciation_eur": "20000",
        "claim_year": str(CURRENT_YEAR),
    }.items():
        page.locator(f"#field-{key}").fill(value)
    page.get_by_role("radiogroup", name="Registered in Germany").get_by_role("radio", name="Yes").click()

    open_queue(page)
    full = enquiry(page, "Musterfeld Sensorik GmbH")
    partial = enquiry(page, "Kleinwerk Präzision GmbH")
    expect(full.get_by_text("Ready to draft", exact=True)).to_be_visible()
    expect(partial.get_by_text("Intake incomplete", exact=True)).to_be_visible()
    full.get_by_role("button", name="Resume intake").click()
    page.get_by_role("button", name="Generate draft", exact=True).click()
    expect(page.get_by_role("button", name="Word", exact=True)).to_be_visible()

    page.get_by_role("button", name="Regenerate", exact=True).click()
    open_queue(page)
    page.reload()
    expect(full.get_by_text("Draft ready for review", exact=True)).to_be_visible()
    expect(partial.get_by_text("Intake incomplete", exact=True)).to_be_visible()
    full.get_by_role("button", name="Draft history").click()
    history = page.get_by_role("dialog", name="Draft history")
    expect(history.get_by_role("button", name="Open", exact=True)).to_have_count(2)
    history.get_by_role("button", name="Open", exact=True).last.click()
    expect(page.get_by_role("button", name="Word", exact=True)).to_be_visible()

    open_queue(page)
    partial.get_by_role("button", name="Resume intake").click()
    expect(company).to_have_value("Kleinwerk Präzision GmbH")
    expect(page.locator("#field-personnel_costs_eur")).to_have_value("")
    page.set_viewport_size({"width": 320, "height": 844})
    open_queue(page)
    full.get_by_role("button", name="Open draft", exact=True).click()
    expect(page.get_by_role("button", name="Word", exact=True)).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")

    page.get_by_role("button", name="Back to inputs").click()
    cost = page.locator("#field-personnel_costs_eur")
    cost.fill("285000")
    open_queue(page)
    expect(full.get_by_text("Ready to draft", exact=True)).to_be_visible()
    full.get_by_role("button", name="Previous draft", exact=True).click()
    page.get_by_role("button", name="Back to inputs").click()
    expect(cost).to_have_value("285,000")

    open_queue(page)
    full.get_by_role("button", name="Delete enquiry", exact=True).click()
    dialog = page.get_by_role("dialog", name="Delete enquiry for Musterfeld Sensorik GmbH?")
    dialog.get_by_role("button", name="Cancel", exact=True).click()
    expect(full).to_be_visible()
    full.get_by_role("button", name="Delete enquiry", exact=True).click()
    dialog.get_by_role("button", name="Delete enquiry", exact=True).click()
    page.reload()
    expect(full).to_have_count(0)
    expect(partial).to_be_visible()


def test_migration_keeps_unrelated_intake_and_saved_draft_separate(page):
    draft = sample_draft().model_dump(mode="json")
    working = {
        "screen": "draft",
        "currentDraftId": draft["id"],
        "language": "en",
        "profile": make_profile(company_name="Unfinished enquiry").model_dump(mode="json"),
    }
    old_draft = {"draft": draft, "edited": True, "updated_at": draft["created_at"]}
    page.add_init_script(f"""
        if (!localStorage.getItem('fzulg.workspace.v2')) {{
            localStorage.setItem('fzulg.working.v1', JSON.stringify({json.dumps(working)}));
            localStorage.setItem('fzulg.drafts.v1', JSON.stringify([{json.dumps(old_draft)}]));
        }}
    """)
    page.goto(APP_URL)
    expect(page.get_by_role("button", name="Word", exact=True)).to_be_visible()
    expect(page.get_by_text(draft["project_title"], exact=True)).to_be_visible()

    open_queue(page)
    page.reload()
    expect(page.get_by_role("article")).to_have_count(2)
    saved = enquiry(page, "Beispiel Robotik GmbH")
    expect(saved.get_by_text("Draft ready for review", exact=True)).to_be_visible()
    enquiry(page, "Unfinished enquiry").get_by_role("button", name="Resume intake").click()
    expect(page.get_by_role("textbox", name="Company name", exact=True)).to_have_value("Unfinished enquiry")
