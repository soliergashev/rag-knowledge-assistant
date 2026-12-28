import { useState } from 'react';
import { Link } from 'react-router-dom';
import { AuthCard } from '../components/layout/AuthCard';
import { useAuth } from '../hooks/useAuth';

export default function ForgotPasswordPage() {
  const { requestPasswordReset } = useAuth();
  const [info, setInfo] = useState<string | null>(null);

  return (
    <AuthCard
      title="Reset your password"
      action="Send reset link"
      busyText="Sending…"
      fields={['email']}
      info={info}
      onSubmit={async ({ email }) => {
        const { error } = await requestPasswordReset(email);
        // The same text whether or not the account exists, so that the page
        // cannot be used to find out who has one.
        setInfo(
          error
            ? null
            : 'If this email has an account, a reset link is on its way. Check your spam folder too.',
        );
        return error;
      }}
      footer={
        <Link to="/login" className="text-brand underline">
          Back to sign in
        </Link>
      }
    />
  );
}
