import type { SupabaseClient } from '@supabase/supabase-js';

const returnKey = 'ledger.google.return';
const errorMessage = 'Could not finish Google sign-in. Try again or sign in with your password.';
const oauthErrors = ['error', 'error_code', 'error_description'];

export async function startGoogleSignIn(client: SupabaseClient) {
  const { origin, hash } = window.location;
  const { data, error } = await client.auth.signInWithOAuth({
    provider: 'google',
    options: {
      redirectTo: origin + '/',
      queryParams: { prompt: 'select_account' },
      skipBrowserRedirect: true,
    },
  });
  if (error || !data.url || !data.flowId) throw new Error(errorMessage);
  sessionStorage.setItem(returnKey, JSON.stringify({ hash, flowId: data.flowId }));
  window.location.assign(data.url);
}

export function finishGoogleSignIn(client: SupabaseClient): Promise<string | null> | undefined {
  const url = new URL(window.location.href);
  const fragment = new URLSearchParams(url.hash.slice(1));
  const hasErrorFragment = oauthErrors.some((parameter) => fragment.has(parameter));
  const hasError = hasErrorFragment || oauthErrors.some((parameter) => url.searchParams.has(parameter));
  if (url.pathname !== '/' || (!url.searchParams.has('code') && !hasError)) return;

  let pending: { hash?: string; flowId?: string } | null = null;
  try {
    const saved = sessionStorage.getItem(returnKey);
    sessionStorage.removeItem(returnKey);
    if (saved) pending = JSON.parse(saved);
  } catch {
    // A separate browser context may receive the callback without access to the original verifier.
  }
  const code = url.searchParams.get('code');
  const cancelled = url.searchParams.get('error') === 'access_denied' || fragment.get('error') === 'access_denied';
  for (const parameter of ['code', ...oauthErrors]) url.searchParams.delete(parameter);
  if (hasErrorFragment) url.hash = '';
  if (typeof pending?.hash === 'string' && pending.hash.startsWith('#/')) url.hash = pending.hash;
  window.history.replaceState(null, '', url);

  if (cancelled) return Promise.resolve('Google sign-in was cancelled. You can try again or use your password.');
  const flowId = pending?.flowId;
  if (hasError || typeof flowId !== 'string' || !flowId || !code) return Promise.resolve(errorMessage);

  return (async () => {
    try {
      const { data, error } = await client.auth.exchangeCodeForSession(code, { flowId });
      return error || !data.session ? errorMessage : null;
    } catch {
      return errorMessage;
    }
  })();
}
