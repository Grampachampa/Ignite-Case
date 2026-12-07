# FZulG Draft Assistant

Track B of the Ignite FDE challenge. A consultant uploads a client's enquiry (or types it into the
form), and the app drafts a first BSFZ application for the German R&D tax credit.

Claude Haiku 5.5 fills in the form and quotes where each value came from, and Python calculates the
credit. The app checks whether the project is R&D at all, then writes either a claim draft or a short
assessment memo. Drafts can be edited in the browser and exported to PDF or Word.

**Live demo:** https://fzulg-demo-vyfhisbcma-ew.a.run.app (sign in with the email address you were
invited with).

## Run locally

Needs [uv](https://docs.astral.sh/uv/), Node 20.19+ and `ANTHROPIC_API_KEY` in `.env`.

```sh
uv sync
uv run playwright install chromium            # for PDF export
cd frontend && npm install && npm run build && cd ..
uv run fzulg                                  # http://127.0.0.1:8000
```

`LLM_MODE=fake uv run fzulg` runs without API calls, using canned responses.

For development, run `LLM_MODE=fake uv run uvicorn fzulg.api:app --reload --port 8000` and
`cd frontend && npm run dev` side by side.

## Tests

```sh
uv run pytest            # everything except live calls; the model is replaced by a fake, no key needed
uv run pytest -m live    # real model calls (a few cents), including the example enquiries end to end
```

| Example | What it shows |
|---|---|
| Sample enquiry (`tests/example_inputs/vibration_sensors.txt`) | Every field extracted with a verbatim quote. EUR 335,000 eligible, SME rate 35%, **EUR 117,250** credit. Screened as R&D, so it gets a claim draft. |
| Website redesign (`website_redesign.txt`) | Routine work: screening says "not R&D" and the result is a memo with no activities or costs. |
| Incomplete enquiry (`test_e2e_examples.py`) | Gaps are flagged, not guessed. Estimates are marked and kept out of the headline credit. |

## Main decisions

- **Money is computed deterministically.** The credit comes from `calc.py`, never from the model, and
  is recalculated on every export.
- **Screening is a separate step.** When one call wrote the draft and judged it, it found R&D in a
  website redesign.
- **The model drafts, the client supplies facts.** Structure and work packages can be proposed; figures,
  dates and results can't. Proposals are marked for review.
- **Every value has a source:** entered, extracted (with a checked quote), estimated or missing.
- **Estimates don't count until confirmed.** They only feed a separate "if the estimates hold"
  scenario.
- **Structured outputs everywhere.** Each model call returns a Pydantic schema.
- **Haiku 5.5** is enough for these narrow tasks and keeps each draft cheap.
- **FastAPI + React** instead of Streamlit, because the editable document needs fine UI control.
  The server keeps no state; cases live in the browser.

## Docs

- [ARCHITECTURE.md](docs/ARCHITECTURE.md): the pipeline step by step, data model, rules and API.
- [DOCUMENT_DESIGN.md](docs/DOCUMENT_DESIGN.md): layout of the exported documents.
- [HOSTING.md](docs/HOSTING.md): Docker, Cloud Run, sign-in and the deploy pipeline.

## What I'd do next

1. **Shared storage and handover.** Cases live in one browser, so a colleague can't pick them up. A
   small database would allow handover, an approval step before export, and tracking an
   application through to the BSFZ decision.
2. **Measure against real outcomes.** Run past enquiries with known BSFZ decisions through the
   screening and the drafts. This shows where "unsure" should become "yes" or "no", and gives a
   baseline before any prompt or model changes.
3. **Cover more of the actual rules.** Add a project start date (for the 20% overhead allowance),
   the full EU SME test (balance sheet, linked companies) and the limits that differ by year, so
   fewer checks are left to the consultant.
4. **Better input handling.** OCR for scanned PDFs, Word uploads, and a German version of the app's
   own notes.
5. **The WBSO comparison** from the optional brief: reuse the extracted profile to estimate the
   Dutch credit next to the German one.
