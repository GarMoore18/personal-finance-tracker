import { createClient } from '@supabase/supabase-js';
import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { AuthGate } from './AuthGate';
import { initialTheme } from './appearance';
import { finishGoogleSignIn } from './googleSignIn';
import '@fontsource-variable/geist';
import './styles.css';

document.documentElement.dataset.theme = initialTheme();

const config = __LEDGER_SUPABASE__;
const googleOwnerId = config?.googleOwnerId ?? null;
const client = config ? createClient(config.url, config.publishableKey, {
  auth: { detectSessionInUrl: false, flowType: googleOwnerId ? 'pkce' : 'implicit' },
}) : null;
const googleCallback = googleOwnerId && client ? finishGoogleSignIn(client) : undefined;

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <AuthGate client={client} googleOwnerId={googleOwnerId} googleCallback={googleCallback} />
  </StrictMode>,
);
