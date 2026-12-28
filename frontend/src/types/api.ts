export interface Thread {
  id: string;
  title: string;
  starred: boolean;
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
  excerpt?: string | null;
  page_start?: number | null;
  page_end?: number | null;
}

/** Where an answer came from. Decided by the backend, never from the text. */
export type Origin = 'documents' | 'general' | 'not_found';
export type AnswerMode = 'documents' | 'auto';
export type Rating = 1 | -1 | null;

export interface Message {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  created_at?: string | null;
  sources?: Source[];
  origin?: Origin | null;
  feedback?: Rating;
  /** Id of the model that wrote it; missing on older answers. */
  model?: string | null;
}

export interface ChatModel {
  id: string;
  label: string;
  local: boolean;
  available: boolean;
}

export interface Question {
  content: string;
  mode: AnswerMode;
  /** Undefined uses the server's default. */
  model?: string;
  /** Null searches the whole library. */
  document_ids: string[] | null;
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
  /** Indexed with another search model, so questions do not reach it. */
  needs_reprocessing?: boolean;
  metadata?: {
    summary?: string;
    category?: string;
    tags?: string[];
  };
  created_at: string;
  updated_at: string;
}

export interface DocumentText {
  text: string;
  truncated: boolean;
}
