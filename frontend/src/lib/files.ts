/** Mirrors the limits the backend enforces. */
export const ACCEPTED = ['.pdf', '.docx', '.html', '.htm', '.md', '.txt'];
const MAX_BYTES = 5 * 1024 * 1024;

export function extensionOf(filename: string): string {
  const dot = filename.lastIndexOf('.');
  return dot < 0 ? '' : filename.slice(dot).toLowerCase();
}

export function rejectReason(file: File): string | null {
  if (!ACCEPTED.includes(extensionOf(file.name)))
    return 'Unsupported file type. Use PDF, DOCX, HTML, Markdown or TXT.';
  if (file.size > MAX_BYTES) return 'Larger than the 5 MiB limit.';
  return null;
}
