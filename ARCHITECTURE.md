# Reclaim AI — System Architecture

## 1. Overview

Reclaim AI is a modular monorepo combining a React + TypeScript investigation interface with a Python 3.12 FastAPI backend, designed to deploy as a single container on Google Cloud Run backed by Cloud Firestore and Google Gemini.

```text
+-----------------------------------------------------------------------+
|                       Single Cloud Run Container                      |
|                                                                       |
|  +-----------------------------+    +------------------------------+  |
|  |   Compiled React SPA        |    |   FastAPI REST API (/api/v1) |  |
|  |   (frontend/dist)           |--->|   + Security Middleware      |  |
|  |   React 18 + TS + Tailwind  |    |   + Signed Cookie & CSRF     |  |
|  +-----------------------------+    +--------------+---------------+  |
|                                                    |                  |
|                     +------------------------------+---------------+  |
|                     |                              |               |  |
|                     v                              v               |  |
|        +-------------------------+    +-------------------------+  |  |
|        |  5-Agent Investigation  |    |   Claim & Verification  |  |  |
|        |  Orchestrator           |    |   Guardian Service      |  |  |
|        |  1. Evidence Analyst    |    |   - Salted scrypt hash  |  |  |
|        |  2. Semantic Search     |    |   - Attempt rate limits |  |  |
|        |  3. Matching Detective  |    |   - Human authorization |  |  |
|        |  4. Evidence Explainer  |    |   - Atomic recovery tx  |  |  |
|        |  5. Verif. Guardian     |    +------------+------------+  |  |
|        +------------+------------+                 |               |  |
|                     |                              |               |  |
|         +-----------+-----------+                  |               |  |
|         v                       v                  v               |  |
|  +--------------+      +----------------+   +-------------------+  |  |
|  | Hybrid Scorer|      | AI Service     |   | Repository Layer  |  |  |
|  | 35% Semantic |      | (Cached)       |   | - Firestore (Prod)|  |  |
|  | 30% Visual   |      | - Gemini SDK   |   | - Memory (Dev/Tst)|  |  |
|  | 15% Geo      |      | - Deterministic|   +-------------------+  |  |
|  | 10% Temporal |      |   Fallback     |                          |  |
|  | 10% Distinct |      +----------------+                          |  |
|  +--------------+                                                  |  |
+-----------------------------------------------------------------------+
```

## 2. Layered Backend Design (`backend/app/`)

- **`core/`**:
  - `config.py`: Pydantic-validated settings (`Settings`). Fails startup if matching weights do not sum to `1.0`, or if `APP_ENV=production` is paired with `STORAGE_BACKEND=memory`, missing `GOOGLE_CLOUD_PROJECT`, weak `SESSION_SECRET`, or wildcard CORS.
  - `security.py`: HMAC-SHA256 signed expiring session tokens, CSRF token helpers, salted `scrypt` verification secret hashing/checking (`hmac.compare_digest`), Pillow image verification + EXIF/metadata removal + JPEG re-encoding, and XML prompt-injection delimiting.
  - `logging.py`: JSON structured logs with per-request `request_id` contextvar and recursive credential/secret redaction.
  - `rate_limit.py` & `exceptions.py`: Repository-backed fixed-window rate limiting and normalized error envelopes (`ErrorResponse`).
- **`models/domain.py` & `schemas/api.py`**:
  - Strictly separates internal `ReportRecord` (containing `confidential_details`, `private_contact`, `latitude`/`longitude`, and `verification_questions` with `answer_hash`) from `PublicReportResponse` (no private fields, no secret answers, no raw owner session ID) and `OwnerReportResponse`.
- **`repositories/`**:
  - `base.py`: Abstract repository interfaces (`SessionRepository`, `MediaRepository`, `ReportRepository`, `EvidenceCacheRepository`, `EmbeddingRepository`, `InvestigationRepository`, `MatchRepository`, `ClaimRepository`, `NotificationRepository`, `AuditEventRepository`, `RateLimitRepository`).
  - `firestore.py`: Production Google Cloud Firestore implementation using `AsyncClient`, composite indexed queries, pagination, and `@async_transactional` claim review/recovery/rate-limit updates.
  - `memory.py`: Async-locked in-memory implementation strictly for local development and automated testing.
- **`services/`**:
  - `ai/`: `GeminiAIProvider` (official `google-genai` SDK with `GenerateContentConfig(response_schema=...)`, `types.Part.from_bytes(...)`, `embed_content`, configured timeouts, jittered retries) + `FallbackAIProvider` (NLP entity extraction, Pillow RGB color estimation, deterministic 256-dim L2-normalized feature-hashing embeddings) + `AIService` persistent input-hash + model-id cache.
  - `matching/`: Deterministic `evaluate_match` scorer and grounded `build_grounded_explanation`.
  - `investigation/`: `InvestigationOrchestrator` executing and persisting step traces across all 5 modular agents.
  - `verification/`: `ClaimVerificationService` handling salted answer checks, brute-force lockouts, duplicate claim blocking, human finder approval, and transactional recovery.
  - `detective/`: `ReclaimDetectiveService` grounding conversational responses in authorized session case records.
  - `demo/`: `DemoSeederService` creating isolated, session-scoped 6-scenario datasets evaluated through the real pipeline.

## 3. Frontend Architecture (`frontend/src/`)

- **Route-level lazy loading** in `App.tsx` via `React.lazy` + `Suspense`.
- **TanStack Query** (`@tanstack/react-query`) manages caching and invalidation across Dashboard, Reports, Investigations, Match Explorer, Claims, and Notifications.
- **Theme Engine** (`useTheme.tsx`) persists `dark`/`light` selection in `localStorage` and drives CSS custom properties in `index.css` matching the Reclaim AI palette.
- **Session & CSRF Client** (`services/api.ts`, `useSession.tsx`) bootstraps HttpOnly session cookies via `POST /api/v1/session` and injects `X-CSRF-Token` on all mutating calls.
