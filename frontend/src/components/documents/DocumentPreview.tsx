import { useEffect, useState } from 'react';
import { Download, MessageSquare } from 'lucide-react';
import { useApp } from '../../hooks/useApp';
import { api } from '../../lib/api';
import { capitalize, errorText, formatBytes, plural } from '../../lib/format';
import type { DocumentOut, DocumentText } from '../../types/api';
import { FileIcon } from '../ui/FileIcon';
import { Modal } from '../ui/Modal';

export function DocumentPreview({
  document: doc,
  onClose,
}: {
  document: DocumentOut;
  onClose: () => void;
}) {
  const { startChat, toast } = useApp();
  const [content, setContent] = useState<DocumentText | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .previewDocument(doc.id)
      .then((text) => {
        if (!cancelled) setContent(text);
      })
      .catch((e: unknown) => {
        if (!cancelled) setError(errorText(e));
      });
    return () => {
      cancelled = true;
    };
  }, [doc.id]);

  const { summary, category, tags = [] } = doc.metadata ?? {};
  const facts = [
    category && capitalize(category),
    formatBytes(doc.byte_size),
    plural(doc.chunk_count, 'passage'),
  ];

  return (
    <Modal title="Document preview" onClose={onClose} wide>
      <div className="flex items-center gap-3">
        <FileIcon filename={doc.filename} />
        <div className="min-w-0">
          <div className="break-words font-semibold">{doc.filename}</div>
          <div className="text-[13px] text-muted">
            {facts.filter(Boolean).join(' · ')}
          </div>
        </div>
      </div>
      {summary && <p className="mt-4 leading-relaxed text-prose">{summary}</p>}
      {tags.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-1.5">
          {tags.map((tag) => (
            <span key={tag} className="tag bg-chip text-muted">
              {tag}
            </span>
          ))}
        </div>
      )}
      <div
        tabIndex={0}
        aria-label="Document text"
        className="mt-4 h-[36dvh] overflow-y-auto whitespace-pre-wrap break-words rounded-[9px] border border-line bg-quote p-4 leading-relaxed text-prose"
      >
        {content?.text ??
          (error ? (
            <span className="text-danger-ink">{error}</span>
          ) : (
            <span className="animate-pulse text-muted">Reading the file…</span>
          ))}
      </div>
      <p className="mt-2 text-[13px] text-muted">
        {content?.truncated
          ? 'Showing the beginning of the document’s text.'
          : 'Text as the assistant reads it, without the original layout.'}
      </p>
      <div className="mt-4 flex flex-wrap gap-2">
        <button
          type="button"
          className="btn-primary py-2.5"
          disabled={doc.status !== 'ready'}
          onClick={() => {
            onClose();
            startChat([doc.id]);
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
              .downloadDocument(doc.id)
              .catch((e: unknown) => toast(errorText(e)))
          }
        >
          <Download size={16} />
          Download original
        </button>
      </div>
    </Modal>
  );
}
