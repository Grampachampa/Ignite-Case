# FZulG Draft Assistant

Track B of the Ignite FDE challenge: turns a client enquiry into a first BSFZ application draft for the
German R&D tax credit. A consultant uploads the enquiry or fills in the form. Claude Haiku 5.5 fills the
fields and quotes where each value came from. The credit is computed in Python. The tool screens whether
the project is R&D at all and then writes a **claim draft** or a short **assessment memo**. Drafts are
edited in the browser and exported to PDF or Word, as a review copy or a clean copy.

## Run

Needs [uv](https://docs.astral.sh/uv/), Node 20.19+ and `ANTHROPIC_API_KEY` in `.env`.

```sh
uv sync
uv run playwright install chromium            # PDF export
cd frontend && npm install && npm run build && cd ..
uv run fzulg                                  # http://127.0.0.1:8000
```

`LLM_MODE=fake uv run fzulg` runs without API calls.

For development, run `LLM_MODE=fake uv run uvicorn fzulg.api:app --reload --port 8000` and
`cd frontend && npm run dev` side by side.

**Hosted demo:** pushes to `main` are tested and deployed to Cloud Run (Dockerfile;
`.github/workflows/deploy.yml`), behind Firebase sign-in with an email allowlist (see [docs/HOSTING.md](docs/HOSTING.md)).

## Tests

```sh
uv run pytest            # unit, API, render and browser tests; model replaced by a fake, no key needed
uv run pytest -m live    # real model calls (a few cents), incl. the example enquiries end to end
```

| Case | Shows |
|---|---|
| Sample enquiry (`tests/example_inputs/vibration_sensors.txt`) | Every field extracted with a verbatim quote. EUR 335,000 eligible, SME 35% → **EUR 117,250**. Eligible claim draft; all four exports work. |
| Website redesign (`website_redesign.txt`) | Routine work: the description is kept, screening says "not R&D", and the result is a memo with no activities or costs. |
| Incomplete enquiry (`test_e2e_examples.py`) | Gaps are flagged, never guessed. Estimates are marked and stay out of the headline credit. The claim year is never invented. |

## Main decisions

- **Money is computed, never generated.** `calc.py` applies the brief's rules. The model only sees the
  result. Inputs are validated on every endpoint, and exports recompute the figures.
- **Screen first, then draft.** Asking for a draft and a verdict in one call found R&D in a website
  redesign. A separate screening call now decides between a claim draft and an assessment memo.
- **Facts vs. drafting.** Figures, dates, partners and results must come from the enquiry. Structure,
  sub-questions and work packages may be developed from it. Anything beyond what the client said is
  marked "needs review" and raised as a question for the client.
- **Every value has a provenance.** Each field is consultant-entered, extracted (with a quote that is
  checked against the source), estimated (with a reason) or missing. Unconfirmed estimates stay out of the
  headline credit and only feed a separate scenario. The project description and claim year are never
  estimated.
- **Structured outputs.** Every model call returns a Pydantic schema (`messages.parse`). Fields are
  required-but-nullable, because optional fields made Haiku leak JSON into values.
- **Haiku 5.5** handles these scoped tasks at low/medium effort, cheaply. It sits behind an interface
  with a fake for tests.
- **FastAPI + React** over Streamlit: the editable document, provenance badges and live calculation need
  fine UI control. The server is stateless; cases live in the browser.
- **Review vs. clean copy.** Margin notes (Word comments in `.docx`), eligibility and consultant notes
  appear in review copies only. PDFs are printed from HTML by Chromium.

The full design is in [docs/PLAN.md](docs/PLAN.md); the document layout rules are in
[docs/DOCUMENT_DESIGN.md](docs/DOCUMENT_DESIGN.md).

## What I'd do next

1. **A shared database** so consultants can hand over cases, record approvals and track submissions.
2. **Evaluation on real outcomes:** past enquiries with BSFZ decisions, to measure and tune the screening.
3. **Inputs the full rules need:** project start date (overhead allowance), the full SME test, per-year rates.
4. **Smaller gaps:** German system notes, OCR for scanned PDFs, and the optional WBSO comparison.
