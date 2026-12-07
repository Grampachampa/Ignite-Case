"""Claim-year rules for the simplified exercise."""

from datetime import date
from typing import Literal

ClaimYearStatus = Literal["ok", "past", "future", "out_of_window", "missing"]


def claim_year_window(today: date | None = None) -> tuple[int, int]:
    """Return the window of claimable years: four years back up to the current year, inclusive.

    Args:
        today: Reference date. Defaults to today.

    Returns:
        ``(first, current)``, e.g. ``(2022, 2026)``.
    """
    current = (today or date.today()).year
    return current - 4, current


def check_claim_year(year: int | None, today: date | None = None) -> tuple[ClaimYearStatus, str | None]:
    """Classify a claim year and provide the relevant review message.

    Args:
        year: Year of the R&D costs, or None if omitted.
        today: Reference date. Defaults to the server's current date.

    Returns:
        The status and an optional message. Only an expired year blocks drafting.
    """
    first, current = claim_year_window(today)
    if year is None:
        return "missing", f"No claim year given. Current window: {first}–{current}."
    if year < first:
        return "out_of_window", f"{year} is outside the {first}–{current} claim window."
    if year > current:
        return "future", f"{year} is a future claim year. These figures are for planning."
    if year < current:
        return "past", f"Retroactive claim for {year}. Verify the limits and rates for that year."
    return "ok", None
