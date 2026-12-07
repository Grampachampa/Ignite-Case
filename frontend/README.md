# FZulG Draft Assistant — frontend

React + Vite + TypeScript + Tailwind v4. All API calls go to `/api/*`.

- `npm install` — install dependencies
- `npm run dev` — dev server on http://localhost:5173, proxies `/api` to the backend at http://127.0.0.1:8000
  (start it from the repo root, e.g. `LLM_MODE=fake uv run python -m uvicorn fzulg.api:app --port 8000`)
- `npm run dev` and open http://localhost:5173/?mock=1 — in-browser mock backend for UI work without Python (dev/visual testing only)
- `npm run build` — type-check and build to `frontend/dist`, which FastAPI serves in production
- `npm run lint` — oxlint

Types in `src/types.ts` and field metadata in `src/lib/fields.ts` mirror `src/fzulg/models.py`; keep them in sync.
Working state and draft history live in `localStorage` (`fzulg.working.v1`, `fzulg.drafts.v1`).
