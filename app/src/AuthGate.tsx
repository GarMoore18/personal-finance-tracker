import { Suspense, use, useEffect, useState } from 'react';
import type { FormEvent, ReactNode } from 'react';
import type { Session, SupabaseClient } from '@supabase/supabase-js';
import { App } from './App';
import { startGoogleSignIn } from './googleSignIn';

function AccessPanel({ children }: { children: ReactNode }) {
  return (
    <main className="access">
      <h1 className="access-brand"><span className="brand-mark" aria-hidden="true" />Ledger</h1>
      <div className="panel">{children}</div>
    </main>
  );
}

function SignIn({ client, googleEnabled, callbackError }: {
  client: SupabaseClient;
  googleEnabled: boolean;
  callbackError: string | null;
}) {
  const [pending, setPending] = useState<'password' | 'google' | null>(null);
  const [error, setError] = useState(callbackError ?? '');

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;
    const form = new FormData(event.currentTarget);
    setPending('password');
    setError('');

    try {
      const { error: authError } = await client.auth.signInWithPassword({
        email: String(form.get('email')).trim(),
        password: String(form.get('password')),
      });
      if (authError) setError('Sign-in failed. Check your email and password and try again.');
    } catch {
      setError('Could not reach Ledger. Try again.');
    } finally {
      setPending(null);
    }
  }

  async function signInWithGoogle() {
    if (pending) return;
    setPending('google');
    setError('');
    try {
      await startGoogleSignIn(client);
    } catch {
      setError('Could not start Google sign-in. Try again or sign in with your password.');
    } finally {
      setPending(null);
    }
  }

  return (
    <AccessPanel>
      <h2>Sign in</h2>
      <form onSubmit={signIn}>
        <label>Email<input name="email" type="email" autoComplete="username" autoCapitalize="none" required /></label>
        <label>Password<input name="password" type="password" autoComplete="current-password" required /></label>
        {error && <p className="notice-error" role="alert">{error}</p>}
        <button type="submit" disabled={pending !== null}>{pending === 'password' ? 'Signing in…' : 'Sign in'}</button>
      </form>
      {googleEnabled && (
        <button className="button-secondary google-sign-in" type="button" onClick={signInWithGoogle} disabled={pending !== null}>
          {pending === 'google' ? 'Opening Google…' : 'Continue with Google'}
        </button>
      )}
    </AccessPanel>
  );
}

type GoogleOptions = {
  googleOwnerId: string | null;
  googleCallback?: Promise<string | null>;
};

export function AuthGate({ client, ...google }: { client: SupabaseClient | null } & GoogleOptions) {
  if (!client) {
    return (
      <AccessPanel>
        <h2>Setup required</h2>
        <p>Configure Supabase to sign in to Ledger.</p>
      </AccessPanel>
    );
  }

  return (
    <Suspense fallback={<AccessPanel><p role="status">Finishing Google sign-in…</p></AccessPanel>}>
      <OwnerSession client={client} {...google} />
    </Suspense>
  );
}

function OwnerSession({ client, googleOwnerId, googleCallback }: { client: SupabaseClient } & GoogleOptions) {
  const callbackError = googleCallback ? use(googleCallback) : null;
  const [session, setSession] = useState<Session | null | undefined>(undefined);
  const [verifiedAccount, setVerifiedAccount] = useState<string | null>(null);
  const [verificationError, setVerificationError] = useState<string | null>(null);
  const [retry, setRetry] = useState(0);
  const [signingOut, setSigningOut] = useState(false);
  const [signOutError, setSignOutError] = useState('');
  const account = session?.user?.id ?? null;
  const denied = !!(account && googleOwnerId && account !== googleOwnerId);

  useEffect(() => {
    const { data } = client.auth.onAuthStateChange((_event, nextSession) => {
      setSession(nextSession);
    });
    return () => data.subscription.unsubscribe();
  }, [client]);

  useEffect(() => {
    if (!account || denied) {
      setVerifiedAccount(null);
      setVerificationError(null);
      return;
    }
    if (account === verifiedAccount) return;

    let current = true;
    setVerificationError(null);

    async function verify() {
      try {
        const { data, error } = await client.auth.getUser();
        if (current && !error && data.user?.id === account) {
          setVerifiedAccount(account);
          return;
        }
      } catch {
        // The retry screen also handles connection errors.
      }
      if (current) setVerificationError(account);
    }

    void verify();
    return () => { current = false; };
  }, [account, client, denied, retry, verifiedAccount]);

  async function signOut() {
    if (signingOut) return;
    setSigningOut(true);
    setSignOutError('');
    try {
      const { error } = await client.auth.signOut({ scope: 'local' });
      if (error) setSignOutError('Could not sign out. Try again.');
    } catch {
      setSignOutError('Could not sign out. Try again.');
    } finally {
      setSigningOut(false);
    }
  }

  const signOutButton = (
    <div className="sign-out">
      <button type="button" onClick={signOut} disabled={signingOut}>
        {signingOut ? 'Signing out…' : 'Sign out'}
      </button>
      {signOutError && <p role="alert">{signOutError}</p>}
    </div>
  );

  if (session === null || (session && !account)) {
    return <SignIn client={client} googleEnabled={!!googleOwnerId} callbackError={callbackError} />;
  }
  if (denied) {
    return <AccessPanel><p role="alert">This account does not have access to Ledger.</p>{signOutButton}</AccessPanel>;
  }
  if (account && verifiedAccount === account) return <App key={account} owner={account} signOut={signOutButton} client={client} />;

  return (
    <AccessPanel>
      {account && verificationError === account ? (
        <>
          <p role="alert">Could not verify your session. Retry or sign in again.</p>
          <button type="button" onClick={() => setRetry(retry + 1)}>Retry</button>
          {signOutButton}
        </>
      ) : <p role="status">Checking your session…</p>}
    </AccessPanel>
  );
}
