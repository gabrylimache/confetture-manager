# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

**Read `AGENTS.md` first.** It is the binding rulebook for AI assistants in this repo: the order of sources of truth (`docs/01-algoritmo.md` is normative for the algorithm, then `docs/PRD_v2.md` with requirement IDs like `ALG-3`, `IMP-11`, `A7`), the allowed stack (no new dependencies without asking), the domain invariants, and the "one slice at a time, list files + tests, wait for confirmation" way of working. This file does not repeat those rules; it adds commands and the big picture.

Code and DB names are in English; UI text, user messages and domain comments are in Italian. The domain term is always **Confettura / Confetture**.

## Commands

Backend (run from `backend/`, venv active, `pip install -r requirements-dev.txt`):

```
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
python -m pytest                               # all tests (needs ../fixtures next to backend/)
pytest tests/test_algorithm.py                 # one file
pytest tests/test_algorithm.py -k test_t7      # one test by name match (tests are named test_t1_…, test_t3b_…)
ruff check . && ruff format .
python -m app.cli create-admin | migrate | backup
alembic revision --autogenerate -m "..."       # new migration (render_as_batch=True for SQLite)
```

Frontend (run from `frontend/`):

```
npm run dev        # Vite on :5173, proxies /api to 127.0.0.1:8000
npm run build      # tsc -b && vite build — this is the type check
npm run lint       # oxlint
npm run gen:api    # regenerates src/lib/api-types.ts from the running backend's /openapi.json (needs ENABLE_DOCS=true)
```

Docker (from repo root; the `.bat` scripts are Windows-only, on macOS use these directly):

```
docker compose up -d --build                         # app on http://localhost:8000
docker compose exec app python -m app.cli create-admin   # interactive (needs a real TTY)
docker compose down
```

## Architecture

- **Single process.** FastAPI serves `/api/*` and, in production, the compiled frontend from `backend/static` with an SPA fallback (`app/main.py`). The Dockerfile builds the frontend in a Node stage, copies `dist` into `static`, then on start runs `python -m app.cli migrate` (which backs up the DB first) before Uvicorn.
- **Two areas (docs/06-area-utenti.md).** The admin SPA lives under `/admin/*` (login at `/admin/login`). The user area is at `/` and `/confetture/:id`: a modal to pick a `site_users` row (no password, session key `site_user_id`), then the Confetture shown as cards. Its API is `routers/public.py` under `/api/public/*`. `/scaletta` shows the current Confettura's latest published setlist read-only, without picking a user (`GET /api/public/current-setlist`). The live site on IONOS runs the PHP port in `php/`: API and PDF changes go in both backends (`php/README.md`).
- **Auth is global, not per-router.** `require_api_auth` is attached as an app-level dependency in `main.py`. Every `/api/*` route requires the session cookie except `/api/health`, `/api/auth/login` and `/api/public/*`. Routers therefore have no auth dependencies of their own.
- **Config** (`app/config.py`) reads `.env` from the **repo root**, not from `backend/`. `DATABASE_URL` defaults to `sqlite:///./data/confetture.db`, relative to the working directory. In Docker the DB lives in the named volume `confetture_data` at `/app/data`.
- **Layering:** `routers/` (HTTP + error mapping) → `services/` (domain logic, SQLAlchemy) → `models/` (`domain.py` holds the Confettura domain tables). `schemas/` holds the Pydantic request/response models, which also become the generated TS types.
- **Algorithm** (`services/algorithm/engine.py`, `ranking.py`) is pure: no DB, no FastAPI, no I/O, deterministic. `services/algorithm_run.py` adapts it to the DB, applies results and keeps undo state (`undo_states`).
- **Workspace read model:** `services/workspace.py` computes all derived state (song status, musician load, critical slots and so on) on each read of `GET /api/confetture/{id}/workspace`. Nothing derived is stored. Mutations go through `workspace_mutations.py` / `routers/workspace_edits.py`, and the frontend invalidates the workspace query after each one.
- **Import pipeline:** a Form structure JSON exported by `apps-script/export-form-structure.gs` (`structure.py`) defines songs and slots. Instrument families are confirmed per slot (`slot_families.py`). Then the responses CSV is imported through a column→role mapping wizard (`csv_import.py` parses, `csv_workflow.py` orchestrates). Ambiguous data blocks the whole import with row and column. `fixtures/` holds synthetic Form/CSV samples, including `*.realistic.*` ones that reproduce real-world anomalies.
- **Publishing:** immutable `published_snapshots`. PDFs (`services/pdf.py`, ReportLab) are generated only from a snapshot. `services/publish_github/` pushes the public site to a GitHub Pages repo (`GH_PAGES_REPO` / `GH_PAGES_TOKEN`; see `docs/04-pubblicazione-github-pages.md`). Snapshots must never contain private data.
- **JSON backup:** `services/json_backup.py` exports and imports a whole Confettura with ID remapping. Import refuses a duplicate name or a second `is_public_current`.
- **Frontend:** React Router pages in `src/pages/`, API calls in `src/lib/api.ts`, generated types in `src/lib/api-types.ts` (never hand-edit), shadcn/ui components in `src/components/ui/`. The frontend holds no domain logic.

## Tests

`tests/conftest.py` provides an `auth_client` fixture: an in-memory SQLite engine with `get_db` overridden. Algorithm tests follow cases T1–T14 from `docs/01-algoritmo.md` §8. If an algorithm test fails, fix the code or ask the user to change the spec; never change the spec rules to make a test pass.
