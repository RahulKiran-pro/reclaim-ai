# Reclaim AI — Autonomous Multimodal Lost & Found Detective

> **Lost doesn't mean gone.**

Reclaim AI is an autonomous, security-first lost-and-found investigation platform built for the **PromptWars Hackathon**. It replaces fragmented text boards and fraud-prone manual handoffs with multimodal evidence extraction, semantic embeddings, a bounded 5-agent investigation pipeline, explainable hybrid scoring with contradiction penalties, privacy-preserving secret verification, and a retrieval-grounded conversational detective.

---

## Problem Statement & Unique Solution

Traditional lost-and-found workflows suffer from vague item descriptions, disconnected lost/found posts, manual searching, false ownership claims, and privacy leaks.

**Reclaim AI** executes an auditable end-to-end recovery lifecycle (`Report -> Analyze -> Investigate -> Match -> Verify -> Recover`):

1. **Multimodal Evidence Extraction**: Extracts structured evidence (`category`, `brand`, `model`, `primary_color`, `secondary_colors`, `material`, `shape`, `distinctive_features`, `visible_markings`, `condition`, `uncertain_attributes`) from uploaded photos and descriptions via the official Google GenAI SDK (`google-genai`). Uploaded images are EXIF-stripped and bounded under 500 KB (well within Firestore's 1 MiB document cap).
2. **Transparent Three-State Provider Visibility**: The UI explicitly distinguishes:
   - **Live Gemini** (`GEMINI_API_KEY` active & live call succeeded)
   - **Deterministic Fallback** (unconfigured offline mode using NLP heuristics, Pillow center-crop RGB extraction, and 256-dim hashed feature vectors)
   - **Provider Unavailable** (configured live call failed/timed out/hit quota, transparently falling back without shadowing future live inference or mixing embedding spaces)
3. **Bounded 5-Agent Investigation Engine**:
   - **Agent 1 — Evidence Analyst**: Normalizes attributes and flags missing/uncertain clues.
   - **Agent 2 — Semantic Search Specialist**: Retrieves/upgrades cached embeddings for the active model and fetches bounded opposite-type candidates.
   - **Agent 3 — Matching Detective**: Runs deterministic hybrid scoring, blocks cross-model embedding comparisons, detects contradictions, dampens sparse reports, and ranks candidates.
   - **Agent 4 — Evidence Explainer**: Synthesizes human-readable summaries strictly from actual evidence signals.
   - **Agent 5 — Verification Guardian**: Audits undisclosed verification readiness and active claim safety.
4. **Explainable Hybrid Matching Algorithm**:
   - `35%` Semantic vector cosine similarity (null/zero/mismatched-model safe)
   - `30%` Visual attribute alignment (category, color families, brand, material, shape, condition)
   - `15%` Geographical proximity (Haversine distance + coarse location text fallback)
   - `10%` Temporal compatibility (penalizes impossible found-before-lost timelines)
   - `10%` Distinctive features & markings
   - Contradiction penalties + evidence-coverage dampening prevent sparse clues from inflating similarity scores.
5. **Privacy-Preserving Ownership Verification**:
   - Public views strip `confidential_details`, `private_contact`, exact coordinates, and expected answers.
   - Finder verification answers are normalized and salted-`scrypt` hashed (`hmac.compare_digest`), guarded by brute-force lockouts (`429` + security alert), and **always require authorized human finder review** before transactional recovery.

---

## Architecture

```text
RECLAIM-AI/
├── frontend/                 # React 18 + TypeScript (strict) + Vite + Tailwind CSS v4 + TanStack Query + Recharts + Zod v4 + vercel.json
├── backend/                  # Python 3.12 + FastAPI + Pydantic v2 + SQLAlchemy 2.0 + psycopg + Alembic + google-genai + Firestore
├── e2e/                      # Playwright Chromium + @axe-core/playwright (2-session recovery + 9-route dark/light/mobile A11y)
├── docs/EVALUATION.md        # Evidence mapping across all 6 hackathon criteria
├── scripts/                  # Dev, build, perf scale benchmark, matching evaluation, GCP setup, Cloud Run source deploy, Firestore indexes
├── render.yaml               # Render Blueprint (Free PostgreSQL + Python Web Service with Alembic migrations)
├── .github/workflows/ci.yml  # Backend, PostgreSQL migration/integration & Frontend CI pipeline
├── Dockerfile                # Multi-stage single container (compiled React SPA + FastAPI, non-root user)
├── .gcloudignore             # Excludes .venv, node_modules, .env, caches, credentials from Cloud Build uploads
├── ARCHITECTURE.md
├── SECURITY.md
├── TESTING.md
├── DEPLOYMENT.md             # Google Cloud Run + Firestore deployment guide
└── VERCEL_RENDER_DEPLOYMENT.md # Vercel + Render + PostgreSQL deployment guide
```

---

## Local Setup & Configuring `GEMINI_API_KEY` Safely

### 1. Run Locally (Deterministic Fallback Mode — Zero Keys Required)

```powershell
# Terminal 1 — Backend (Python 3.12)
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8080 --reload

# Terminal 2 — Frontend (Vite)
cd frontend
npm run dev
```

Or serve the compiled SPA directly through FastAPI (`cd frontend && npm run build`, then start Uvicorn on `http://127.0.0.1:8080`).

### 2. Enable Live Gemini Locally (Without Committing Secrets)

1. Copy `.env.example` to `.env` (`.env` is excluded by `.gitignore`, `.dockerignore`, and `.gcloudignore`).
2. Set `GEMINI_API_KEY` inside your local `.env` or current shell session (`$env:GEMINI_API_KEY` in PowerShell / `export GEMINI_API_KEY` in bash) — never commit API keys to Git or share them in chat.
3. Verify live inference with the dedicated smoke test:

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -m live_gemini -vv
```

---

## Interactive 6-Scenario Evaluator Demo

Click **Interactive Demo** on `/` or **Load 6-Scenario Demo** in the sidebar (`POST /api/v1/demo`) to initialize an isolated, session-scoped workspace containing:

1. Lost Black Peak Design Backpack & Matching Found Backpack
2. Similar Navy Canvas Herschel Backpack with contradictory brand/material/features
3. Lost Silver Sony Earbuds & Matching Found Charging Case
4. Incompatible Location (>400 km) & Impossible Timeline Candidate (found before lost)
5. Rejected Incorrect Ownership Claim
6. Verified & Authorized Recovery Completed (Hydro Flask)

All scores and rankings are calculated dynamically by the live matching pipeline.

---

## Actual Test & Benchmark Results

### Automated Checks

- **Backend Ruff Lint (`ruff check app tests alembic`)**: `All checks passed!`
- **Backend Pytest + PostgreSQL (`pytest --cov=app --cov-report=term-missing -m "not live_gemini and not firestore_emulator"`)**: `34 passed, 2 deselected` (`live_gemini`, `firestore_emulator`), **91%** total backend code coverage (`postgres.py` **86%**, `db/models.py` **100%**, `firestore.py` **84%**), verified against PostgreSQL 18 + Alembic (`upgrade head` -> `downgrade base` -> `upgrade head`).
- **Frontend TypeScript (`npm run typecheck`)**: `0` errors.
- **Frontend ESLint + jsx-a11y (`npm run lint`)**: `0` errors, `0` warnings.
- **Frontend Production Audit (`npm audit --omit=dev`)**: `0` vulnerabilities.
- **Frontend Vitest (`npm test`)**: `6 passed (6)`.
- **Frontend Production Build (`npm run build`)**: Built cleanly in `4.45s`.
- **Playwright E2E + Chromium `@axe-core/playwright` (`npx playwright test`)**: `2 passed` (`32.1s`), covering two-session cross-user recovery plus **0 critical/serious WCAG AA violations** across all 9 routes in Dark, Light, and Mobile (`390x844`) viewports.

### Synthetic Matching Evaluation (`scripts/evaluate_matching.py`)

Measured on `4` labeled synthetic queries (`12` total query-candidate pairs across true matches, wrong brands, lookalikes, >500 km locations, impossible timelines, and sparse reports):
- `Precision@1: 1.00 | Recall@3: 1.00 | MRR: 1.00`
- *Limitation*: Synthetic dataset metrics verify deterministic ranking logic under controlled scenarios and do not represent real-world recovery accuracy.

### Performance Measurements (`scripts/measure_perf.py`, Deterministic Fallback + In-Memory)

- `DB=40` (`bounded_scanned=40`): cold `21.49 ms`, warm `8.56 ms`, raw 40 pairs `2.16 ms`
- `DB=100` (`bounded_scanned=40`): cold `15.88 ms`, warm `12.20 ms`, raw 100 pairs `5.22 ms`
- `DB=500` (`bounded_scanned=40`): cold `32.98 ms`, warm `18.15 ms`, raw 500 pairs `25.96 ms`
- ASGI Endpoint Latency: `POST /api/v1/demo` `941.56 ms` (includes scrypt hashing, Pillow rendering, and 3 investigations), `GET /api/v1/dashboard` `6.22 ms`, `GET /api/v1/matches` `3.59 ms`.

---

## Production Deployments

Reclaim AI supports two production deployment topologies (plus `memory` strictly for local development & testing):

1. **Vercel + Render + PostgreSQL** (`STORAGE_BACKEND=postgres`):
   - Frontend hosted on **Vercel** (`frontend/vercel.json`) with same-origin `/api/:path*` proxy rewrites before SPA fallback, forwarding cookies, CSRF headers, and image uploads cleanly while disabling shared caching on `/api/*`.
   - Backend hosted on **Render Web Service** (`render.yaml`, `alembic upgrade head && uvicorn app.main:app ...`) backed by **Render PostgreSQL** via SQLAlchemy 2.0, `psycopg`, and Alembic migrations.
   - See [VERCEL_RENDER_DEPLOYMENT.md](VERCEL_RENDER_DEPLOYMENT.md) for full setup, migration, and troubleshooting instructions.
2. **Google Cloud Run + Firestore** (`STORAGE_BACKEND=firestore`):
   - Single non-root container (`Dockerfile`) serving the compiled React SPA and FastAPI API with Google Cloud Firestore persistence.
   - See [DEPLOYMENT.md](DEPLOYMENT.md) for exact copy-paste Google Cloud Shell commands using `gcloud run deploy reclaim-ai --source .`.

---

## Known Limitations

- Live Gemini API inference (`live_gemini`) and live/emulated GCP Firestore (`firestore_emulator`) were not executed against live cloud services locally because `GEMINI_API_KEY`, `FIRESTORE_EMULATOR_HOST`, `docker`, and `gcloud` CLI are absent on this workstation.
- Frontend devDependencies include `vitest@^3.2.7` (`@vitest/mocker` dev-only moderate advisory); production dependencies (`npm audit --omit=dev`) have `0` vulnerabilities.
- Media blobs are capped under 500 KB JPEG base64 inside the `media` collection (with `content_b64` excluded from Firestore indexing) rather than external Cloud Storage signed URLs.

## License

[MIT](LICENSE)
