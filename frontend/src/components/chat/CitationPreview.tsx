import { ChevronRight, Download, MessageSquare } from 'lucide-react';
import { useApp } from '../../hooks/useApp';
import { api } from '../../lib/api';
import { capitalize, errorText, pageLabel } from '../../lib/format';
import type { Source } from '../../types/api';
import { FileIcon } from '../ui/FileIcon';
import { Modal } from '../ui/Modal';

/** The passages from one document that support an answer. */
export function CitationPreview({
  sources,
  onClose,
}: {
  sources: Source[];
  onClose: () => void;
}) {
  const { library, startChat, toast } = useApp();
  const { document_id, document_name, category } = sources[0];
  const available = library.documents.some((d) => d.id === document_id);

  return (
    <Modal title="Source details" onClose={onClose} wide>
      <div className="flex items-center gap-3">
        <FileIcon filename={document_name} />
        <div className="min-w-0">
          <div className="break-words font-semibold">{document_name}</div>
          {category && <div className="text-muted">{capitalize(category)}</div>}
        </div>
      </div>

      {sources.map((source) => (
        <section key={source.chunk_index} className="mt-4">
          {pageLabel(source) && (
            <h3 className="mb-2 text-[13px] font-medium text-muted">
              {pageLabel(source)}
            </h3>
          )}
          {source.excerpt ? (
            <blockquote className="max-h-[38dvh] overflow-y-auto whitespace-pre-wrap break-words border-l-[3px] border-brand bg-quote p-4 text-[15px] leading-relaxed text-prose">
              {source.excerpt}
            </blockquote>
          ) : (
            <p className="rounded-[9px] bg-quote p-4 text-muted">
              This answer was saved before excerpts were kept. Ask the question
              again to see the passage.
            </p>
          )}
          <details className="group mt-2 text-[13px] text-muted">
            <summary className="inline-flex cursor-pointer list-none items-center gap-1 rounded py-1">
              <ChevronRight
                size={14}
                className="transition group-open:rotate-90"
              />
              Technical details
            </summary>
            <div className="pl-[18px]">
              Text similarity {source.score.toFixed(3)} · Passage{' '}
              {source.chunk_index}
            </div>
          </details>
        </section>
      ))}

      {available ? (
        <div className="mt-5 flex flex-wrap gap-2">
          <button
            type="button"
            className="btn-primary py-2.5"
            onClick={() => {
              onClose();
              startChat([document_id]);
            }}
          >
            <MessageSquare size={16} />
            Ask this document
          </button>
          <button
            type="button"
            className="btn border border-line"
            onClick={() =>
              api
                .downloadDocument(document_id)
                .catch((e: unknown) => toast(errorText(e)))
            }
          >
            <Download size={16} />
            Download original
          </button>
        </div>
      ) : (
        !library.loading && (
          <p className="mt-4 text-muted">
            This document is no longer in your library.
          </p>
        )
      )}
    </Modal>
  );
}
