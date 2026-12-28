export interface Thread {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface Source {
  document_id: string;
  document_name: string;
  chunk_index: number;
  score: number;
  category?: string | null;
  number?: number | null;
}

export interface Message {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  created_at?: string | null;
  sources?: Source[];
}

export type DocumentStatus =
  | 'pending'
  | 'chunking'
  | 'embedding'
  | 'ready'
  | 'failed';

export interface DocumentOut {
  id: string;
  filename: string;
  byte_size: number;
  status: DocumentStatus;
  error: string | null;
  chunk_count: number;
  metadata?: {
    summary?: string;
    category?: string;
    tags?: string[];
  };
  created_at: string;
  updated_at: string;
}
