# FZulG Draft Assistant

A locally run tool for Track B of the Ignite FDE challenge. It turns a client enquiry into a first BSFZ
application draft for the German R&D tax credit (Forschungszulage, FZulG).

The consultant either fills in the intake form or uploads the enquiry (PDF or TXT, or pasted text).
Claude Haiku 5.5 extracts the fields and attaches source excerpts where it can verify a quote. The tool computes
eligible costs and the indicative credit deterministically, first screens whether the project is R&D at
all, and then writes either a **claim draft** or a short **assessment memo** explaining why the supplied facts do not support a claim. Drafts are editable in the browser and export to PDF or Word, as a *review copy* (with
confidence notes, eligibility check and consultant notes) or a *clean copy*.

Open **Enquiries** to resume a saved intake, see which cases have drafts ready for review, or revisit
earlier versions. Each case autosaves in the browser. Deleting a case removes its inputs and draft versions.

## Setup and run

Requirements: [uv](https://docs.astral.sh/uv/), Node ^20.19.0 or >=22.12.0, an Anthropic API key in `.env`
(`ANTHROPIC_API_KEY=...`).

```sh
uv sync
uv run playwright install chromium   # PDF export
cd frontend && npm install && npm run build && cd ..
uv run fzulg                         # http://127.0.0.1:8000
```

`LLM_MODE=fake uv run fzulg` runs without API calls (canned responses). This is useful for trying
the UI.

For development, run the backend with `LLM_MODE=fake uv run uvicorn fzulg.api:app --reload --port 8000`
and the frontend with `cd frontend && npm run dev` (proxies `/api`).

For reviewer hosting, the Dockerfile builds the frontend and installs Chromium. Cloud Run requires
`FIREBASE_WEB_CONFIG` (the Firebase web app's JSON configuration) and `FZULG_ALLOWED_EMAILS` (a
comma-separated allowlist) at runtime. Add the deployed hostname to Firebase Auth's authorized domains.
The app validates a verified Firebase identity on every API route and stores enquiries by reviewer ID in the
browser. Set `FZULG_REQUIRE_AUTH=1` to test the hosted sign-in flow locally.

Pushes to `main` run the test suite and deploy to Cloud Run. The deployment workflow uses
GitHub OIDC and the repository variables `FZULG_GCP_PROJECT`, `FZULG_WIF_PROVIDER`, and
`FZULG_GCP_DEPLOYER`. It checks that the new revision rejects anonymous draft requests
before routing reviewer traffic to it.

## Tests

```sh
uv run pytest                                  # unit + API tests, LLM replaced by a fake (no key needed)
uv run pytest tests/test_enquiries_browser.py   # queue tests, requires the built frontend and Chromium
uv run pytest -m live                          # opt-in: real model calls, a few cents
uv run pytest -m live tests/test_e2e_examples.py   # the example enquiries end to end
```

| Test case | Why it's there | What it shows |
|---|---|---|
| **Sample enquiry** (`tests/example_inputs/vibration_sensors.txt`) | The challenge's reference case with stated costs and a 2026 claim year. | Extracts the fields and checks verbatim evidence for key inputs. EUR 335,000 eligible at the 35% SME rate gives **EUR 117,250**. The result is a claim draft with four export variants. |
| **Routine work** (`website_redesign.txt`) | A Rails → React migration whose only "uncertainty" is management approval. | The description is kept, the screening says "not R&D", and the result is an assessment memo with **no activities and no cost figures**. |
| **Incomplete enquiry** (in `test_e2e_examples.py`) | R&D with no cost figures or claim year. | Extraction leaves gaps visible. Optional estimates preserve existing values and feed a separate scenario. The draft flags the missing year and exports in all four variants. |
| Browser queue tests (`tests/test_enquiries_browser.py`) | Switch between two cases and reopen legacy data. | Intakes and their draft versions survive reload. Legacy drafts remain accessible even when they describe a different project from the active intake. |
| Unit / API tests | Cost rules and edge cases (cap, SME boundaries at 250 / EUR 50M, missing inputs), the claim-year window, input validation (negative costs, % > 100, bad years, bad files), merge rules, quote verification, both draft kinds, exports. | Every rule is deterministic and checked without the model. |

## Main decisions

**Money is computed, never generated.** Eligible costs, the 12M cap, SME status and the credit are plain
Python (`calc.py`). The model only sees the result as read-only context and is told not to restate
amounts. Server-side validation rejects impossible input (negative costs, % > 100, fractional headcounts,
wrong types) on every endpoint. Exports recompute the figures instead of trusting what the browser sends.

**Screen first, then draft.** The first version asked the model for a claim draft and its R&D verdict in one
call. It found R&D in a website redesign, because it had just written a claim for it. Now a separate
screening call (genuine R&D: yes / no / unsure) runs first:
- **No:** an assessment memo (why not, what could change that), with no claim content and no cost figures.
- **Not registered in Germany:** also an assessment memo.
- **Unsure:** a claim draft with a prominent "R&D character uncertain" warning.
- **Activities:** the draft may list zero qualifying activities rather than padding the list.

**Every value has a provenance.** Each field records where it came from: typed by the consultant,
extracted from a source (with a verbatim quote), estimated by the model (with an explanation), or
missing.
- **Quotes are checked:** an excerpt must occur in a single readable source, ignoring line wraps and spacing. The form, draft preview and review exports show it alongside the extracted value. Scanned PDFs without a text layer can yield extracted values with no excerpt.
- **Estimates don't count until confirmed:** an unconfirmed estimate is left out of the headline credit
  and only appears in a separate "if the estimates hold" scenario. Estimates can change both the amount
  and the 25/35% rate.
- **Some fields are never estimated:** the project description, company name and activity, and the
  claim year. Drafting is blocked without a project description.

**Structured outputs instead of parsing prose.** Every model call returns a Pydantic schema via the
Anthropic SDK's `messages.parse`. One lesson from testing: optional fields made Haiku leak JSON fragments
into string values. Every property is therefore required-but-nullable, which fixed it, and a live test
checks for it.

**Claim year is explicit and checked.** Enter the year the costs relate to or choose from the displayed
claim window. The exercise uses a four-year lookback from the current year. Earlier years block drafting.
A missing year is flagged for review, and a future year carries a planning note. Past-year estimates
use the brief’s simplified 2026 rules and ask the consultant to verify the applicable rates.

**Other checks the tool flags instead of deciding:**
- the full SME test (balance sheet total, linked enterprises)
- the 20% overhead allowance for projects started from 2026
- that depreciation must cover equipment used only for the project

**FastAPI and React.** I considered Streamlit and NiceGUI. React gave me finer control over the
editable document preview, per-field provenance and live calculation panel. FastAPI validates the
inputs and computes the credit in Python. The backend is stateless. The browser stores each intake
and its draft versions together in `localStorage`, scoped to the current browser profile and app address.

**Model: Claude Haiku 5.5.** Extraction and drafting are well-scoped, structured tasks, and the live
tests pass with it at low/medium effort, at a fraction of the cost and latency of a larger model. The
model sits behind a small `LLMClient` protocol with a deterministic `FakeLLM`, so tests and demos need no
key, and swapping models is one line.

**Documents: review copy vs clean copy.** A consultant needs two things: where to look (confidence per
section, warnings, the eligibility check) and something close to what gets submitted. The review copy
puts review information in a margin column; in Word these become real Word comments. The clean copy
contains content only. PDF is rendered from HTML by headless Chromium (Playwright); WeasyPrint was
rejected because it needs GTK on Windows. Layout rules are in
[docs/DOCUMENT_DESIGN.md](docs/DOCUMENT_DESIGN.md).

## What I'd do next / before daily use

1. **Shared access and review tracking.** A database and sign-in would let consultants hand off an
   enquiry across devices, record who approved it and track submissions.
2. **Evaluate against real outcomes.** Build a labelled set of past enquiries with BSFZ decisions, then
   measure the screening verdict and tune the prompts against it. Today the quality signal is the live
   tests plus manual review.
3. **Inputs the rules actually need:** project start date (overhead allowance, per-year rules), the full
   SME test (balance sheet total, linked enterprises), and per-year rate tables for retroactive claims.
4. **German system texts** for German drafts (the model-written sections already follow the language),
   OCR for scanned PDFs (their quotes currently can't be verified), and a WBSO comparison for companies
   that also operate in the Netherlands.

## Track B coverage

The form covers all required company, project, staffing, spend and claim-year inputs. The claim draft
includes a title, summary, specific technical uncertainty, activities linked to the described work,
the indicative credit using the brief’s simplified rules, and consultant review notes. The test cases
above cover the required reference and routine-work enquiries plus a case with missing information.

| Optional goal | Status |
|---|---|
| Germany and genuine R&D checks | Implemented as preliminary screening with reasons and an assessment memo when the inputs fail a check. |
| PDF or Word download | Implemented in both formats, with review and clean copies. |
| Confidence scores | Implemented for the summary, technical uncertainty, R&D activities and cost estimate in the review copy. |
| Queue of pending enquiries and drafts | Implemented for local use. Each enquiry has its own saved intake, status and draft history. Existing intakes and drafts are migrated automatically. |
| Dutch WBSO comparison | Open. |

The brief also requires a repository link or ZIP and a tool link or short screen recording with the
submission. The 10–15 minute interview walkthrough is a separate deliverable and uses the sample
enquiry from intake through draft review.

## Layout

```
src/fzulg/
  models.py      Pydantic contracts: profile with provenance, calculation, LLM schemas, draft
  calc.py        eligible costs, cap, SME check, credit, claim-year window, eligibility verdict
  claim_year.py  rolling claim-year window and status
  intake.py      extraction, quote verification and estimates
  service.py     consultant notes, screening → claim draft / memo
  llm/           LLMClient protocol, AnthropicLLM (structured outputs), FakeLLM, prompts
  render/        HTML → PDF (Chromium), DOCX with Word comments; review/clean; en/de labels
  api.py         FastAPI routes; serves the built frontend
frontend/        React + Vite + TypeScript + Tailwind
docs/            PLAN.md (design), DOCUMENT_DESIGN.md (document layout rules)
tests/           unit, API, render, live end-to-end (example_inputs/)
```
