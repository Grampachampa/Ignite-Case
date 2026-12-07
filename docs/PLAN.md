# FZulG Draft Assistant — Implementation Plan

Locally-run web app that helps a consultant prepare a BSFZ application draft
(German R&D tax credit, *Forschungszulagengesetz* / FZulG) for a client company.

## Pipeline

1. **Input** — the consultant either fills the form manually or uploads a company
   description (PDF / TXT, or pasted text) and lets the LLM fill the form.
2. **Review** — every field shows its provenance (`user` / `extracted` /
   `estimated` / missing). Extracted values are stated in a source (a note may
   document a unit/currency conversion). Estimated values carry an `estimate_note`
   explaining what was estimated and how, and must be **confirmed** by the
   consultant (confirming makes them `user` values). Missing values are highlighted.
3. **Fill missing** — either upload *another* document (only still-missing fields
   are filled from it) or ask the LLM to estimate the remaining fields from what
   is already known. Already-filled fields are never overwritten.
4. **Calculate** — eligible costs and the tax credit are computed
   deterministically in Python (never by the LLM), live as the form changes.
5. **Screen, then draft** — the LLM first judges whether the project is genuine R&D
   (`yes | no | unsure`). Not eligible (routine work, or not registered in Germany)
   → an **assessment memo** explaining why, with no activities and no cost figures.
   Eligible or unsure → a **claim draft** (unsure gets an "R&D character uncertain"
   warning). Screening first avoids the model arguing for R&D it has just written up.
   Sections are editable in the preview; scored sections carry a confidence score.
6. **Export** — PDF (HTML template printed by headless Chromium via Playwright)
   or DOCX (python-docx), as a *review copy* (margin notes, eligibility, consultant
   notes, input appendix) or a *clean copy* (content only). Cost figures are
   recomputed server-side from the draft's inputs on export. See DOCUMENT_DESIGN.md.
7. **Enquiries** — the browser stores each intake with its own draft versions in `localStorage`.
   The queue shows intake progress and opens the current form or latest draft. The enquiry’s
   history can reopen an earlier draft or restore its inputs.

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
| `claim_year` | int year | current year through four years back. Entered or extracted from a source |

Each field is a `FieldValue {value, source, estimate_note, source_excerpt}`. The optional excerpt
quotes a single readable source. The API checks types and ranges on every endpoint and returns
HTTP 422 for invalid profiles. Years before the window block draft generation. Claim drafts flag
missing years and give review notes for past or future years. Draft language defaults to `en` and
can be set to `de`.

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
- Headline figures use only consultant-entered and extracted values. Unconfirmed
  AI estimates are excluded (costs count as 0, size figures leave SME status open)
  and only feed a separate **scenario** ("if the estimates hold").

## Eligibility (naive)

`eligible | not_eligible | unsure`, combining:
- `registered_in_germany` (form field; missing → unsure)
- LLM judgement whether the project is genuine R&D vs routine engineering
  (`yes | no | unsure` + reasoning)

Any `no` → not_eligible; all `yes` → eligible; otherwise unsure.

## Draft document

Two kinds (`Draft.kind`), layout and review/clean modes in DOCUMENT_DESIGN.md:

- **Claim draft**: project title & summary, statement of technical uncertainty,
  qualifying R&D activities (may be empty), eligible costs & indicative tax credit;
  review appendix with eligibility assessment, consultant notes and input data.
- **Assessment memo**: project summary, why the facts do not support a claim, what
  could change the assessment; review appendix. No activities, no cost figures.

Claim sections carry a confidence score `strong | needs_review | weak` with a reason.
The cost section confidence is computed in code (missing or unconfirmed cost
estimates → weak, open SME status → needs_review).

## Architecture

- **Backend**: FastAPI, Python 3.13, managed with `uv`. Package `src/fzulg/`.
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
| POST | `/api/export/{pdf\|docx}?mode=review\|clean` | `Draft` | file download (figures recomputed) |

The backend is stateless; drafts (incl. consultant edits) live in the browser and
are sent back in full for export.
