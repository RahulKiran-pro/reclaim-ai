# Reclaim AI — Hackathon Evaluation Mapping

This document maps all six PromptWars Hackathon evaluation criteria directly to verified files, automated tests, and observed measurements.

## 1. Code Quality

- **Modular Repository & Service Separation**:
  - Public vs owner projections: `backend/app/models/domain.py` (`to_public`, `to_owner`) and `backend/app/schemas/api.py`
  - Repository interfaces & backends: `backend/app/repositories/base.py`, `memory.py`, `firestore.py`, `postgres.py` (plus SQLAlchemy 2.0 ORM & Alembic in `backend/app/db/` and `backend/alembic/`)
  - Services: `backend/app/services/{ai,matching,investigation,verification,detective,notifications,demo}/`
  - Dependency container: `backend/app/api/deps.py`
  - Dual production deployments: Vercel + Render + PostgreSQL (`render.yaml`, `frontend/vercel.json`, `VERCEL_RENDER_DEPLOYMENT.md`) and Google Cloud Run + Firestore (`Dockerfile`, `DEPLOYMENT.md`)
- **Strict Static Analysis**:
  - Backend: `ruff check app tests` (`All checks passed!`)
  - Frontend: `tsc --noEmit` (`0` errors) and `eslint .` (`0` errors, `0` warnings)

## 2. Security

- **Signed HttpOnly Session Cookies + CSRF**: `backend/app/core/security.py`, `backend/app/api/deps.py`, `backend/app/api/v1/session.py`
- **Salted Scrypt Verification Hashing**: `hash_verification_answer` & `verify_verification_answer` in `backend/app/core/security.py`
- **BOLA & Unauthorized Recovery Prevention**: Verified across independent sessions in `backend/tests/security/test_security_boundaries.py`, `backend/tests/unit/test_ai_hardening.py`, and two-context Playwright E2E `e2e/tests/reclaim-workflow.spec.ts`
- **Safe Bounded Image Processing**: Magic format allowlist, `MAX_IMAGE_PIXELS`, EXIF stripping, and progressive compression `< 500 KB` (`< 900 KB` Firestore doc cap) in `backend/app/core/security.py` and `backend/app/repositories/firestore.py`
- **Prompt Injection & Secret Redaction**: `<untrusted_*>` delimiters in `security.py` & `gemini_provider.py`; log redaction in `logging.py`
- **Production Dependency Audit**: `npm audit --omit=dev` -> `0 vulnerabilities` (upgraded `zod` to `^4.6.7` resolving `GHSA-mrhx-c7xc-m3w5`)
- **Threat Model**: `SECURITY.md`

## 3. Efficiency

- **Input-Hash + Model-ID Caching (Without Fallback Shadowing)**: `AIService` in `backend/app/services/ai/service.py`
- **Cross-Model Embedding Guard & Auto-Upgrade**: `evaluate_match` (`scorer.py`) & `AIService.get_or_create_report_embedding` (`service.py`)
- **Bounded Candidate Retrieval & Firestore Index Overrides**: `max_candidates_to_retrieve` (`agents.py`) and `scripts/firestore.indexes.json` (`content_b64` / `vector` index exemptions)
- **Scale Measurements**: Verified at 40, 100, and 500 candidates in `scripts/measure_perf.py` (warm bounded investigation remains ~8.6–18.2 ms)
- **Lazy Frontend Route Splitting**: `React.lazy` in `frontend/src/App.tsx`

## 4. Testing

- **Backend Suite**: `34 passed` (`91%` overall coverage; `postgres.py` `86%`, `db/models.py` `100%`, `firestore.py` `84%`), verified against PostgreSQL 18 + Alembic (`upgrade head` -> `downgrade base` -> `upgrade head`), plus opt-in `live_gemini` and `firestore_emulator` smoke tests
- **Frontend Suite**: `6 passed` in Vitest + RTL covering validation, upload errors, AI provider unavailable banners, filtering, claims/recovery, dialogs, and theme switching
- **E2E Suite**: `2 passed` (`32.1s`) in Playwright Chromium covering two-session cross-user recovery and 9-route dark/light/mobile accessibility checks

## 5. Accessibility

- **Verified 9-Route Chromium `axe-core` Scans**: Zero critical or serious violations across `/`, `/dashboard`, `/report/lost`, `/report/found`, `/investigations`, `/matches`, `/detective`, `/claims`, and `/settings` in Dark desktop, Light desktop, and Mobile (`390x844`) viewports (`e2e/tests/reclaim-workflow.spec.ts`)
- **Semantic Landmarks, Contrast, Screen-Reader Chart Summary, Reduced Motion**: `AppShell.tsx`, `Primitives.tsx`, `DashboardPage.tsx`, `index.css`

## 6. Problem Statement Alignment

- **Complete Recovery Workflow**: Report -> Analyze -> Investigate -> Match -> Verify -> Recover (`frontend/src/pages/*`, `backend/app/api/v1/*`)
- **Bounded 5-Agent Investigation Pipeline**: `EvidenceAnalystAgent`, `SemanticSearchSpecialistAgent`, `MatchingDetectiveAgent`, `EvidenceExplainerAgent`, `VerificationGuardianAgent`
- **Synthetic Ranking Metrics (`scripts/evaluate_matching.py`)**: `Precision@1 = 1.00`, `Recall@3 = 1.00`, `MRR = 1.00` (with explicit limitations disclosed)
- **Isolated 6-Scenario Demo**: `backend/app/services/demo/seeder.py`
