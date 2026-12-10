#!/usr/bin/env bash
set -euo pipefail

# Source-based deployment to Google Cloud Run (runs Cloud Build remotely from Cloud Shell).

PROJECT_ID="${GOOGLE_CLOUD_PROJECT:?Set GOOGLE_CLOUD_PROJECT}"
REGION="${GCP_REGION:-asia-south1}"
SERVICE_NAME="${SERVICE_NAME:-reclaim-ai}"
SA_EMAIL="reclaim-ai-runner@${PROJECT_ID}.iam.gserviceaccount.com"

# Deploy from source repository using Dockerfile + .gcloudignore
gcloud run deploy "${SERVICE_NAME}" \
  --source . \
  --platform managed \
  --region "${REGION}" \
  --service-account "${SA_EMAIL}" \
  --allow-unauthenticated \
  --port 8080 \
  --memory 1Gi \
  --cpu 1 \
  --concurrency 40 \
  --min-instances 0 \
  --max-instances 5 \
  --set-env-vars "APP_ENV=production,STORAGE_BACKEND=firestore,GOOGLE_CLOUD_PROJECT=${PROJECT_ID},FIRESTORE_DATABASE=(default),GEMINI_MODEL=gemini-2.5-flash,GEMINI_EMBEDDING_MODEL=gemini-embedding-001" \
  --set-secrets "GEMINI_API_KEY=reclaim-gemini-api-key:latest,SESSION_SECRET=reclaim-session-secret:latest"

SERVICE_URL="$(gcloud run services describe "${SERVICE_NAME}" --region "${REGION}" --format 'value(status.url)')"

# Bind CORS_ORIGINS explicitly to the deployed HTTPS Cloud Run URL (never wildcard '*')
gcloud run services update "${SERVICE_NAME}" \
  --region "${REGION}" \
  --update-env-vars "CORS_ORIGINS=${SERVICE_URL}"

echo "Deployed Reclaim AI at: ${SERVICE_URL}"
curl -fsS "${SERVICE_URL}/health"
echo ""
curl -fsS "${SERVICE_URL}/ready"
echo ""
