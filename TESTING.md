# Reclaim AI — Testing, Evaluation & Verification Results

## 1. Automated Test Layers

| Layer | Framework / Tools | Scope | Command |
|---|---|---|---|
| **Backend Unit & Repository Tests** | Pytest + NumPy + Pillow + Fake AsyncFirestore | Hybrid weights, cosine edge cases, Haversine, contradiction penalties, sparse dampening, cross-model embedding guard, scrypt hashing, EXIF strip, <500 KB image compression, AI mode/cache separation, Firestore CRUD/queries/transactions/1 MiB cap | `backend\.venv\Scripts\python.exe -m pytest tests/unit -m "not live_gemini and not firestore_emulator"` |
| **Backend Integration Tests** | Pytest + FastAPI ASGI | Session lifecycle, media upload, `/analysis`, lost/found creation, 5-agent trace, two-session claim/review/recovery, 6-scenario demo, AI Detective | `backend\.venv\Scripts\python.exe -m pytest tests/integration` |
| **Backend Security Tests** | Pytest + FastAPI ASGI | BOLA cross-user access, private field stripping, demo isolation, unauthorized self-approval & recovery (`403`), duplicate claim (`409`), brute-force lockout (`429`), CSRF (`403`), bad uploads (`422`), prompt injection | `backend\.venv\Scripts\python.exe -m pytest tests/security` |
| **Optional Live Cloud Tests** | Pytest (`live_gemini`, `firestore_emulator`) | Live Gemini SDK roundtrip & Firestore emulator CRUD (skipped when env vars are unset) | `backend\.venv\Scripts\python.exe -m pytest -m live_gemini` |
| **Frontend Unit & A11y Tests** | Vitest + RTL + `axe-core` | Report validation, image upload error, AI `provider_unavailable` state, Match filtering, claim validation, approve/recover actions, API errors, theme toggle, deletion dialog | `cd frontend && npm test` |
| **End-to-End Browser & A11y** | Playwright (Chromium) + `@axe-core/playwright` | Two-session cross-user recovery workflow + all 9 routes scanned in Dark, Light, and Mobile (`390x844`) viewports + keyboard focus | `cd e2e && npx playwright test` |

## 2. Observed Results (Latest Run)

- **Backend Ruff Lint**: `All checks passed!`
- **Backend Pytest**: `28 passed, 2 deselected` (`live_gemini`, `firestore_emulator`) in `5.96s`
- **Backend Code Coverage**: **91%** total (`3146` statements, `287` missed; `firestore.py` **84%**, `memory.py` **93%**, `scorer.py` **92%**, `explainer.py` **97%**, `orchestrator.py` **92%**, `agents.py` **91%**, `ai/service.py` **97%**, `claim_service.py` **84%**, `security.py` **85%**)
- **Frontend TypeScript (`tsc --noEmit`)**: Passed (`0` errors)
- **Frontend ESLint + jsx-a11y**: Passed (`0` errors, `0` warnings)
- **Frontend Production Dependency Audit (`npm audit --omit=dev`)**: `0` vulnerabilities
- **Frontend Vitest**: `6 passed (6)` in `3.52s`
- **Frontend Production Build**: Passed in `3.01s`
- **Playwright E2E + Chromium `@axe-core/playwright`**: `2 passed` (`30.2s`), `0` critical/serious violations across all 9 routes in Dark, Light, and Mobile (`390x844`) viewports

## 3. Synthetic Matching Evaluation (`scripts/evaluate_matching.py`)

- Dataset: 4 labeled query groups (`Peak Design Backpack`, `Sony Silver Earbuds`, `Bellroy Leather Wallet`, `Hydro Flask Bottle`) evaluated against true matches, wrong brands, category mismatches, >500 km locations, impossible found-before-lost timestamps, and sparse reports.
- Results: `Precision@1 = 1.00`, `Recall@3 = 1.00`, `MRR = 1.00`.
- Limitations: Controlled synthetic dataset designed to validate deterministic scoring/penalty ordering; not empirical real-world recovery accuracy.

## 4. Scale Performance Measurements (`scripts/measure_perf.py`)

- Environment: Local Windows workstation, Python 3.12.13, deterministic fallback + in-memory repositories (does not include remote Gemini API or Cloud Firestore network latency).
- `DB=40` (`bounded_scanned=40`): cold `21.49 ms`, warm `8.56 ms`, raw 40 pairs `2.16 ms`
- `DB=100` (`bounded_scanned=40`): cold `15.88 ms`, warm `12.20 ms`, raw 100 pairs `5.22 ms`
- `DB=500` (`bounded_scanned=40`): cold `32.98 ms`, warm `18.15 ms`, raw 500 pairs `25.96 ms`
- ASGI API Latency: `POST /api/v1/demo` `941.56 ms`, `GET /api/v1/dashboard` `6.22 ms`, `GET /api/v1/matches` `3.59 ms`
