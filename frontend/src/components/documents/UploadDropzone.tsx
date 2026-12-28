import { useState } from 'react';
import { Upload as UploadIcon, X } from 'lucide-react';
import { useApp } from '../../hooks/useApp';
import { cn } from '../../lib/utils';

export function UploadDropzone({ onBrowse }: { onBrowse: () => void }) {
  const { library, uploadFiles } = useApp();
  const [over, setOver] = useState(false);

  return (
    <>
      <button
        type="button"
        onClick={onBrowse}
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setOver(false);
          void uploadFiles([...e.dataTransfer.files]);
        }}
        className={cn(
          'mb-7 mt-4 flex w-full flex-col items-center gap-2.5 rounded-[9px] border-[1.5px] border-dashed border-drop-edge bg-drop p-[30px] text-drop-ink transition duration-150 hover:border-brand',
          over && 'scale-[1.01] border-brand',
        )}
      >
        <UploadIcon size={29} strokeWidth={1.75} />
        Drop files here or click to browse
        <span className="text-[13px] text-muted">
          PDF, DOCX, HTML, Markdown or TXT · 5 MiB per file
        </span>
      </button>
      {library.uploads.length > 0 && (
        <ul className="mb-7 space-y-2" aria-label="Uploads">
          {library.uploads.map((u) => (
            <li
              key={u.key}
              className="animate-rise rounded-[9px] border border-line bg-card px-4 py-3"
            >
              <div className="flex items-center gap-3">
                <span className="min-w-0 truncate font-medium">{u.name}</span>
                {u.error ? (
                  <>
                    <span className="min-w-0 flex-1 text-danger-ink">{u.error}</span>
                    <button
                      type="button"
                      className="icon-btn p-1"
                      aria-label={`Dismiss ${u.name}`}
                      onClick={() => library.dismissUpload(u.key)}
                    >
                      <X size={16} />
                    </button>
                  </>
                ) : (
                  <span className="ml-auto text-[13px] text-muted">
                    {u.progress < 1 ? `${Math.round(u.progress * 100)}%` : 'Saving…'}
                  </span>
                )}
              </div>
              {!u.error && (
                <div
                  role="progressbar"
                  aria-label={u.name}
                  aria-valuenow={Math.round(u.progress * 100)}
                  className="mt-2 h-1 overflow-hidden rounded-full bg-chip"
                >
                  <div
                    className="h-full bg-primary transition-[width] duration-200"
                    style={{ width: `${u.progress * 100}%` }}
                  />
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
