import { useState } from 'react';
import { Link, Navigate } from 'react-router-dom';
import { AuthCard } from '../components/layout/AuthCard';
import { useAuth } from '../hooks/useAuth';

export default function SignupPage() {
  const { signUp, session, loading } = useAuth();
  const [info, setInfo] = useState<string | null>(null);

  // Without email confirmation, signing up also signs in and this redirects.
  if (!loading && session) return <Navigate to="/chat" replace />;
  return (
    <AuthCard
      title="Create account"
      action="Create account"
      busyText="Creating…"
      info={info}
      fields={['email', 'new-password']}
      onSubmit={async ({ email, password }) => {
        const { error } = await signUp(email, password);
        setInfo(
          error ? null : 'Account created. Check your inbox to confirm your email.',
        );
        return error;
      }}
      footer={
        <>
          Already have an account?{' '}
          <Link to="/login" className="text-brand underline">
            Sign in
          </Link>
        </>
      }
    />
  );
}
