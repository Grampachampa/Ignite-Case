# Architecture

How the FZulG Draft Assistant turns a client enquiry into a BSFZ draft: the components, the
pipeline step by step, the data model and the rules the code enforces.

## Components

```
Browser (React)                         Server (FastAPI, src/fzulg/)                Anthropic
───────────────                         ────────────────────────────                ─────────
Start / Form / Draft / Enquiries  ──►  api.py       routes, upload checks, auth
cases + drafts in localStorage         intake.py    extract, verify quotes, estimate ──► Haiku 5.5
                                       service.py   screen, then claim draft or memo ──► Haiku 5.5
                                       calc.py      costs, tax credit, eligibility (no LLM)
                                       render/      HTML ─► PDF (Chromium), DOCX
                                       models.py    Pydantic contracts for all of the above
```

- **The server is stateless.** Enquiries, drafts and the consultant's edits live in the browser
  (`localStorage`, one workspace per signed-in reviewer). Every request carries the full profile or
  draft.
- **Python owns every number.** The model extracts inputs and writes prose. It never computes or
  restates the tax credit.
- **One contract.** `models.py` defines the request and response bodies, the model's output schemas
  and the draft the renderers consume. `frontend/src/types.ts` mirrors it.

## Pipeline

### 1. Intake

The consultant starts an enquiry by filling in the form, or by uploading PDF/TXT files or pasting
text (`POST /api/extract`).

1. `api._read_documents` checks the uploads: at most 10 files, 20 MB each, PDF or text only.
2. `AnthropicLLM.extract` sends PDFs as native document blocks and text inline, with
   `EXTRACT_SYSTEM`. It returns `LLMExtraction`: every field with `value`, `source_excerpt` (a
   verbatim quote) and `estimate_note` (set only for unit or currency conversions).
3. `intake.merge_extraction` fills only fields that are still missing, coercing each value to its
   field type and dropping invalid ones (negative amounts, percentages over 100, non-years).
4. `intake._drop_unverified_excerpts` looks for each quote in the source text, ignoring
   whitespace (PDF text via pypdf). A quote it can't find is removed. A quote shown to the
   consultant is therefore always verbatim.

Extraction captures the project description whether or not it looks like R&D. Judging that is
step 4's job.

### 2. Filling gaps

The form highlights missing fields. There are two ways to fill them, and neither overwrites a
value that is already there:

- **Another document.** `/api/extract` again, with the current profile attached.
- **AI estimate.** `POST /api/estimate` asks the model to estimate the missing fields from the
  known ones (`ESTIMATE_SYSTEM`). Results are marked `estimated` and must carry a note explaining
  the estimate. Company name, activity, project description and claim year are never estimated
  (`intake.NEVER_ESTIMATE`).

The consultant confirms an estimate with its Confirm button or by editing it, which turns it
into a `user` value.

### 3. Live calculation

While the form changes, the browser calls `POST /api/calculate` (debounced). `calc.calculate`
applies the rules below and returns the figures, warnings, a confidence level and the claim-year
check.

### 4. Screen, then draft

`POST /api/draft` runs `service.generate_draft`:

1. **Blockers.** Drafting needs a project description and a claim year inside the window.
   Otherwise the API returns 422 with the reason.
2. **Screening.** `LLMClient.assess` (`ASSESS_SYSTEM`) answers whether the project is genuine
   R&D: `yes`, `no` or `unsure`, with reasoning. `calc.combine_eligibility` combines that with
   `registered_in_germany`: any "no" means not eligible, all "yes" means eligible, anything else
   is unsure.
3. **Not eligible:** `generate_memo` (`MEMO_SYSTEM`) writes an **assessment memo**: summary, why
   the facts don't support a claim, and what could change that. A memo has no activities and no
   cost figures.
4. **Eligible or unsure:** `generate_draft` (`DRAFT_SYSTEM`) writes a **claim draft**: title,
   summary, technical uncertainty, 2–5 work packages and up to three questions for the client.
   Each section has a confidence (`strong`, `needs_review` or `weak`) with a reason. If the
   screening said `unsure`, the draft gets a warning callout.
5. **Notes.** `service.system_notes` adds the code-generated checks: missing values, unconfirmed
   estimates, a project headcount above the company headcount, the claim year, the simplified
   SME test, the overhead allowance and depreciation.

Screening runs as its own call because a single "draft and judge" call found R&D in a website
redesign: once the model had written the claim, it argued for it.

**Facts versus drafting.** `DRAFT_SYSTEM` lets the model develop the stated project into the
structure an application needs: sub-questions, hypotheses, work packages. Facts (figures, dates,
partners, results) must come from the input. Anything beyond what the client said is written as
planned work, marked `needs_review` and raised as a question for the client. Each fact reaches the
model with its provenance and verified quote (`prompts.profile_facts`).

### 5. Review and export

The draft opens as an editable document in the browser. `POST /api/export/{pdf|docx}?mode=…`
renders it:

- `service.refresh_calculation` recomputes the figures from the draft's inputs. Figures sent by
  the browser are never trusted.
- `render.context.build_context` builds one view model, used by both formats.
- **PDF:** a Jinja template (`render/templates/draft.html.jinja`), printed by headless Chromium
  through Playwright.
- **DOCX:** python-docx. Margin notes become Word comments.
- **Review copy:** margin notes, the uncertainty callout and an appendix (eligibility, notes, every
  input with its source and quote). **Clean copy:** the application text and confirmed figures
  only.

Layout rules are in [DOCUMENT_DESIGN.md](DOCUMENT_DESIGN.md).

## Data model

### Fields (`CompanyProfile`)

| Key | Type | Notes |
|---|---|---|
| `company_name` | str | never estimated |
| `registered_in_germany` | bool | eligibility check |
| `company_activity` | str | never estimated |
| `employees` | int ≥ 0 | SME test |
| `annual_revenue_eur` | float ≥ 0 | SME test |
| `project_description` | str | required for drafting; never estimated |
| `project_headcount` | int ≥ 0 | warning if above `employees` |
| `project_time_share_pct` | float 0–100 | |
| `personnel_costs_eur` | float ≥ 0 | entered directly |
| `contractor_costs_eur` | float ≥ 0 | full amount; 70 % counts |
| `depreciation_eur` | float ≥ 0 | assumed: equipment used only for the project |
| `claim_year` | int | must be in the window; never estimated |

Each field is a `FieldValue`:

| Attribute | Meaning |
|---|---|
| `value` | the value, or null if missing |
| `source` | `user` (entered or confirmed), `extracted` (stated in a source) or `estimated` (unconfirmed AI estimate) |
| `estimate_note` | how an estimate was made, or how an extracted value was converted |
| `source_excerpt` | verified verbatim quote (extracted values only) |

`CompanyProfile` validates every request: types, no negatives, percentages up to 100, four-digit
years. Invalid input gets HTTP 422.

### Draft (`Draft`)

`kind` is `claim` or `assessment`. Both have a title, a summary, an eligibility verdict and notes.
A claim adds `technical_uncertainty`, `rd_activities` and `calculation`; a memo adds `assessment`.
`language` (`en` or `de`) decides the output language and the export labels. The app's own notes
and the estimate notes stay in English.

## Rules in code

### Calculation (`calc.py`)

- Eligible costs = personnel + 70 % of contractor costs + depreciation, capped at EUR 12M a year.
- Tax credit = 35 % for SMEs (fewer than 250 employees and revenue up to EUR 50M), otherwise 25 %.
  If SME status is unknown, both outcomes are shown.
- Missing costs count as 0 and are flagged. The calculation never blocks.
- **Unconfirmed estimates are excluded from the headline figures.** They count as 0 for costs and
  leave SME status open. If there are any, a separate `scenario` shows the result if they hold.
- Money is rounded to cents.
- Confidence: missing or estimated costs → `weak`; open SME status → `needs_review`; otherwise
  `strong`.

### Claim year (`claim_year.py`)

The window runs from four years back to the current year. An older year blocks drafting. Past and
future years get a review note, and a missing year is flagged but doesn't block.

### Outside this simplified model

The system notes point the consultant to what the calculation leaves out: the full EU SME test
(balance sheet, linked enterprises) and the 20 % overhead allowance for projects started in 2026
or later.

## LLM layer (`llm/`)

`LLMClient` is a protocol with five methods. `AnthropicLLM` implements it with
`messages.parse(output_format=<Pydantic model>)`, so every response is schema-validated.
`FakeLLM` returns fixed data for tests and for `LLM_MODE=fake`.

| Task | Prompt | Output schema | Effort |
|---|---|---|---|
| `extract` | `EXTRACT_SYSTEM` | `LLMExtraction` | low |
| `estimate` | `ESTIMATE_SYSTEM` | `LLMExtraction` | low |
| `assess` | `ASSESS_SYSTEM` | `LLMRDAssessment` | medium |
| `generate_draft` | `DRAFT_SYSTEM` | `LLMDraftOutput` | medium |
| `generate_memo` | `MEMO_SYSTEM` | `LLMAssessmentMemo` | medium |

The model is Claude Haiku 5.5. Schema properties are required but nullable, with `value` first.
When `estimate_note` was optional, Haiku sometimes skipped the key and leaked it into the value
string instead. API errors, refusals and truncated output become `LLMError`, which the API returns
as 503.

## API

All `/api` routes require sign-in when authentication is on (see [HOSTING.md](HOSTING.md)).

| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/auth/config` | – | public Firebase config, or null when sign-in is off |
| GET | `/api/health` | – | `{status, llm_mode}` |
| POST | `/api/extract` | multipart: `files`, `text?`, `profile?` (JSON) | `ExtractResponse` |
| POST | `/api/estimate` | `{profile}` | `ExtractResponse` |
| POST | `/api/calculate` | `{profile}` | `CostCalculation` |
| POST | `/api/draft` | `{profile, language}` | `Draft` |
| POST | `/api/export/{pdf\|docx}?mode=review\|clean` | `Draft` | file download |

In production, FastAPI also serves the built frontend (`frontend/dist`) at `/`. In development,
Vite serves it and proxies `/api` and `/auth`.

## Frontend (`frontend/src/`)

- **Screens:** Start (upload, paste or manual), Form (fields with provenance badges, live cost
  panel), Draft (editable document, review/clean toggle, export), Enquiries (queue of cases).
- **Storage:** `lib/storage.ts` keeps each enquiry with its draft versions in `localStorage`, under
  a key per reviewer when sign-in is on. An enquiry's history can reopen an older draft or restore
  its inputs.
- **Sign-in:** when `/auth/config` returns a Firebase config, `ReviewerSignIn` signs in by email
  link, and `lib/api.ts` sends the ID token as a Bearer header.

## Tests (`tests/`)

| File | Covers |
|---|---|
| `test_calc.py` | cost rules, cap, SME, scenario, eligibility combination, claim year |
| `test_intake.py` | merging, coercion, quote verification, estimates |
| `test_service.py` | screening paths, notes |
| `test_api.py`, `test_validation.py` | routes, upload limits, 422s |
| `test_access.py` | sign-in settings, token and allowlist checks |
| `test_render.py` | PDF/DOCX/HTML output, review vs. clean |
| `test_e2e_examples.py` | the example enquiries through the whole API |
| `test_enquiries_browser.py` | enquiries, draft versions and the claim-year field in a real browser |
| `test_live.py` | real model calls, opt-in with `-m live` |

The suite uses `FakeLLM` via FastAPI's dependency override and needs no API key.
