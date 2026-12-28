import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AppLayout } from './components/layout/AppLayout';
import { ProtectedRoute } from './components/ProtectedRoute';
import { WorkspaceGate } from './components/WorkspaceGate';
import { AuthProvider } from './contexts/AuthContext';
import { useAuth } from './hooks/useAuth';
import ChatPage from './pages/ChatPage';
import DocumentsPage from './pages/DocumentsPage';
import ForgotPasswordPage from './pages/ForgotPasswordPage';
import InvitePage from './pages/InvitePage';
import LoginPage from './pages/LoginPage';
import MembersPage from './pages/MembersPage';
import ResetPasswordPage from './pages/ResetPasswordPage';
import SignupPage from './pages/SignupPage';

/** Waits for sign-in first: links in emails can open this page, and redirecting
 * right away would remove their token from the address before it is read. */
function Home() {
  const { loading } = useAuth();
  return loading ? null : <Navigate to="/chat" replace />;
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/invite" element={<InvitePage />} />
          <Route path="/login" element={<LoginPage />} />
          <Route path="/signup" element={<SignupPage />} />
          <Route path="/forgot-password" element={<ForgotPasswordPage />} />
          <Route path="/reset-password" element={<ResetPasswordPage />} />
          <Route
            element={
              <ProtectedRoute>
                <WorkspaceGate>
                  <AppLayout />
                </WorkspaceGate>
              </ProtectedRoute>
            }
          >
            <Route path="/chat/:threadId?" element={<ChatPage />} />
            <Route path="/documents" element={<DocumentsPage />} />
            <Route path="/members" element={<MembersPage />} />
          </Route>
          <Route path="*" element={<Home />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
}
