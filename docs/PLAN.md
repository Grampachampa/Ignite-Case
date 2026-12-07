# FZulG Draft Assistant — Implementation Plan

Locally-run web app that helps a consultant prepare a BSFZ application draft
(German R&D tax credit, *Forschungszulagengesetz* / FZulG) for a client company.

## Pipeline

1. **Input** — the consultant either fills the form manually or uploads a company
   description (PDF / TXT, or pasted text) and lets the LLM fill the form.
2. **Review** — every field shows its provenance (`user` / `extracted` /
   `estimated` / missing). Estimated values carry an `estimate_note` explaining
   what was estimated and how. Missing values are highlighted.
3. **Fill missing** — either upload *another* document (only still-missing fields
   are filled from it) or ask the LLM to estimate the remaining fields from what
   is already known. Already-filled fields are never overwritten.
4. **Calculate** — eligible costs and the tax credit are computed
   deterministically in Python (never by the LLM), live as the form changes.
5. **Draft** — the LLM writes the BSFZ draft sections (structured output).
   Sections are editable in the preview; each carries a confidence score.
6. **Export** — PDF (HTML template printed by headless Chromium via Playwright)
   or DOCX (python-docx).
7. **History** — current form + all generated drafts are kept in browser
   `localStorage`; a history panel lists past drafts to reopen / delete.

## Form fields (`CompanyProfile`)

| key | type | notes |
|---|---|---|
| `company_name` | str | |
| `registered_in_germany` | bool | needed for the eligibility check |
| `company_activity` | str | what the company does |
| `employees` | int ≥ 0 | |
| `annual_revenue_eur` | float ≥ 0 | |
| `project_description` | str | problem, technical uncertainty, novelty |
| `project_headcount` | int ≥ 0 | warning if > employees |
| `project_time_share_pct` | float 0–100 | |
| `personnel_costs_eur` | float ≥ 0 | entered directly (or LLM-extracted/estimated) |
| `contractor_costs_eur` | float ≥ 0 | |
| `depreciation_eur` | float ≥ 0 | assumed: equipment used exclusively for the project |

Each field is a `FieldValue {value, source, estimate_note}`.
Non-field settings: `claim_year` (`current` \| `past` — past = one of the previous
4 years; same rules assumed, note added), `language` (`en` default \| `de`).

**Project description rule:** the LLM may *frame* facts well, but must never
invent a project description. If the sources contain none, it stays null and
draft generation is blocked until the consultant provides one.

## Calculation rules (`calc.py`)

- Eligible costs = personnel + 70 % × contractors + depreciation
- Capped at EUR 12,000,000 per year
- SME ⇔ employees < 250 **and** revenue ≤ EUR 50M → 35 %, otherwise 25 %
- SME status unknown (missing input, not already disqualified) → show both rates
- Missing cost components count as 0 and are flagged in the calc box and notes;
  the calculation is never blocked.

## Eligibility (naive)

`eligible | not_eligible | unsure`, combining:
- `registered_in_germany` (form field; missing → unsure)
- LLM judgement whether the project is genuine R&D vs routine engineering
  (`yes | no | unsure` + reasoning)

Any `no` → not_eligible; all `yes` → eligible; otherwise unsure.

## Draft document

1. Header: company, claim year, generation date, "draft — not tax advice" disclaimer
2. Project title & summary
3. Statement of technical uncertainty
4. Qualifying R&D activities (table: activity, description, maps-to)
5. Estimated eligible costs & indicative tax credit (table with formula)
6. Eligibility assessment
7. Notes for the consultant (system-generated + LLM-generated)

Sections 2–5 carry a confidence score `strong | needs_review | weak` with a reason.
The cost section confidence is computed in code (missing → weak, estimates → needs_review).

## Architecture

- **Backend**: FastAPI, Python 3.13 (system interpreter; see README Windows note), managed with `uv`. Package `src/fzulg/`.
  - `models.py` — Pydantic contracts (shared with the frontend via `/api` JSON)
  - `calc.py` — pure calculation + eligibility combination
  - `llm/` — `LLMClient` protocol, `AnthropicLLM` (`claude-haiku-5-5`,
    `messages.parse` structured outputs), `FakeLLM` (canned, deterministic)
  - `service.py` — merge logic (only fill missing), notes, draft assembly
  - `render/` — Jinja2 HTML → PDF (Playwright), DOCX (python-docx); en/de labels
  - `api.py` — routes; serves the built frontend in production
- **LLM selection**: `LLM_MODE=fake|anthropic` (default anthropic); tests override
  the dependency with `FakeLLM`. Effort: `low` for extraction, `medium` for drafts.
- **Frontend**: React + Vite + TypeScript + Tailwind in `frontend/`.
- **Tests**: pytest. Unit (calc, merge), API (FakeLLM), render smoke tests.
  Live LLM tests are marked `@pytest.mark.live` and skipped unless `-m live`.

## API

| method | path | body | returns |
|---|---|---|---|
| GET | `/api/health` | – | `{status, llm_mode}` |
| POST | `/api/extract` | multipart: `files[]`, `text?`, `profile?` (JSON) | `ExtractResponse` |
| POST | `/api/estimate` | `{profile}` | `ExtractResponse` (estimates missing fields from known ones) |
| POST | `/api/calculate` | `{profile}` | `CostCalculation` |
| POST | `/api/draft` | `{profile, language}` | `Draft` |
| POST | `/api/export/{pdf\|docx}` | `Draft` | file download |

The backend is stateless; drafts (incl. consultant edits) live in the browser and
are sent back in full for export.
