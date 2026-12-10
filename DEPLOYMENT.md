# Reclaim AI — Google Cloud Shell & Cloud Run Deployment Guide

## 1. Overview

Reclaim AI packages the compiled React + Vite frontend (`frontend/dist`) and FastAPI backend (`backend/app`) inside a single non-root container (`Dockerfile`) deployed directly via Google Cloud Shell and Cloud Build using:

```bash
gcloud run deploy reclaim-ai --source .
```

> **Authorization & Cost Control**: Creating Cloud Run services, Firestore databases, Artifact Registry images, and Secret Manager secrets incurs GCP usage/billing depending on free-tier quotas. Obtain explicit project-owner confirmation before running these commands.

## 2. Copy-Paste Google Cloud Shell Deployment Commands

Open **Google Cloud Shell** (`https://shell.cloud.google.com`) and run:

```bash
# 1. Clone your public GitHub repository
git clone https://github.com/<YOUR_GITHUB_ORG_OR_USER>/reclaim-ai.git
cd reclaim-ai

# 2. Set target GCP project and region
export GOOGLE_CLOUD_PROJECT="your-gcp-project-id"
export GCP_REGION="asia-south1"

# 3. Provision APIs, Firestore Native DB, composite indexes, least-privilege SA, and secret shells
bash scripts/setup_gcp.sh

# 4. Populate Secret Manager values securely (never echo secrets to terminal or commit .env)
read -rsp "Enter GEMINI_API_KEY: " GEMINI_KEY && printf '%s' "$GEMINI_KEY" | gcloud secrets versions add reclaim-gemini-api-key --data-file=- && unset GEMINI_KEY && echo ""
python3 -c "import secrets; print(secrets.token_urlsafe(48), end='')" | gcloud secrets versions add reclaim-session-secret --data-file=-

# 5. Build via Cloud Build & deploy to Cloud Run (respects .gcloudignore & Dockerfile)
bash scripts/deploy_cloud_run.sh
```

## 3. Direct Single-Command Source Deploy Reference

If infrastructure & secrets are already provisioned, deploy directly with:

```bash
gcloud run deploy reclaim-ai \
  --source . \
  --region asia-south1 \
  --service-account "reclaim-ai-runner@${GOOGLE_CLOUD_PROJECT}.iam.gserviceaccount.com" \
  --allow-unauthenticated \
  --port 8080 \
  --memory 1Gi \
  --cpu 1 \
  --concurrency 40 \
  --min-instances 0 \
  --max-instances 5 \
  --set-env-vars "APP_ENV=production,STORAGE_BACKEND=firestore,GOOGLE_CLOUD_PROJECT=${GOOGLE_CLOUD_PROJECT},FIRESTORE_DATABASE=(default),GEMINI_MODEL=gemini-2.5-flash,GEMINI_EMBEDDING_MODEL=gemini-embedding-001" \
  --set-secrets "GEMINI_API_KEY=reclaim-gemini-api-key:latest,SESSION_SECRET=reclaim-session-secret:latest"
```

Then set `CORS_ORIGINS` strictly to the printed HTTPS service URL (`gcloud run services update reclaim-ai --region asia-south1 --update-env-vars "CORS_ORIGINS=https://..."`).

## 4. Production Verification Checks

After deployment completes, verify:

1. `curl -fsS https://<SERVICE_URL>/health` returns `{"status":"ok","service":"reclaim-ai"}`.
2. `curl -fsS https://<SERVICE_URL>/ready` returns `"storage_backend":"firestore"`, `"gemini_configured":true`, `"provider_status":"live_gemini"`.
3. Open `https://<SERVICE_URL>` in a browser, launch the **6-Scenario Demo**, and verify live Gemini mode badge + report creation + recovery workflow.
