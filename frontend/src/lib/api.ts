import { supabase } from './supabase';
import type {
  ApiKey,
  ChatModel,
  DocumentOut,
  DocumentText,
  Invitation,
  InvitationPreview,
  Member,
  Message,
  Question,
  Rating,
  Role,
  Thread,
  Workspace,
} from '../types/api';

const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000';

async function authHeader(): Promise<Record<string, string>> {
  const { data } = await supabase.auth.getSession();
  const token = data.session?.access_token;
  if (!token) throw new Error('not authenticated');
  return { Authorization: `Bearer ${token}` };
}

/** The reason FastAPI gave, or the raw response when there is none. */
function errorFrom(status: number, body: string): Error {
  try {
    const { detail } = JSON.parse(body) as { detail?: unknown };
    if (typeof detail === 'string') return new Error(detail);
  } catch {
    // Not JSON: fall through.
  }
  return new Error(`HTTP ${status}${body ? `: ${body.slice(0, 200)}` : ''}`);
}

async function send(path: string, init: RequestInit = {}): Promise<Response> {
  const r = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...(await authHeader()) },
  });
  if (!r.ok) throw errorFrom(r.status, await r.text().catch(() => ''));
  return r;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await send(path, init);
  return r.status === 204 ? (undefined as T) : ((await r.json()) as T);
}

const json = (method: string, body: unknown): RequestInit => ({
  method,
  body: JSON.stringify(body),
});

export type UploadResultKind = 'created' | 'updated' | 'deduped';
export type UploadResult = { doc: DocumentOut; kind: UploadResultKind };

/** Uses XMLHttpRequest because fetch cannot report upload progress. */
async function uploadDocument(
  file: File,
  onProgress: (fraction: number) => void,
): Promise<UploadResult> {
  const headers = await authHeader();
  const form = new FormData();
  form.append('file', file);
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', `${API_URL}/api/documents`);
    for (const [name, value] of Object.entries(headers))
      xhr.setRequestHeader(name, value);
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) onProgress(e.loaded / e.total);
    };
    xhr.onerror = () => reject(new Error('Upload failed. Check your connection.'));
    xhr.onload = () => {
      if (xhr.status < 200 || xhr.status >= 300) {
        reject(errorFrom(xhr.status, xhr.responseText));
        return;
      }
      const doc = JSON.parse(xhr.responseText) as DocumentOut;
      // 201 is a new document. 200 is one that already existed: either its
      // content changed and it is being processed again, or it is identical.
      const existing = isProcessing(doc) ? 'updated' : 'deduped';
      resolve({ doc, kind: xhr.status === 201 ? 'created' : existing });
    };
    xhr.send(form);
  });
}

export function isProcessing(doc: DocumentOut): boolean {
  return doc.status !== 'ready' && doc.status !== 'failed';
}

export const api = {
  listModels: () => request<ChatModel[]>('/api/models'),

  listThreads: () => request<Thread[]>('/api/threads'),
  createThread: () => request<Thread>('/api/threads', json('POST', {})),
  updateThread: (id: string, changes: { title?: string; starred?: boolean }) =>
    request<Thread>(`/api/threads/${id}`, json('PATCH', changes)),
  deleteThread: (id: string) =>
    request<void>(`/api/threads/${id}`, { method: 'DELETE' }),
  searchThreads: (text: string) =>
    request<Thread[]>(`/api/threads/search?q=${encodeURIComponent(text)}`),

  listMessages: (id: string) =>
    request<Message[]>(`/api/threads/${id}/messages`),
  /** Returns the raw response, to be read as a stream. */
  sendMessage: (id: string, question: Question, signal: AbortSignal) =>
    send(`/api/threads/${id}/messages`, { ...json('POST', question), signal }),
  rateMessage: (threadId: string, messageId: string, value: Rating) =>
    request<void>(
      `/api/threads/${threadId}/messages/${messageId}/feedback`,
      json('PUT', { value }),
    ),

  listDocuments: () => request<DocumentOut[]>('/api/documents'),
  uploadDocument,
  previewDocument: (id: string) =>
    request<DocumentText>(`/api/documents/${id}/preview`),
  reprocessDocument: (id: string) =>
    request<void>(`/api/documents/${id}/reprocess`, { method: 'POST' }),
  downloadDocument: async (id: string) => {
    const { url } = await request<{ url: string }>(
      `/api/documents/${id}/download`,
    );
    window.location.assign(url);
  },
  deleteDocument: (id: string) =>
    request<void>(`/api/documents/${id}`, { method: 'DELETE' }),

  /** Null if the user needs an invitation. */
  getWorkspace: () => request<Workspace | null>('/api/workspace'),
  updateWorkspace: (changes: { name?: string; members_can_upload?: boolean }) =>
    request<void>('/api/workspace', json('PATCH', changes)),
  listMembers: () => request<Member[]>('/api/workspace/members'),
  setRole: (userId: string, role: Role) =>
    request<void>(`/api/workspace/members/${userId}`, json('PATCH', { role })),
  removeMember: (userId: string) =>
    request<void>(`/api/workspace/members/${userId}`, { method: 'DELETE' }),
  listInvitations: () => request<Invitation[]>('/api/workspace/invitations'),
  createInvitation: (email: string, role: Role) =>
    request<{ id: string; token: string }>(
      '/api/workspace/invitations',
      json('POST', { email, role }),
    ),
  revokeInvitation: (id: string) =>
    request<void>(`/api/workspace/invitations/${id}`, { method: 'DELETE' }),
  listApiKeys: () => request<ApiKey[]>('/api/workspace/api-keys'),
  createApiKey: (name: string, expiresInDays: number | null) =>
    request<{ id: string; key: string }>(
      '/api/workspace/api-keys',
      json('POST', { name, expires_in_days: expiresInDays }),
    ),
  revokeApiKey: (id: string) =>
    request<void>(`/api/workspace/api-keys/${id}`, { method: 'DELETE' }),
  /** Works before signing in. */
  previewInvitation: async (token: string) => {
    const r = await fetch(`${API_URL}/api/invitations/preview`, {
      ...json('POST', { token }),
      headers: { 'Content-Type': 'application/json' },
    });
    if (!r.ok) throw errorFrom(r.status, await r.text().catch(() => ''));
    return (await r.json()) as InvitationPreview;
  },
  acceptInvitation: (token: string) =>
    request<void>('/api/invitations/accept', json('POST', { token })),
};
