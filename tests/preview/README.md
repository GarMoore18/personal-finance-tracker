# Authenticated preview screenshots

Use a disposable Ledger account in the Supabase project that serves the preview. Supply `TEST_EMAIL` and `TEST_PASSWORD` from the test runner's private environment. Set `LEDGER_QA_URL` to a Ledger Netlify Deploy Preview. The runner also accepts a local fixture server on loopback.

```sh
npm ci --ignore-scripts --prefix tests/preview
node tests/preview/capture.mjs
```

Set `CHROME_PATH` to use a locally installed Chromium. For a Playwright-managed Chromium, run `npm exec --prefix tests/preview -- playwright-core install chromium` and leave `CHROME_PATH` unset. The runner captures Activity, open filters, and Accounts at 390 × 844. Files are stored under the ignored `qa-captures/` directory unless `LEDGER_QA_OUTPUT` is set. Keep these files private when you use an account with real records. The browser closes after capture and the runner does not save sign-in state.
