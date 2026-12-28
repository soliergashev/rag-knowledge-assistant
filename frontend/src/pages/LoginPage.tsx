import { Link, Navigate } from 'react-router-dom';
import { AuthCard } from '../components/layout/AuthCard';
import { useAuth } from '../hooks/useAuth';
import { openedExpiredLink } from '../lib/supabase';

export default function LoginPage() {
  const { signIn, session, loading } = useAuth();
  if (!loading && session) return <Navigate to="/chat" replace />;
  return (
    <AuthCard
      title="Sign in"
      action="Sign in"
      busyText="Signing in…"
      text={
        openedExpiredLink
          ? 'The link in your email has expired or was already used.'
          : undefined
      }
      fields={['email', 'current-password']}
      onSubmit={async ({ email, password }) =>
        (await signIn(email, password)).error
      }
      footer={
        <>
          <Link
            to="/forgot-password"
            className="mb-2 block text-brand underline"
          >
            Forgot password?
          </Link>
          No account?{' '}
          <Link to="/signup" className="text-brand underline">
            Sign up
          </Link>
        </>
      }
    />
  );
}
