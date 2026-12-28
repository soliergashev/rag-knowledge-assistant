import type { Source, Thread } from '../types/api';

export function errorText(e: unknown): string {
  return e instanceof Error ? e.message : String(e);
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KiB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MiB`;
}

export function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  });
}

export function capitalize(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export function plural(count: number, noun: string): string {
  return `${count} ${noun}${count === 1 ? '' : 's'}`;
}

/** "Page 4" or "Pages 4–5"; null for files that have no pages. */
export function pageLabel({ page_start, page_end }: Source): string | null {
  if (page_start == null) return null;
  return page_end == null || page_end === page_start
    ? `Page ${page_start}`
    : `Pages ${page_start}–${page_end}`;
}

const MARKER = /[ \t]*\[\d+(?:\s*,\s*\d+)*\]/g;

export function withoutMarkers(answer: string): string {
  return answer.replace(MARKER, '');
}

/** Starred chats first, then the rest by last activity. */
export function groupThreads(threads: Thread[]): [string, Thread[]][] {
  const midnight = new Date().setHours(0, 0, 0, 0);
  const day = 24 * 60 * 60 * 1000;
  const groupOf = (t: Thread): string => {
    if (t.starred) return 'Starred';
    const at = new Date(t.updated_at).getTime();
    if (at >= midnight) return 'Today';
    if (at >= midnight - day) return 'Yesterday';
    if (at >= midnight - 7 * day) return 'Previous 7 days';
    if (at >= midnight - 30 * day) return 'Previous 30 days';
    return 'Older';
  };
  const order = [
    'Starred',
    'Today',
    'Yesterday',
    'Previous 7 days',
    'Previous 30 days',
    'Older',
  ];
  return order
    .map((name): [string, Thread[]] => [
      name,
      threads.filter((t) => groupOf(t) === name),
    ])
    .filter(([, group]) => group.length > 0);
}
