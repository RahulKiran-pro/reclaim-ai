# Reclaim AI — Security Architecture & Threat Model

## 1. Security Posture Summary

Reclaim AI treats security and privacy as first-class product features because lost-and-found workflows involve sensitive personal belongings, physical recovery handoffs, and adversarial claim attempts.

## 2. Threat Model & Implemented Mitigations

| Threat / Attack Vector | Mitigation Implemented | Code Location |
|---|---|---|
| **Broken Object-Level Authorization (BOLA)** | Every private read, delete, close, investigation read, match read, and claim review/recovery checks `owner_session_id` / `finder_session_id` / `demo_session_id` server-side; client-supplied owner IDs are never accepted. | `backend/app/api/v1/*.py`, `claim_service.py` |
| **Confidential Detail & Secret Leakage** | `ReportRecord.to_public()` strips `confidential_details`, `private_contact`, exact `latitude`/`longitude`, and `answer_hash`. Expected answers are hashed with random 16-byte salt + `scrypt` (`n=16384, r=8, p=1`) and compared via `hmac.compare_digest`. | `backend/app/models/domain.py`, `core/security.py` |
| **Unauthorized Ownership Transfer** | Automated verification checks never approve claims or change item ownership. Approval (`approved`) and recovery (`recovered`) strictly require `claim.finder_session_id == current_session.id`. | `backend/app/services/verification/claim_service.py` |
| **Brute-Force Verification Guessing** | Per-claim retry cap (`max_verification_attempts_per_claim=3`) + sliding window lockout (`max_verification_failures_window`) backed by `RateLimitRepository`, triggering `429` and a `security_alert` notification to the finder. | `claim_service.py`, `core/rate_limit.py` |
| **CSRF (Cross-Site Request Forgery)** | Signed `HttpOnly`, `SameSite=Lax` session cookie (`Secure=True` in production) paired with HMAC-bound `csrf` claim verified via `X-CSRF-Token` header on all `POST/PATCH/PUT/DELETE` endpoints. | `api/deps.py`, `api/v1/session.py` |
| **Malicious File Uploads & EXIF GPS Leaks** | Enforces `MAX_UPLOAD_MB` byte limit, Pillow format allowlist (`JPEG`, `PNG`, `WEBP` only — rejects disguised HTML/SVG), `MAX_IMAGE_PIXELS` decompression-bomb guard, max `4096x4096` dimension cap, progressive JPEG re-encoding `< 500 KB` (`< 900 KB` Firestore doc guard) stripping all EXIF/GPS/XMP/IPTC metadata. | `core/security.py`, `repositories/firestore.py`, `api/v1/analysis.py` |
| **Prompt Injection & AI Secret Exfiltration** | Untrusted titles, descriptions, and chat questions are sanitized (`sanitize_untrusted_text`) and fenced inside `<untrusted_*>` tags. Confidential details, verification questions/answers, and credentials are never sent to Gemini. | `core/security.py`, `gemini_provider.py`, `detective/assistant.py` |
| **Log & Error Information Disclosure** | Global exception handlers emit normalized JSON with `request_id` and suppress internal tracebacks. `JsonFormatter` recursively redacts keys like `api_key`, `secret`, `answer_hash`, `cookie`, and `AIza...` tokens. | `core/exceptions.py`, `core/logging.py` |
| **Production Storage Downgrade** | `Settings.validate_security_and_weights()` refuses startup if `APP_ENV=production` uses `STORAGE_BACKEND=memory`, weak `SESSION_SECRET`, missing `GOOGLE_CLOUD_PROJECT`, or wildcard CORS (`*`). | `core/config.py`, `api/deps.py` |
| **Security Headers & Path Traversal** | Sets `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, strict `Content-Security-Policy`, and `Strict-Transport-Security` (prod). SPA file handler verifies `dist_dir in requested.resolve().parents`. | `app/main.py` |

## 3. Remaining Limitations

1. **Guest-session model**: Guest sessions isolate data per browser/cookie without external identity federation (e.g., Google OAuth / university SSO). Clearing cookies forfeits access to that browser's session unless upgraded to account auth in future work.
2. **In-memory rate limits in dev mode**: Distributed rate limiting relies on Firestore transactions in production; local dev uses process memory.
3. **Media storage size**: Sanitized JPEG images are currently stored as base64 in the `media` collection (max 3 images, resized to <=1024px) rather than Cloud Storage signed URLs; migrating media blobs to GCS is recommended if scaling to high-resolution multi-photo uploads.
