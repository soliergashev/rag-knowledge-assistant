import type { DocumentOut, DocumentStatus } from '../types/api';
import { cn } from '../lib/utils';

const STATUS_COLOR: Record<DocumentStatus, string> = {
  pending: 'bg-slate-100 text-slate-600',
  chunking: 'bg-amber-100 text-amber-700',
  embedding: 'bg-blue-100 text-blue-700',
  ready: 'bg-green-100 text-green-700',
  failed: 'bg-red-100 text-red-700',
};

const ACTIVE_STATUSES: ReadonlySet<DocumentStatus> = new Set([
  'pending',
  'chunking',
  'embedding',
]);

function formatBytes(b: number): string {
  if (b < 1024) return `${b} B`;
  if (b < 1024 * 1024) return `${(b / 1024).toFixed(1)} KiB`;
  return `${(b / 1024 / 1024).toFixed(1)} MiB`;
}

export function DocumentList({
  documents,
  onDelete,
}: {
  documents: DocumentOut[];
  onDelete: (id: string) => void;
}) {
  if (documents.length === 0) {
    return (
      <div className="py-8 text-center text-sm text-slate-400">
        No documents yet.
      </div>
    );
  }
  return (
    <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
      <table className="w-full text-sm">
        <thead className="bg-slate-50 text-left text-xs uppercase text-slate-500">
          <tr>
            <th className="px-3 py-2">Filename</th>
            <th className="px-3 py-2">Size</th>
            <th className="px-3 py-2">Status</th>
            <th className="px-3 py-2">Category</th>
            <th className="px-3 py-2">Chunks</th>
            <th className="px-3 py-2">Uploaded</th>
            <th className="px-3 py-2 text-right">Actions</th>
          </tr>
        </thead>
        <tbody>
          {documents.map((d) => (
            <tr key={d.id} className="border-t border-slate-100">
              <td className="px-3 py-2 font-medium text-slate-900">
                {d.filename}
              </td>
              <td className="px-3 py-2 text-slate-600">
                {formatBytes(d.byte_size)}
              </td>
              <td className="px-3 py-2">
                <span
                  className={cn(
                    'inline-flex items-center rounded-full px-2 py-0.5 text-xs',
                    STATUS_COLOR[d.status],
                  )}
                  title={d.error ?? undefined}
                >
                  {d.status}
                  {ACTIVE_STATUSES.has(d.status) && (
                    <span className="ml-1 animate-pulse">…</span>
                  )}
                </span>
                {d.error && (
                  <div className="mt-1 text-xs text-red-600">{d.error}</div>
                )}
              </td>
              <td className="px-3 py-2">
                {d.metadata?.category && (
                  <span
                    className="inline-flex rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-700"
                    title={[d.metadata.summary, d.metadata.tags?.join(', ')]
                      .filter(Boolean)
                      .join('\n\n')}
                  >
                    {d.metadata.category}
                  </span>
                )}
              </td>
              <td className="px-3 py-2 text-slate-600">{d.chunk_count}</td>
              <td className="px-3 py-2 text-slate-500">
                {new Date(d.created_at).toLocaleString()}
              </td>
              <td className="px-3 py-2 text-right">
                <button
                  onClick={() => {
                    if (window.confirm(`Delete "${d.filename}"?`)) {
                      onDelete(d.id);
                    }
                  }}
                  className="text-xs text-red-600 hover:underline"
                >
                  Delete
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
