#!/usr/bin/env bash
set -euo pipefail

# Provision least-privilege service account, Secret Manager secrets, Firestore Native DB, and indexes.
# Confirm before executing in a billable Google Cloud project.

PROJECT_ID="${GOOGLE_CLOUD_PROJECT:?Set GOOGLE_CLOUD_PROJECT}"
REGION="${GCP_REGION:-asia-south1}"
FIRESTORE_LOC="${FIRESTORE_LOCATION:-asia-south1}"
SA_NAME="reclaim-ai-runner"
SA_EMAIL="${SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"

gcloud config set project "${PROJECT_ID}"

gcloud services enable \
  run.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com \
  firestore.googleapis.com \
  secretmanager.googleapis.com

# Initialize default Firestore Native database if absent
if ! gcloud firestore databases describe --database="(default)" >/dev/null 2>&1; then
  gcloud firestore databases create --database="(default)" --location="${FIRESTORE_LOC}" --type=firestore-native
fi

# Create dedicated least-privilege runtime service account if absent
if ! gcloud iam service-accounts describe "${SA_EMAIL}" >/dev/null 2>&1; then
  gcloud iam service-accounts create "${SA_NAME}" \
    --display-name="Reclaim AI Cloud Run Service Account"
fi

# Grant minimal Firestore datastore user + Secret Manager accessor
gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
  --member="serviceAccount:${SA_EMAIL}" \
  --role="roles/datastore.user" >/dev/null

gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
  --member="serviceAccount:${SA_EMAIL}" \
  --role="roles/secretmanager.secretAccessor" >/dev/null

# Create Secret Manager secret containers (never echo actual secret values)
for SECRET_NAME in reclaim-gemini-api-key reclaim-session-secret; do
  if ! gcloud secrets describe "${SECRET_NAME}" >/dev/null 2>&1; then
    gcloud secrets create "${SECRET_NAME}" --replication-policy="automatic"
  fi
done

# Create required Firestore composite indexes and field exemptions
echo "Creating Firestore composite indexes..."
gcloud firestore indexes composite create --collection-group=reports \
  --field-config=field-path=report_type,order=ascending \
  --field-config=field-path=demo_session_id,order=ascending \
  --field-config=field-path=created_at,order=descending --async || true

gcloud firestore indexes composite create --collection-group=reports \
  --field-config=field-path=owner_session_id,order=ascending \
  --field-config=field-path=created_at,order=descending --async || true

gcloud firestore indexes composite create --collection-group=reports \
  --field-config=field-path=report_type,order=ascending \
  --field-config=field-path=created_at,order=descending --async || true

gcloud firestore indexes composite create --collection-group=reports \
  --field-config=field-path=status,order=ascending \
  --field-config=field-path=created_at,order=descending --async || true

gcloud firestore indexes composite create --collection-group=claims \
  --field-config=field-path=claimant_session_id,order=ascending \
  --field-config=field-path=found_report_id,order=ascending --async || true

gcloud firestore indexes composite create --collection-group=investigations \
  --field-config=field-path=owner_session_id,order=ascending \
  --field-config=field-path=started_at,order=descending --async || true

gcloud firestore indexes composite create --collection-group=notifications \
  --field-config=field-path=session_id,order=ascending \
  --field-config=field-path=created_at,order=descending --async || true

gcloud firestore indexes composite create --collection-group=audit_events \
  --field-config=field-path=session_id,order=ascending \
  --field-config=field-path=created_at,order=descending --async || true

# Exempt large media & embedding fields from Firestore single-field indexing
gcloud firestore indexes fields update content_b64 --collection-group=media --disable-indexes --async || true
gcloud firestore indexes fields update vector --collection-group=embeddings --disable-indexes --async || true

echo "GCP infrastructure setup triggered for ${PROJECT_ID} (${REGION})."
