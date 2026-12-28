import { Fragment, useCallback, useEffect, useMemo, useState, type ReactNode } from 'react';
import { useAuth } from '../hooks/useAuth';
import { WorkspaceContext, type WorkspaceState } from '../hooks/useWorkspace';
import { api } from '../lib/api';
import { errorText } from '../lib/format';
import type { Member, Workspace } from '../types/api';
import { AuthCard } from './layout/AuthCard';

interface Loaded {
  workspace: Workspace | null;
  members: Member[];
}

/** Loads the workspace before the app opens. */
export function WorkspaceGate({ children }: { children: ReactNode }) {
  const { user, signOut } = useAuth();
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [error, setError] = useState<string | null>(null);
  const userId = user?.id;

  const refresh = useCallback(async () => {
    try {
      // One after the other: the first call creates a new account's workspace.
      const workspace = await api.getWorkspace();
      const members = workspace ? await api.listMembers() : [];
      setLoaded({ workspace, members });
      setError(null);
    } catch (e) {
      setError(errorText(e));
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- set after loading
    void refresh();
    // An admin may have changed something while this page was in the background.
    const onVisible = () => {
      if (document.visibilityState === 'visible') void refresh();
    };
    document.addEventListener('visibilitychange', onVisible);
    return () => document.removeEventListener('visibilitychange', onVisible);
  }, [refresh]);

  const state = useMemo<WorkspaceState | null>(() => {
    if (!loaded?.workspace) return null;
    const { workspace, members } = loaded;
    const isAdmin = workspace.role === 'admin';
    const canUpload = isAdmin || workspace.members_can_upload;
    return {
      workspace,
      members,
      isAdmin,
      canUpload,
      canManage: (doc) => isAdmin || (canUpload && doc.user_id === userId),
      refresh,
    };
  }, [loaded, refresh, userId]);

  const signOutLink = (
    <button
      type="button"
      className="text-brand underline"
      onClick={() => void signOut()}
    >
      Sign out
    </button>
  );
  if (state) {
    // The key starts the app afresh in another workspace.
    return (
      <WorkspaceContext value={state}>
        <Fragment key={state.workspace.id}>{children}</Fragment>
      </WorkspaceContext>
    );
  }
  if (loaded) {
    return (
      <AuthCard
        title="You need an invitation"
        text={`${user?.email ?? 'This account'} is not in a workspace. Ask an admin for an invitation link, then open it here.`}
        footer={signOutLink}
      />
    );
  }
  if (error) {
    return (
      <AuthCard
        title="Could not open your workspace"
        text={error}
        action="Try again"
        busyText="Trying…"
        onSubmit={async () => {
          await refresh();
          return null;
        }}
        footer={signOutLink}
      />
    );
  }
  return (
    <div className="flex h-dvh items-center justify-center text-muted">
      Loading…
    </div>
  );
}
