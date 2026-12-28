import { createContext, useContext } from 'react';
import type { AnswerMode, ChatModel, DocumentOut } from '../types/api';
import type { useChats } from './useChats';
import type { useDocuments } from './useDocuments';
import type { useThreads } from './useThreads';

/** State shared by the sidebar, the chat, and the document library. */
export interface AppState {
  threads: ReturnType<typeof useThreads>;
  chats: ReturnType<typeof useChats>;
  library: ReturnType<typeof useDocuments>;

  mode: AnswerMode;
  setMode: (mode: AnswerMode) => void;
  models: ChatModel[];
  /** Undefined until the list has loaded. */
  model: ChatModel | undefined;
  setModel: (id: string) => void;
  refreshModels: () => void;
  /** Documents the next question is limited to; empty means all. */
  selected: DocumentOut[];
  select: (documentIds: string[]) => void;

  /** Open an empty chat, optionally limited to some documents. */
  startChat: (documentIds?: string[]) => void;
  uploadFiles: (files: File[]) => Promise<DocumentOut[]>;
  toast: (text: string) => void;
  sidebar: { visible: boolean; show: () => void; hide: () => void };
}

export const AppContext = createContext<AppState | undefined>(undefined);

export function useApp(): AppState {
  const app = useContext(AppContext);
  if (!app) throw new Error('useApp must be used inside AppLayout');
  return app;
}
