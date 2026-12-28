import type { Source } from '../types/api';

export function Citations({ sources }: { sources?: Source[] }) {
  if (!sources || sources.length === 0) return null;
  return (
    <div className="mt-2 flex flex-wrap gap-1.5">
      {sources.map((s, i) => (
        <span
          key={`${s.document_id}-${s.chunk_index}-${i}`}
          className="inline-flex items-center gap-1 rounded-full border border-slate-200 bg-slate-50 px-2 py-0.5 text-xs text-slate-700"
          title={`${s.document_name}, part ${s.chunk_index} · text similarity ${s.score.toFixed(2)}`}
        >
          {s.number != null && (
            <span className="font-medium text-slate-900">[{s.number}]</span>
          )}
          {s.category && (
            <span className="text-[10px] uppercase text-slate-500">
              {s.category}
            </span>
          )}
          📄 {s.document_name} #{s.chunk_index}
        </span>
      ))}
    </div>
  );
}
