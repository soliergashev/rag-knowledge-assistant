import { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { AuthCard } from '../components/layout/AuthCard';
import { useAuth } from '../hooks/useAuth';
import { api } from '../lib/api';
import { errorText } from '../lib/format';
import { pendingInvitation, tokenFrom } from '../lib/invitation';
import type { InvitationPreview } from '../types/api';

const LINK = 'text-brand underline';

export default function InvitePage() {
  const { hash } = useLocation();
  const navigate = useNavigate();
  const { user, loading, signIn, signUp, signOut } = useAuth();
  const token = tokenFrom(hash) ?? pendingInvitation.get();
  const [invitation, setInvitation] = useState<InvitationPreview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [hasAccount, setHasAccount] = useState(false);
  const [info, setInfo] = useState<string | null>(null);

  useEffect(() => {
    if (!token) return;
    let cancelled = false;
    pendingInvitation.set(token);
    api
      .previewInvitation(token)
      .then((found) => {
        if (!cancelled) setInvitation(found);
      })
      .catch((e: unknown) => {
        if (cancelled) return;
        pendingInvitation.clear();
        setError(errorText(e));
      });
    return () => {
      cancelled = true;
    };
  }, [token]);

  const decline = (
    <Link to="/chat" className={LINK} onClick={pendingInvitation.clear}>
      Continue without joining
    </Link>
  );

  if (error || !token) {
    return (
      <AuthCard
        title="This invitation does not work"
        text={error ?? 'The link is incomplete. Copy the whole link and try again.'}
        footer={
          <Link to="/chat" className={LINK}>
            Open the app
          </Link>
        }
      />
    );
  }
  if (loading || !invitation) {
    return (
      <div className="flex h-dvh items-center justify-center text-muted">
        Loading…
      </div>
    );
  }

  const { workspace_name, email, role } = invitation;
  const title = `Join ${workspace_name}`;

  if (!user) {
    return (
      <AuthCard
        key={String(hasAccount)}
        title={title}
        text={
          hasAccount
            ? 'Sign in to accept the invitation.'
            : 'Create an account to accept the invitation.'
        }
        email={email}
        fields={['email', hasAccount ? 'current-password' : 'new-password']}
        action={hasAccount ? 'Sign in' : 'Create account'}
        busyText={hasAccount ? 'Signing in…' : 'Creating…'}
        info={info}
        onSubmit={async ({ password }) => {
          if (hasAccount) return (await signIn(email, password)).error;
          const result = await signUp(email, password);
          setInfo(
            result.error
              ? null
              : 'Check your inbox and confirm your email, then you can join. No email? You may already have an account: sign in instead.',
          );
          return result.error;
        }}
        footer={
          <>
            {hasAccount ? 'No account yet?' : 'Already have an account?'}{' '}
            <button
              type="button"
              className={LINK}
              onClick={() => {
                setInfo(null);
                setHasAccount(!hasAccount);
              }}
            >
              {hasAccount ? 'Create one' : 'Sign in'}
            </button>
            {hasAccount && (
              <Link to="/forgot-password" className={`mt-2 block ${LINK}`}>
                Forgot password?
              </Link>
            )}
          </>
        }
      />
    );
  }

  if (user.email?.toLowerCase() !== email) {
    return (
      <AuthCard
        title={title}
        text={`This invitation is for ${email}, but you are signed in as ${user.email}.`}
        action="Sign out and switch account"
        busyText="Signing out…"
        onSubmit={async () => {
          await signOut();
          return null;
        }}
        footer={decline}
      />
    );
  }

  return (
    <AuthCard
      title={title}
      text={
        role === 'admin'
          ? 'As an admin, you can manage its documents and people. Your chats are private.'
          : 'You can ask questions about its documents. Your chats are private.'
      }
      action="Join workspace"
      busyText="Joining…"
      onSubmit={async () => {
        try {
          await api.acceptInvitation(token);
        } catch (e) {
          return errorText(e);
        }
        pendingInvitation.clear();
        navigate('/chat', { replace: true });
        return null;
      }}
      footer={decline}
    />
  );
}
