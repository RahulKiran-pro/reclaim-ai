# Reclaim AI — Vercel + Render + PostgreSQL Production Deployment Guide

This guide covers deploying **Reclaim AI** using **Vercel** (React + Vite frontend), **Render Web Service** (FastAPI backend), **Render PostgreSQL** (managed relational database), and the **Google Gemini API**, while keeping the existing **Google Cloud Run + Firestore** stack fully supported (see [DEPLOYMENT.md](DEPLOYMENT.md)).

> **Cost & Provisioning Notice**: Follow the free-tier settings below (`plan: free` on Render, Hobby tier on Vercel). Do not upgrade to paid plans without explicit project-owner approval.

---

## 1. Architecture Overview (Vercel + Render + PostgreSQL)

```text
Browser (HTTPS)
   │
   ├── https://<your-app>.vercel.app/*            ──► Vercel Static SPA (frontend/dist)
   │
   └── https://<your-app>.vercel.app/api/*        ──► Vercel Rewrite Proxy (frontend/vercel.json)
                                                         │  (forwards Cookie, X-CSRF-Token, body, query)
                                                         ▼
                                                  Render Python Web Service (backend/)
                                                  FastAPI + Uvicorn + SQLAlchemy 2.0 + Alembic
                                                         │
                                                         ├──► Render PostgreSQL (Internal DATABASE_URL)
                                                         └──► Google Gemini API (GEMINI_API_KEY)
```

Because `frontend/vercel.json` proxies `/api/:path*` on the same origin (`https://<your-app>.vercel.app/api/...`), the browser sends **first-party same-origin requests**:
- `reclaim_session` (`HttpOnly; Secure; SameSite=Lax`) and `reclaim_csrf` (`Secure; SameSite=Lax`) cookies work without cross-site cookie blocking.
- `Cache-Control: private, no-store, max-age=0` and `Vary: Cookie` ensure Vercel's edge never caches authenticated API responses.
- Frontend SPA routes (`/dashboard`, `/report/lost`, `/matches`, `/claims`, `/settings`, etc.) refresh cleanly via the fallback rule placed **after** `/api/:path*`.

---

## 2. Option A — One-Click Render Blueprint (`render.yaml`)

The repository includes a complete Blueprint at [render.yaml](render.yaml) that provisions a free-tier PostgreSQL database (`reclaim-ai-db`) and Python Web Service (`reclaim-ai-api`) in the `oregon` region:

1. Push your repository to GitHub (`RahulKiran-pro/reclaim-ai` or your fork).
2. In the **Render Dashboard**, click **New + -> Blueprint**.
3. Connect your GitHub repository and select the branch (`main`).
4. When prompted for `sync: false` environment variables:
   - `GEMINI_API_KEY`: Your Google Gemini API key (or leave empty temporarily to verify deterministic fallback mode).
   - `CORS_ORIGINS`: Your Vercel production URL, e.g. `https://reclaim-ai.vercel.app` (never `*`).
5. Click **Apply**. Render creates `reclaim-ai-db`, wires its **Internal Database URL** into `DATABASE_URL`, auto-generates a strong `SESSION_SECRET`, runs `alembic upgrade head`, and starts Uvicorn.

---

## 3. Option B — Manual Render PostgreSQL & Web Service Setup

### Step 3.1: Database Option 1 — Render PostgreSQL (Free)

1. In Render Dashboard: **New + -> PostgreSQL**.
2. Settings:
   - **Name**: `reclaim-ai-db`
   - **Database**: `reclaim_ai`
   - **User**: `reclaim_ai`
   - **Region**: Same region as your Web Service (e.g., `Oregon (US West)`).
   - **Instance Type**: `Free` (`$0/month`).
3. After provisioning, copy the **Internal Database URL** (starts with `postgres://...` or `postgresql://...`). Use the **Internal** URL for the Render Web Service so traffic stays on Render's private network.

### Step 3.1b: Database Option 2 — Supabase PostgreSQL (Free, No 90-Day Expiry)

1. In Supabase Dashboard, create a project in the region closest to your Render Web Service (e.g. `us-west-1` for Oregon).
2. Click **Connect** -> **Connection String** -> **URI** and switch **Method** to **Session pooler** (port `5432`).
   - **Important**: Render Web Services connect over outbound **IPv4**, while Supabase's *Direct connection* (`db.<ref>.supabase.co`) is IPv6-only by default. Also avoid *Transaction pooler* (`:6543`), which interferes with Alembic and `psycopg` prepared statements. Always use **Session pooler** (`:5432`).
3. Append `?sslmode=require` to the URI:
   ```text
   postgresql://postgres.<project-ref>:<your-db-password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require
   ```
4. Migration `0002_enable_rls_defense_in_depth` automatically enables Row Level Security on all `public` tables and revokes `anon`/`authenticated` Data API privileges so private fields remain isolated from PostgREST.

### Step 3.2: Create Render Web Service

1. In Render Dashboard: **New + -> Web Service** -> select your GitHub repo.
2. Configure exact build & runtime settings:
   - **Name**: `reclaim-ai-api`
   - **Region**: Same region as `reclaim-ai-db` (e.g., `Oregon (US West)`)
   - **Branch**: `main`
   - **Root Directory**: `backend`
   - **Runtime**: `Python 3`
   - **Build Command**:
     ```bash
     pip install -r requirements.txt
     ```
   - **Start Command**:
     ```bash
     alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips='*'
     ```
   - **Health Check Path**: `/health`
   - **Instance Type**: `Free`

### Step 3.3: Render Backend Environment Variables

Set these in **Render -> Service -> Environment**:

| Variable | Value / Notes | Secret? |
|---|---|---|
| `PYTHON_VERSION` | `3.12.8` | No |
| `APP_ENV` | `production` | No |
| `LOG_LEVEL` | `INFO` | No |
| `STORAGE_BACKEND` | `postgres` (required; production rejects `memory`) | No |
| `DATABASE_URL` | Render **Internal Database URL** (`postgres://...` auto-normalized to `postgresql+psycopg://...`) | **Yes** |
| `DB_POOL_SIZE` | `5` | No |
| `DB_MAX_OVERFLOW` | `5` | No |
| `DB_POOL_RECYCLE` | `1800` | No |
| `SESSION_SECRET` | Strong random secret (`>= 32` chars, e.g. `python3 -c "import secrets; print(secrets.token_urlsafe(48))"`) | **Yes** |
| `SESSION_TTL_HOURS` | `72` | No |
| `GEMINI_API_KEY` | Your Google AI Studio Gemini API key | **Yes** |
| `GEMINI_MODEL` | `gemini-2.5-flash` | No |
| `GEMINI_EMBEDDING_MODEL` | `gemini-embedding-001` | No |
| `CORS_ORIGINS` | `https://<your-vercel-domain>.vercel.app` (comma-separated if multiple; never `*`) | No |
| `MAX_UPLOAD_MB` | `4` (keeps uploads safely below Vercel's 4.5 MB rewrite body limit) | No |
| `AI_TIMEOUT_SECONDS` | `30` | No |

Note the assigned Render URL (for example, `https://reclaim-ai-api.onrender.com`).

---

## 4. Database Migration Commands (Alembic)

Render runs `alembic upgrade head` automatically on every deploy via the Start Command. To run or inspect migrations manually (for example, from Render Shell or locally against an **External Database URL**):

```bash
cd backend

# Apply all migrations up to latest revision
alembic upgrade head

# Check current applied revision
alembic current

# View migration history
alembic history --verbose

# Roll back initial schema (destructive — drops tables; testing only)
alembic downgrade base
```

If connecting from your local machine to Render PostgreSQL's **External** URL, append `?sslmode=require` if not already included:
```powershell
$env:DATABASE_URL = "postgresql://user:pass@dpg-xxxx.oregon-postgres.render.com/reclaim_ai?sslmode=require"
cd backend
.\.venv\Scripts\python.exe -m alembic upgrade head
```

---

## 5. Vercel Frontend Setup & API Proxy Configuration

### Step 5.1: Update Backend Host in `frontend/vercel.json`

Verify [frontend/vercel.json](frontend/vercel.json) points `/api/:path*`, `/health`, and `/ready` to your exact Render Web Service HTTPS URL:

```json
{
  "$schema": "https://openapi.vercel.sh/vercel.json",
  "framework": "vite",
  "installCommand": "npm ci",
  "buildCommand": "npm run build",
  "outputDirectory": "dist",
  "rewrites": [
    {
      "source": "/api/:path*",
      "destination": "https://reclaim-ai-api.onrender.com/api/:path*"
    },
    {
      "source": "/health",
      "destination": "https://reclaim-ai-api.onrender.com/health"
    },
    {
      "source": "/ready",
      "destination": "https://reclaim-ai-api.onrender.com/ready"
    },
    {
      "source": "/(.*)",
      "destination": "/index.html"
    }
  ]
}
```

If Render assigns a suffix to your service name (such as `reclaim-ai-api-12ab.onrender.com`), update the three `destination` URLs in [frontend/vercel.json](frontend/vercel.json) and push to `main`.

> **Important**: Keep the `/api/:path*` rewrite **before** `/(.*) -> /index.html` so API calls are never swallowed by the SPA fallback.

### Step 5.2: Create the Vercel Project

1. In the **Vercel Dashboard**, click **Add New... -> Project** and import your GitHub repository.
2. Configure exact Project Settings:
   - **Framework Preset**: `Vite`
   - **Root Directory**: `frontend`
   - **Install Command**: `npm ci`
   - **Build Command**: `npm run build`
   - **Output Directory**: `dist`
3. **Environment Variables**: Leave empty (no `VITE_*` secrets needed; **never** expose `DATABASE_URL`, `GEMINI_API_KEY`, or `SESSION_SECRET` in Vercel/frontend environment variables).
4. Click **Deploy**.
5. Copy the resulting `https://<your-app>.vercel.app` URL and ensure `CORS_ORIGINS` on Render matches it exactly (add any custom domain comma-separated).

---

## 6. Post-Deployment Verification Checklist

Run these checks after both Render and Vercel finish deploying:

1. **Direct Render Health & Readiness**:
   ```bash
   curl -fsS https://<your-render-service>.onrender.com/health
   # Expected: {"status":"ok","service":"reclaim-ai"}

   curl -fsS https://<your-render-service>.onrender.com/ready
   # Expected: {"status":"ready","storage_backend":"postgres","database":"connected","gemini_configured":true,"provider_status":"live_gemini","app_env":"production"}
   ```

2. **Vercel Proxy Health & Headers**:
   ```bash
   curl -i -fsS https://<your-app>.vercel.app/ready
   # Confirm HTTP 200 and "Cache-Control: private, no-store, max-age=0"
   ```

3. **End-to-End Browser Verification**:
   - Open `https://<your-app>.vercel.app`.
   - Verify DevTools Network shows `POST /api/v1/session` returning `200` with `Set-Cookie: reclaim_session=...; HttpOnly; Secure; SameSite=Lax` and `reclaim_csrf=...`.
   - Load the **6-Scenario Demo** and verify live Gemini status badge.
   - Upload a test photo (`POST /api/v1/media`), create a Lost report and Found report (in a second incognito window), verify cross-session match, submit an ownership claim, approve & confirm recovery as the finder, and verify `/api/v1/media/<id>` loads properly.
   - Refresh the browser directly on `/dashboard`, `/matches`, and `/claims` to confirm SPA fallback routing works.
   - Restart/redeploy the Render service and refresh the page to confirm PostgreSQL persistence survives restarts.

---

## 7. Free-Tier Limitations

- **Render Free Web Service**: Spins down after ~15 minutes of inactivity; the first request after idle experiences a ~30–50 second cold start. If Vercel's proxy times out on the very first cold-start request, retry once after Render wakes up.
- **Render Free PostgreSQL**: Limited to 256 MB RAM, 1 GB storage, low connection cap (hence `DB_POOL_SIZE=5`, `DB_MAX_OVERFLOW=5`), and expires 90 days after creation on Render's free tier unless upgraded or recreated.
- **Vercel Hobby Tier**: Edge/rewrite request payloads are capped around **4.5 MB** (`MAX_UPLOAD_MB=4` in `render.yaml` ensures image uploads remain below this limit; backend Pillow sanitization still compresses stored images below 500 KB).
- **Gemini Free Tier**: Subject to RPM/TPM quotas; if upstream quota is exceeded, Reclaim AI transparently surfaces `provider_unavailable` and continues operating via deterministic fallback without corrupting cached live embeddings.

---

## 8. Troubleshooting

| Symptom | Likely Cause | Resolution |
|---|---|---|
| `502` / `504` on first `/api/v1/session` call | Render free Web Service waking from spin-down | Wait ~30–50 s and refresh; ping `/health` first during demos |
| `404` JSON or HTML returned for `/api/*` | Wrong Render hostname in `frontend/vercel.json` or SPA rule placed first | Verify Render URL in [frontend/vercel.json](frontend/vercel.json) and keep `/api/:path*` above `/(.*)` |
| `401 Missing session cookie` on every request | `COOKIE_SECURE=true` accessed over non-HTTPS, or mismatched proxy domain | Always access via `https://<your-app>.vercel.app` using relative `/api/*` proxy |
| `403 Invalid or missing CSRF token` | Cross-origin call blocked cookie or stale tab | Ensure browser uses Vercel same-origin proxy (`/api/*`), not direct cross-origin Render URLs |
| `503 unready` on `/ready` | `DATABASE_URL` incorrect or Render DB in different region | Verify Internal Database URL in Render env vars and ensure DB & Web Service share the same region |
| `413 Payload Too Large` on photo upload | Image exceeds `MAX_UPLOAD_MB` (`4` MB) or Vercel 4.5 MB cap | Upload images `<= 4` MB |
| Startup crash: `STORAGE_BACKEND=memory prohibited` | `APP_ENV=production` without `STORAGE_BACKEND=postgres` | Set `STORAGE_BACKEND=postgres` and `DATABASE_URL` in Render |
