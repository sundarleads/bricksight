#!/usr/bin/env bash
# Build the React front end into app/static (the app serves these files).
# Run from any folder: ./scripts/build_frontend.sh
set -euo pipefail
cd "$(dirname "$0")/../frontend"
npm ci --no-audit --no-fund
npm run build
echo "Front end built into app/static"
