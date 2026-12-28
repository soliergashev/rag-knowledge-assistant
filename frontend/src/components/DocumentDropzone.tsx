import { useRef, useState } from 'react';
import { cn } from '../lib/utils';

const ALLOWED_EXTS = ['.pdf', '.docx', '.html', '.htm', '.md', '.txt'];
const MAX_BYTES = 5 * 1024 * 1024;

export function DocumentDropzone({
  onUpload,
  isUploading,
}: {
  onUpload: (file: File) => Promise<unknown>;
  isUploading: boolean;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragOver, setDragOver] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);

  const handle = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    setLocalError(null);
    for (const file of Array.from(files)) {
      const dot = file.name.lastIndexOf('.');
      const ext = dot >= 0 ? file.name.slice(dot).toLowerCase() : '';
      if (!ALLOWED_EXTS.includes(ext)) {
        setLocalError(
          `${file.name}: only ${ALLOWED_EXTS.join(', ')} files allowed`,
        );
        continue;
      }
      if (file.size > MAX_BYTES) {
        setLocalError(`${file.name}: exceeds 5 MiB limit`);
        continue;
      }
      try {
        await onUpload(file);
      } catch (e) {
        setLocalError(e instanceof Error ? e.message : String(e));
      }
    }
  };

  return (
    <div>
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragOver(true);
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragOver(false);
          void handle(e.dataTransfer.files);
        }}
        onClick={() => inputRef.current?.click()}
        className={cn(
          'flex cursor-pointer items-center justify-center rounded-lg border-2 border-dashed px-6 py-10 text-sm transition',
          dragOver
            ? 'border-slate-900 bg-slate-100'
            : 'border-slate-300 bg-white',
          isUploading && 'pointer-events-none opacity-50',
        )}
      >
        <div className="text-center text-slate-500">
          <div>
            {isUploading
              ? 'Uploading…'
              : 'Drop a PDF, Word, HTML, Markdown or text file here, or click to choose'}
          </div>
          <div className="mt-1 text-xs text-slate-400">Max 5 MiB</div>
        </div>
        <input
          ref={inputRef}
          type="file"
          accept={ALLOWED_EXTS.join(',')}
          multiple
          className="hidden"
          onChange={(e) => void handle(e.target.files)}
        />
      </div>
      {localError && (
        <div className="mt-2 text-sm text-red-600">{localError}</div>
      )}
    </div>
  );
}
