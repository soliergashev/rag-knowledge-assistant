import { Link, Navigate } from 'react-router-dom';
import { AuthCard } from '../components/layout/AuthCard';
import { useAuth } from '../hooks/useAuth';

/** Opened from the link in the reset email, which also signs the user in. */
export default function ResetPasswordPage() {
  const { session, loading, recovering, changePassword } = useAuth();
  if (loading) return null;
  if (!session)
    return (
      <AuthCard
        title="This link no longer works"
        text="Reset links expire and can be used only once."
        footer={
          <Link to="/forgot-password" className="text-brand underline">
            Send a new link
          </Link>
        }
      />
    );
  // Also where the page goes once the password has been changed.
  if (!recovering) return <Navigate to="/chat" replace />;
  return (
    <AuthCard
      title="Choose a new password"
      text={`For ${session.user.email}. Your other devices will be signed out.`}
      action="Save password"
      busyText="Saving…"
      fields={['new-password']}
      onSubmit={async ({ password }) => (await changePassword(password)).error}
    />
  );
}
