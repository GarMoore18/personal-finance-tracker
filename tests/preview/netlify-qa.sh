#!/usr/bin/env sh

# Temporary, branch-scoped diagnostics for one preview build.
set -eu
mkdir -p dist/qa
status=ready
if [ -z "${TEST_EMAIL:-}" ] || [ -z "${TEST_PASSWORD:-}" ]; then
  status=missing-test-credentials
elif ! npm ci --ignore-scripts --prefix ../tests/preview; then
  status=browser-dependencies-failed
elif ! LEDGER_QA_URL=https://deploy-preview-147--thepersonalfinancetracker.netlify.app/ node ../tests/preview/capture.mjs --netlify-evidence; then
  status=login-or-capture-failed
fi
printf '%s\n' "$status" > dist/qa/result.txt
