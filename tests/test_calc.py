import pytest

from fzulg.calc import calculate, combine_eligibility, sme_status
from fzulg.models import FieldValue, Source

from .conftest import make_profile


def test_eligible_costs_and_sme_credit(full_profile):
    c = calculate(full_profile)
    assert c.contractor_eligible == pytest.approx(70_000)
    assert c.eligible_costs == pytest.approx(500_000 + 70_000 + 20_000)
    assert c.sme_status == "sme"
    assert c.rate == 0.35
    assert c.tax_credit == pytest.approx(590_000 * 0.35)
    assert c.missing_inputs == []
    assert c.confidence == "strong"
    assert not c.cap_applied


def test_cap_at_12_million():
    c = calculate(
        make_profile(
            employees=1000,
            annual_revenue_eur=1e9,
            personnel_costs_eur=10_000_000.0,
            contractor_costs_eur=5_000_000.0,
            depreciation_eur=0.0,
        )
    )
    assert c.eligible_before_cap == pytest.approx(13_500_000)
    assert c.cap_applied
    assert c.eligible_costs == 12_000_000
    assert c.sme_status == "not_sme"
    assert c.tax_credit == pytest.approx(3_000_000)


@pytest.mark.parametrize(
    ("employees", "revenue", "expected"),
    [
        (249, 50_000_000, "sme"),  # boundaries: <250 and <=50M
        (250, 1_000_000, "not_sme"),
        (10, 50_000_001, "not_sme"),
        (None, 60_000_000, "not_sme"),  # one known disqualifier decides
        (300, None, "not_sme"),
        (None, 1_000_000, "unknown"),
        (10, None, "unknown"),
        (None, None, "unknown"),
    ],
)
def test_sme_status(employees, revenue, expected):
    assert sme_status(employees, revenue) == expected


def test_missing_values_counted_as_zero_and_flagged():
    c = calculate(make_profile(personnel_costs_eur=100_000.0))
    assert c.eligible_costs == 100_000
    assert set(c.missing_inputs) == {
        "contractor_costs_eur",
        "depreciation_eur",
        "employees",
        "annual_revenue_eur",
    }
    assert c.sme_status == "unknown"
    assert c.rate is None and c.tax_credit is None
    assert c.tax_credit_if_sme == pytest.approx(35_000)
    assert c.tax_credit_if_not_sme == pytest.approx(25_000)
    assert c.confidence == "weak"
    assert any("counted as 0" in w for w in c.warnings)


def test_unconfirmed_cost_estimate_is_excluded_from_headline(full_profile):
    full_profile.personnel_costs_eur = FieldValue(value=400_000.0, source=Source.estimated, estimate_note="guess")
    c = calculate(full_profile)
    assert c.estimated_inputs == ["personnel_costs_eur"]
    assert c.personnel_costs == 0
    assert c.eligible_costs == pytest.approx(70_000 + 20_000)
    assert c.missing_inputs == []  # estimated is not the same as missing
    assert c.confidence == "weak"
    assert c.scenario is not None
    assert c.scenario.eligible_costs == pytest.approx(400_000 + 70_000 + 20_000)
    assert c.scenario.tax_credit == pytest.approx(490_000 * 0.35)
    assert any("Unconfirmed AI estimates" in w for w in c.warnings)


def test_unconfirmed_size_estimate_leaves_sme_status_open(full_profile):
    full_profile.employees = FieldValue(value=40, source=Source.estimated, estimate_note="guess")
    c = calculate(full_profile)
    assert c.sme_status == "unknown"
    assert c.tax_credit is None
    assert c.scenario.sme_status == "sme"
    assert c.scenario.tax_credit == pytest.approx(c.eligible_costs * 0.35)
    assert c.confidence == "needs_review"


def test_confirmed_estimate_counts(full_profile):
    # Confirming an estimate turns it into a consultant value (source=user).
    full_profile.personnel_costs_eur = FieldValue(value=400_000.0, source=Source.user)
    c = calculate(full_profile)
    assert c.scenario is None and c.estimated_inputs == []
    assert c.personnel_costs == 400_000


def test_no_scenario_without_estimates(full_profile):
    assert calculate(full_profile).scenario is None


@pytest.mark.parametrize(
    ("registered", "rd", "verdict"),
    [
        (True, "yes", "eligible"),
        (False, "yes", "not_eligible"),
        (True, "no", "not_eligible"),
        (None, "yes", "unsure"),
        (True, "unsure", "unsure"),
    ],
)
def test_eligibility_combination(registered, rd, verdict):
    e = combine_eligibility(registered, rd, "reason")
    assert e.verdict == verdict
    assert e.reasoning.endswith("reason")


def test_sample_enquiry_figures():
    """Musterfeld Sensorik GmbH (challenge sample): 85 staff, ~EUR 14M revenue -> SME."""
    c = calculate(
        make_profile(
            employees=85,
            annual_revenue_eur=14_000_000.0,
            personnel_costs_eur=280_000.0,
            contractor_costs_eur=50_000.0,
            depreciation_eur=20_000.0,
        )
    )
    assert c.contractor_eligible == pytest.approx(35_000)
    assert c.eligible_costs == pytest.approx(335_000)
    assert c.sme_status == "sme" and c.rate == 0.35
    assert c.tax_credit == pytest.approx(117_250)


@pytest.mark.parametrize(
    ("year", "status"),
    [(None, "missing"), (2019, "out_of_window"), (2021, "out_of_window"), (2022, "past"), (2026, "ok"), (2027, "future")],
)
def test_claim_year_window(year, status):
    from datetime import date

    from fzulg.calc import check_claim_year, claim_year_window

    today = date(2026, 12, 7)
    assert claim_year_window(today) == (2022, 2026)
    got, message = check_claim_year(year, today)
    assert got == status
    assert (message is None) == (status == "ok")


def test_claim_year_reported_in_calculation():
    from datetime import date

    c = calculate(make_profile(claim_year=2018), today=date(2026, 12, 7))
    assert c.claim_year_status == "out_of_window"
    assert (c.claim_year_min, c.claim_year_max) == (2022, 2026)
    assert any("2018" in w for w in c.warnings)
