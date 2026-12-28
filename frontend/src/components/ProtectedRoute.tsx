import type { ReactNode } from 'react';
import { Navigate } from 'react-router-dom';
import { useAuth } from '../hooks/useAuth';

export function ProtectedRoute({ children }: { children: ReactNode }) {
  const { session, loading, recovering } = useAuth();
  if (loading) {
    return (
      <div className="flex h-dvh items-center justify-center text-muted">
        Loading…
      </div>
    );
  }
  if (!session) return <Navigate to="/login" replace />;
  // Supabase opens the home page instead if the reset page is not on its list of
  // allowed addresses.
  if (recovering) return <Navigate to="/reset-password" replace />;
  return <>{children}</>;
}
