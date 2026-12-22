# AEGIS Backend

FastAPI backend: auth (password + Google), device registration, model
gateway (NVIDIA NIM + Gemini first), persisted conversation, agent task
contracts, approval-gated tools, audit logging. SQLite locally,
PostgreSQL in cloud. Production/staging schema is provisioned by Alembic
(`upgrade head` on startup), not `create_all`.

## Run locally

```bash
cd backend
pip install .            # exact pins from pyproject.toml
JWT_SECRET=<32+ chars> uvicorn app.main:app --host 127.0.0.1 --port 8000
# tests (from repo root): PYTHONPATH=backend python -m pytest tests -q
```

## Deploy (Railway)

1. Railway → New Project → Deploy from GitHub repo `SamuelEkpo/Aegis-`.
2. Service settings → **Root Directory = `backend`** (so `railway.toml`
   and `pyproject.toml` are used; start command binds `0.0.0.0:$PORT`,
   healthcheck is `/health`).
3. Add a **PostgreSQL** database to the project.
4. Service variables:
   - `DATABASE_URL` = reference to the Postgres service's `DATABASE_URL`
     (`postgres://`/`postgresql://` URLs are rewritten to the psycopg
     dialect automatically)
   - `APP_ENV=production`
   - `JWT_SECRET` = a long random value, 32+ characters (startup fails
     below that)
   - `GOOGLE_CLIENT_ID` = the web OAuth client ID
   - `CORS_ORIGINS=https://aegis-ebon-psi.vercel.app` (this is also the
     built-in default; update if the frontend domain changes)
   - `NVIDIA_NIM_API_KEY` and/or `GEMINI_API_KEY` for real chat replies
     (without them chat is stored-only, honestly labelled)
5. Settings → Networking → Generate Domain. That domain is the API base:
   set it in Vercel (frontend project) as
   `VITE_API_BASE=https://<your-railway-domain>.up.railway.app` and
   redeploy the frontend. Verify `https://<domain>/health` returns
   `{"status":"healthy","database":"connected"}`.
