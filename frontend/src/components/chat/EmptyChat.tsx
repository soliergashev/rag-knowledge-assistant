import { Upload } from 'lucide-react';
import { Link } from 'react-router-dom';
import { useApp } from '../../hooks/useApp';
import { useWorkspace } from '../../hooks/useWorkspace';
import { Logo } from '../ui/Logo';

/** Suggestions name the user's own documents, never sample ones. */
export function EmptyChat({ onAsk }: { onAsk: (question: string) => void }) {
  const { library, selected } = useApp();
  const { canUpload } = useWorkspace();
  const pool = selected.length > 0 ? selected : library.documents;
  const ready = pool
    .filter((d) => d.status === 'ready' && !d.needs_reprocessing)
    .slice(0, 3);

  return (
    <div className="min-h-0 flex-1 overflow-y-auto">
      <div className="mx-auto mt-[12vh] w-[91%] max-w-[800px] animate-rise pb-5 text-center">
        <Logo className="mx-auto h-[54px] w-[54px]" />
        <h2 className="mt-4 text-[28px] font-semibold tracking-tight">
          Ask your documents
        </h2>
        <p className="mb-5 mt-2 text-base text-prose">
          {library.documents.length > 0 || library.loading
            ? 'Choose documents below or search your whole library.'
            : canUpload
              ? 'Upload a document to get answers with sources.'
              : 'There are no documents yet. An admin can add them.'}
        </p>
        {canUpload && !library.loading && library.documents.length === 0 && (
          <Link to="/documents" className="btn-primary">
            <Upload size={18} />
            Upload documents
          </Link>
        )}
        <div className="flex flex-wrap justify-center gap-3">
          {ready.map((d) => {
            const question = `What are the main points of ${d.filename}?`;
            return (
              <button
                key={d.id}
                type="button"
                className="btn max-w-full border border-line"
                onClick={() => onAsk(question)}
              >
                <span className="truncate">{question}</span>
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}
