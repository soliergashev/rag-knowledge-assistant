import { Loader2 } from 'lucide-react';
import { cn } from '../../lib/utils';
import type { DocumentOut, DocumentStatus } from '../../types/api';

const LABELS: Record<DocumentStatus, string> = {
  pending: 'Waiting',
  chunking: 'Reading',
  embedding: 'Indexing',
  ready: 'Ready',
  failed: 'Failed',
};

export function DocumentStatusTag({ document }: { document: DocumentOut }) {
  const { status, error } = document;
  const busy = status !== 'ready' && status !== 'failed';
  return (
    <span
      title={error ?? undefined}
      className={cn(
        'tag',
        status === 'ready' && 'bg-docs text-docs-ink',
        status === 'failed' && 'bg-danger text-danger-ink',
        busy && 'bg-accent text-accent-ink',
      )}
    >
      {busy && <Loader2 size={13} className="animate-spin" />}
      {LABELS[status]}
    </span>
  );
}
