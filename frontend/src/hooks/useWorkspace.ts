import { createContext, useContext } from 'react';
import type { DocumentOut, Member, Workspace } from '../types/api';

/** The user's workspace and what they may do in it. The server checks it again. */
export interface WorkspaceState {
  workspace: Workspace;
  members: Member[];
  isAdmin: boolean;
  canUpload: boolean;
  /** Admins manage every document, users only their own uploads. */
  canManage: (doc: DocumentOut) => boolean;
  refresh: () => Promise<void>;
}

export const WorkspaceContext = createContext<WorkspaceState | undefined>(
  undefined,
);

export function useWorkspace(): WorkspaceState {
  const state = useContext(WorkspaceContext);
  if (!state) throw new Error('useWorkspace must be used inside WorkspaceGate');
  return state;
}
