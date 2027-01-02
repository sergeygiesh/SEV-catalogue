#!/usr/bin/env bash
# One-time set-up of the scraper in Google Cloud, Sydney. Run in Cloud Shell:
#   bash cloud/setup.sh <billing account id>
# ROVER answers only addresses in Australia, so the scrape itself runs in australia-southeast1.
# GitHub starts the job and collects the result through Workload Identity Federation: there are no keys or passwords.
set -euo pipefail
BILLING=$1
PROJECT=${PROJECT:-bestjdm-sev-catalogue}
REGION=australia-southeast1
REPO_URL=https://github.com/sergeygiesh/SEV-catalogue
REPO_ID=1268156554                # numeric id: survives a rename, cannot be taken over by name
BUCKET=$PROJECT-data
SCRAPER=sev-scraper@$PROJECT.iam.gserviceaccount.com
GITHUB=github-publisher@$PROJECT.iam.gserviceaccount.com

have() { "$@" > /dev/null 2>&1; }

have gcloud projects describe "$PROJECT" || gcloud projects create "$PROJECT" --name='SEV catalogue'
gcloud billing projects link "$PROJECT" --billing-account="$BILLING" > /dev/null
gcloud config set project "$PROJECT" --quiet
gcloud services enable run.googleapis.com storage.googleapis.com iam.googleapis.com \
  iamcredentials.googleapis.com sts.googleapis.com cloudresourcemanager.googleapis.com billingbudgets.googleapis.com
NUMBER=$(gcloud projects describe "$PROJECT" --format='value(projectNumber)')

have gcloud iam service-accounts describe "$SCRAPER" || gcloud iam service-accounts create sev-scraper --display-name='SEV scraper job'
have gcloud iam service-accounts describe "$GITHUB" || gcloud iam service-accounts create github-publisher --display-name='GitHub Actions: start the job, read the result'
sleep 15   # new accounts take a moment to become usable

# Private bucket: the job writes, GitHub reads.
have gcloud storage buckets describe "gs://$BUCKET" || gcloud storage buckets create "gs://$BUCKET" \
  --location="$REGION" --uniform-bucket-level-access --public-access-prevention --soft-delete-duration=0
gcloud storage buckets add-iam-policy-binding "gs://$BUCKET" --member="serviceAccount:$SCRAPER" --role=roles/storage.objectUser > /dev/null
gcloud storage buckets add-iam-policy-binding "gs://$BUCKET" --member="serviceAccount:$GITHUB" --role=roles/storage.objectViewer > /dev/null

# The job takes the code from the repository on every run, so there is no image to build or store.
gcloud run jobs deploy sev-scrape --region="$REGION" --image=docker.io/library/node:22-bookworm \
  --service-account="$SCRAPER" --cpu=2 --memory=4Gi --max-retries=0 --task-timeout=3600 \
  --set-env-vars="BUCKET=$BUCKET,OBJECT=payload.json,BRANCH=main" \
  --command=bash --args="^|^-c|git clone -q --depth 1 -b \$BRANCH $REPO_URL /app && cd /app && bash cloud/job.sh"
gcloud run jobs add-iam-policy-binding sev-scrape --region="$REGION" --member="serviceAccount:$GITHUB" --role=roles/run.invoker > /dev/null
gcloud projects add-iam-policy-binding "$PROJECT" --member="serviceAccount:$GITHUB" --role=roles/run.viewer --condition=None > /dev/null

# Only the main branch of this one repository may act as github-publisher.
have gcloud iam workload-identity-pools describe github --location=global || \
  gcloud iam workload-identity-pools create github --location=global --display-name='GitHub Actions'
have gcloud iam workload-identity-pools providers describe sev-catalogue --location=global --workload-identity-pool=github || \
  gcloud iam workload-identity-pools providers create-oidc sev-catalogue --location=global --workload-identity-pool=github \
    --issuer-uri=https://token.actions.githubusercontent.com \
    --attribute-mapping='google.subject=assertion.sub,attribute.repository_id=assertion.repository_id' \
    --attribute-condition="assertion.repository_id == '$REPO_ID' && assertion.ref == 'refs/heads/main'"
gcloud iam service-accounts add-iam-policy-binding "$GITHUB" --role=roles/iam.workloadIdentityUser \
  --member="principalSet://iam.googleapis.com/projects/$NUMBER/locations/global/workloadIdentityPools/github/attribute.repository_id/$REPO_ID" > /dev/null

echo
echo "DONE. Values for .github/workflows/update.yml:"
echo "  workload_identity_provider: projects/$NUMBER/locations/global/workloadIdentityPools/github/providers/sev-catalogue"
echo "  service_account: $GITHUB"
