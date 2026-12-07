# FZulG Draft Assistant

Locally-run web app that helps a consultant prepare a BSFZ application draft for the German
R&D tax credit (Forschungszulage, FZulG). Upload a company description or fill in the form,
let Claude (Haiku 5.5) extract or estimate missing values, compute eligible costs and the
indicative tax credit deterministically, and generate a draft with confidence scores — exported
as PDF or Word.

See [docs/PLAN.md](docs/PLAN.md) for the design and calculation rules.

## Setup

Requirements: [uv](https://docs.astral.sh/uv/), Node 20+, an Anthropic API key in `.env`
(`ANTHROPIC_API_KEY=...`).

```sh
uv sync
uv run python -m playwright install chromium   # for PDF export
cd frontend && npm install && npm run build && cd ..
```

## Run

```sh
uv run python -m fzulg          # http://127.0.0.1:8000 (serves the built frontend)
```

Set `LLM_MODE=fake` to run without API calls (canned demo responses).

### Development

```sh
# terminal 1 — backend with auto-reload
LLM_MODE=fake uv run python -m uvicorn fzulg.api:app --reload --port 8000
# terminal 2 — frontend dev server (proxies /api to :8000)
cd frontend && npm run dev
```

## Tests

```sh
uv run python -m pytest            # unit + API tests, LLM replaced by FakeLLM
uv run python -m pytest -m live    # opt-in: real Anthropic API calls
```

The LLM is injected as a FastAPI dependency (`fzulg.api.get_llm`); tests override it with
`fzulg.llm.FakeLLM`. Outside tests, `LLM_MODE=fake|anthropic` selects the implementation.

> **Windows note:** commands use `python -m ...` rather than the `pytest` / `uvicorn` / `fzulg`
> launcher executables, and the project uses the system Python (`python-preference = "system"`),
> because Windows Smart App Control blocks the unsigned launchers that uv generates.

## Layout

```
src/fzulg/
  models.py        Pydantic contracts (form profile, calculation, LLM schemas, draft)
  calc.py          eligible costs, 12M cap, SME check, 25/35% credit, eligibility verdict
  service.py       merge LLM output (missing fields only), system notes, draft assembly
  llm/             LLMClient protocol, AnthropicLLM (structured outputs), FakeLLM, prompts
  render/          HTML template → PDF (Playwright), DOCX (python-docx), en/de labels
  api.py           FastAPI routes; serves frontend/dist
frontend/          React + Vite + TypeScript + Tailwind
tests/
```
