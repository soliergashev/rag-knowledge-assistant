import { supabase } from './supabase';
import type { DocumentOut, Message, Thread } from '../types/api';

const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000';

async function authHeader(): Promise<HeadersInit> {
  const { data } = await supabase.auth.getSession();
  const token = data.session?.access_token;
  if (!token) throw new Error('not authenticated');
  return { Authorization: `Bearer ${token}` };
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = {
    'Content-Type': 'application/json',
    ...(await authHeader()),
    ...(init.headers ?? {}),
  };
  const r = await fetch(`${API_URL}${path}`, { ...init, headers });
  if (!r.ok) {
    const text = await r.text().catch(() => '');
    throw new Error(`HTTP ${r.status}: ${text || r.statusText}`);
  }
  if (r.status === 204) return undefined as T;
  return (await r.json()) as T;
}

export const api = {
  listThreads: () => request<Thread[]>('/api/threads'),
  createThread: (title?: string) =>
    request<Thread>('/api/threads', {
      method: 'POST',
      body: JSON.stringify({ title: title ?? null }),
    }),
  deleteThread: (id: string) =>
    request<void>(`/api/threads/${id}`, { method: 'DELETE' }),
  listMessages: (id: string) =>
    request<Message[]>(`/api/threads/${id}/messages`),
  // Returns the raw Response for streaming consumption.
  sendMessage: async (id: string, content: string): Promise<Response> => {
    const headers = {
      'Content-Type': 'application/json',
      ...(await authHeader()),
    };
    const r = await fetch(`${API_URL}/api/threads/${id}/messages`, {
      method: 'POST',
      headers,
      body: JSON.stringify({ content }),
    });
    if (!r.ok) {
      const text = await r.text().catch(() => '');
      throw new Error(`HTTP ${r.status}: ${text || r.statusText}`);
    }
    return r;
  },

  listDocuments: () => request<DocumentOut[]>('/api/documents'),
  uploadDocument: async (file: File): Promise<UploadResult> => {
    const fd = new FormData();
    fd.append('file', file);
    // Don't set Content-Type — fetch must add the multipart boundary itself.
    const r = await fetch(`${API_URL}/api/documents`, {
      method: 'POST',
      headers: await authHeader(),
      body: fd,
    });
    if (!r.ok) {
      const text = await r.text().catch(() => '');
      throw new Error(`HTTP ${r.status}: ${text || r.statusText}`);
    }
    const doc = (await r.json()) as DocumentOut;
    // Discriminate the three outcomes:
    //   201 → created (fresh insert)
    //   200 + status in flight → updated (incremental re-ingest scheduled)
    //   200 + terminal status → deduped (existing row returned, no work scheduled)
    let kind: UploadResultKind;
    if (r.status === 201) {
      kind = 'created';
    } else if (
      doc.status === 'pending' ||
      doc.status === 'chunking' ||
      doc.status === 'embedding'
    ) {
      kind = 'updated';
    } else {
      kind = 'deduped';
    }
    return { doc, kind };
  },
  deleteDocument: (id: string) =>
    request<void>(`/api/documents/${id}`, { method: 'DELETE' }),
};

export type UploadResultKind = 'created' | 'updated' | 'deduped';
export type UploadResult = { doc: DocumentOut; kind: UploadResultKind };
