# personal-fintech

Personal finance dashboard: FastAPI + SQLite backend syncing transactions from Plaid, React/Vite frontend in `frontend_test/`.

## Dev commands (Windows)
- Python interpreter: `.venv\Scripts\python.exe` (Python 3.12, deps pinned in `requirements.txt`). Conda and the system Python do not have the deps.
- Install/refresh deps: `.venv\Scripts\python.exe -m pip install -r requirements.txt`
- Backend: `.venv\Scripts\python.exe -m uvicorn backend:app --reload` from the repo root, on port 8000.
- Frontend: `npm run dev` in `frontend_test/` (Vite proxies `/api` to port 8000).
- Typecheck frontend: `npx tsc -b` in `frontend_test/`.
- For a quick heartbeat test, set `SYNC_INTERVAL_MINUTES=1` and use a spare port (e.g. 8011).

## Secrets: never read, print, or commit
- `.env`, `app_database.db` (and `data/`), and any Plaid access token. The DB holds the Plaid token in plaintext.
- Starting the backend runs a real Plaid sync against the user's bank data (read-only at Plaid, but it advances the stored cursor).

## Where config lives
- `.env` (gitignored): `PLAID_ENV` (`sandbox`|`production`), `PLAID_CLIENT_ID`, `PLAID_SANDBOX_SECRET`, `PLAID_PRODUCTION_SECRET`, `PLAID_REDIRECT_URI`, optional `DATABASE_URL` (default `sqlite:///app_database.db`) and `SYNC_INTERVAL_MINUTES` (default 360).
- `.env.example` lists the variable names with placeholder values.
- Production: `Dockerfile` + `docker-compose.yml`; see README "Deploying to the laptop".
