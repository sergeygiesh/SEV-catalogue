#!/usr/bin/env bash
# Runs inside the Cloud Run job in Sydney (see setup.sh): full ROVER scrape -> payload.json in the bucket.
# The file in the bucket is replaced only after a complete scrape.
set -euo pipefail
npm install --no-audit --no-fund --silent
npx playwright install --with-deps chromium > /tmp/playwright.log 2>&1 || { tail -40 /tmp/playwright.log; exit 1; }
node scrape.mjs
token=$(curl -fsS -H 'Metadata-Flavor: Google' \
  'http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token' \
  | node -pe 'JSON.parse(require("fs").readFileSync(0)).access_token')
curl -fsS --retry 3 -X POST -H "Authorization: Bearer $token" -H 'Content-Type: application/json' \
  --data-binary @payload.json -o /dev/null \
  "https://storage.googleapis.com/upload/storage/v1/b/$BUCKET/o?uploadType=media&name=$OBJECT"
echo "[job] payload.json uploaded ($(stat -c %s payload.json) bytes)"
