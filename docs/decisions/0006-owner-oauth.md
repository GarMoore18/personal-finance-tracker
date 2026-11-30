# 0006: OAuth sign-in for the Ledger owner

- **Status:** Proposed
- **Date:** 2026-11-30
- **Related:** [#104](https://github.com/GarMoore18/personal-finance-tracker/issues/104), [#6](https://github.com/GarMoore18/personal-finance-tracker/issues/6)

Trial Google sign-in on the isolated Ledger test project using the existing password account. Link Google to the same Supabase user ID so that the owner retains access to existing expenses, balances, and private uploads. Keep password sign-in available throughout the trial.

## Provider comparison

| Provider | Setup and trade-off |
| --- | --- |
| Google | Create a web OAuth client in Google Auth Platform. Request only basic identity scopes and configure the consent screen using domains the owner is authorized to use. Supabase Free includes social OAuth. Google’s basic identity scopes can work outside the test-user list, so Ledger must enforce owner access independently. [Supabase pricing](https://supabase.com/pricing) · [Google setup](https://supabase.com/docs/guides/auth/social-sign-in/auth-google) · [Google app states](https://developers.google.com/identity/protocols/oauth2/production-readiness/overview) · [Google OAuth policies](https://developers.google.com/identity/protocols/oauth2/policies) |
| GitHub | Create an OAuth App and configure its callback. Each OAuth App supports one callback, so use a separate registration for each Supabase project. This is a viable alternative for an owner who prefers a GitHub account. [GitHub registration](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/creating-an-oauth-app) · [Supabase GitHub setup](https://supabase.com/docs/guides/auth/social-sign-in/auth-github) |
| Apple | Web sign-in requires a Services ID associated with an App ID enabled for Sign in with Apple. The Apple Developer Program generally costs USD 99 per membership year. Revisit if the owner wants to enable it. [Apple web setup](https://developer.apple.com/help/account/capabilities/configure-sign-in-with-apple-for-the-web/) · [Apple enrollment](https://developer.apple.com/help/account/membership/program-enrollment/) |

Ledger needs identity and an app session. Use the provider for those purposes and keep finances, receipt images, and statement files inside Ledger and Supabase.

## Owner access and linking

1. Record the existing test owner’s Supabase user ID before the trial. Keep public registration and anonymous sign-in disabled.
2. Try linking with the owner’s verified matching email in the test project. Supabase supports automatic linking for matching identities. Verify that the Google session returns the recorded user ID and leaves the Auth user count unchanged. For a different email, test explicit `linkIdentity()` from the signed-in owner session before deciding whether to enable manual linking. [Supabase identity linking](https://supabase.com/docs/guides/auth/auth-identity-linking)
3. In an OAuth-enabled build, require the configured owner UUID to match the user returned by `getUser()` before mounting Ledger. Treat that browser check as a UI gate. The existing Supabase row policies still scope financial records and private files to `auth.uid()`. Verify a signed-in second fixture cannot retrieve the owner's rows or objects directly.
4. Keep the feature disabled if the provider creates an extra Auth user, returns a different owner ID, or allows an unapproved account to register. Preserve the original account and its password identity during recovery.

## Callbacks and rollout

Google sends its callback to Supabase. Supabase then returns the browser to Ledger. Configure both legs for each environment and keep the OAuth client secret in Supabase provider settings or the disposable local Auth configuration. [Google setup](https://supabase.com/docs/guides/auth/social-sign-in/auth-google) · [Supabase redirect URLs](https://supabase.com/docs/guides/auth/redirect-urls)

| Environment | Google callback | Supabase return URL |
| --- | --- | --- |
| Local CLI | `http://127.0.0.1:54321/auth/v1/callback` | `http://127.0.0.1:5173/` when Vite is opened at that origin |
| Netlify Deploy Preview | The test project’s `https://<test-ref>.supabase.co/auth/v1/callback` | The exact HTTPS root of the selected Ledger preview |
| Production | The production project’s `https://<prod-ref>.supabase.co/auth/v1/callback` | The exact HTTPS root of the verified production site |

Use separate provider credentials for test and production. Allowlist specific preview URLs in test Auth and remove them when the trial ends. Use the app root for the return so the existing Netlify build can serve it directly and Ledger's hash routes stay intact.

Set `LEDGER_GOOGLE_OWNER_ID` to the existing test owner’s UUID in the local or Deploy Preview build environment after configuring the test provider and return URL. The UUID is public browser configuration. Leave the variable empty in builds where Google sign-in should stay hidden. The build rejects invalid UUIDs.

Use PKCE and handle the returned code explicitly before rendering signed-in content. Exchange it once in the same browser context that started the request. Remove callback parameters from the URL and restore a valid Ledger route. Return to the password form with a short retry message if the user cancels, the provider returns an error, or the verifier is unavailable. [Supabase PKCE flow](https://supabase.com/docs/guides/auth/sessions/pkce-flow)

## Release checks

- In Chromium, cover a successful callback for the configured UUID, a different UUID, registration denial, missing verifier, expired or reused code, cancellation, and provider errors. Check that no financial requests start before the owner check passes. Cover password fallback and sign-out.
- On a test Deploy Preview with synthetic data, sign in with both methods in separate browser sessions. Confirm the same user ID and matching access to an existing expense and a private attachment. Try an unapproved Google account and verify the Auth user count is unchanged and it cannot read the owner’s records or attachments.
- Repeat sign-in, cancellation, sign-out, and retry on a physical iPhone in Safari and the installed Ledger PWA. Verify the browser return reaches the same storage context that holds the PKCE verifier.
- Enable production only after the test trial, owner approval, and the deployed access checks in #6. If the trial fails, disable the OAuth entry point and provider and retest password sign-in.
