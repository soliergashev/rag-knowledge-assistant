import { Link, Navigate } from 'react-router-dom';
import { AuthCard } from '../components/layout/AuthCard';
import { useAuth } from '../hooks/useAuth';

export default function LoginPage() {
  const { signIn, session, loading } = useAuth();
  if (!loading && session) return <Navigate to="/chat" replace />;
  return (
    <AuthCard
      title="Sign in"
      action="Sign in"
      busyText="Signing in…"
      onSubmit={async (email, password) => (await signIn(email, password)).error}
      footer={
        <>
          No account?{' '}
          <Link to="/signup" className="text-brand underline">
            Sign up
          </Link>
        </>
      }
    />
  );
}
