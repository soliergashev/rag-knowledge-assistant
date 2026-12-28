import { useRef, useState } from 'react';
import { Folder, Upload } from 'lucide-react';
import { DocumentTable } from '../components/documents/DocumentTable';
import { SearchNotice } from '../components/documents/SearchNotice';
import { UploadDropzone } from '../components/documents/UploadDropzone';
import { PageHeader } from '../components/layout/PageHeader';
import { useApp } from '../hooks/useApp';
import { useWorkspace } from '../hooks/useWorkspace';
import { ACCEPTED } from '../lib/files';
import { capitalize } from '../lib/format';
import type { DocumentOut } from '../types/api';

type Order = (a: DocumentOut, b: DocumentOut) => number;

const byDate: Order = (a, b) => a.created_at.localeCompare(b.created_at);
const SORTS: Record<string, Order> = {
  'Newest first': (a, b) => byDate(b, a),
  'Oldest first': byDate,
  'Name A–Z': (a, b) => a.filename.localeCompare(b.filename),
  'Largest first': (a, b) => b.byte_size - a.byte_size,
};

export default function DocumentsPage() {
  const { library, uploadFiles } = useApp();
  const { documents, loading, error } = library;
  const { canUpload } = useWorkspace();
  const [text, setText] = useState('');
  const [category, setCategory] = useState('');
  const [sort, setSort] = useState('Newest first');
  const files = useRef<HTMLInputElement>(null);
  const browse = () => files.current?.click();

  const categories = [
    ...new Set(documents.flatMap((d) => d.metadata?.category || [])),
  ].sort();
  const shown = documents
    .filter(
      (d) =>
        (!category || d.metadata?.category === category) &&
        d.filename.toLowerCase().includes(text.trim().toLowerCase()),
    )
    .sort(SORTS[sort]);

  return (
    <>
      <PageHeader icon={<Folder size={18} />} title="Documents" />
      <div className="min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto my-5 w-[92%] max-w-[1040px] md:my-10">
          <div className="flex flex-wrap items-center gap-2.5">
            <h2 className="text-[28px] font-semibold tracking-tight">
              Document library
            </h2>
            {canUpload && (
              <button
                type="button"
                className="btn-primary ml-auto"
                onClick={browse}
              >
                <Upload size={18} />
                Upload files
              </button>
            )}
            <input
              ref={files}
              type="file"
              hidden
              multiple
              accept={ACCEPTED.join(',')}
              onChange={(e) => {
                const picked = [...(e.target.files ?? [])];
                e.target.value = '';
                void uploadFiles(picked);
              }}
            />
          </div>
          {canUpload ? (
            <UploadDropzone onBrowse={browse} />
          ) : (
            <p className="mb-6 mt-1.5 text-muted">
              Documents shared in your workspace. Only admins can add new ones.
            </p>
          )}
          <SearchNotice className="mb-4" />
          <div className="flex flex-wrap gap-2.5">
            <input
              type="search"
              className="input min-w-[180px] flex-1"
              placeholder="Search documents"
              aria-label="Search documents by name"
              value={text}
              onChange={(e) => setText(e.target.value)}
            />
            <select
              className="input"
              aria-label="Filter by category"
              value={category}
              onChange={(e) => setCategory(e.target.value)}
            >
              <option value="">All categories</option>
              {categories.map((c) => (
                <option key={c} value={c}>
                  {capitalize(c)}
                </option>
              ))}
            </select>
            <select
              className="input"
              aria-label="Sort documents"
              value={sort}
              onChange={(e) => setSort(e.target.value)}
            >
              {Object.keys(SORTS).map((name) => (
                <option key={name}>{name}</option>
              ))}
            </select>
          </div>
          {error && (
            <p role="alert" className="mt-4 rounded-[9px] bg-danger px-4 py-3 text-danger-ink">
              {error}
            </p>
          )}
          <DocumentTable
            documents={shown}
            emptyText={
              loading
                ? 'Loading documents…'
                : documents.length === 0
                  ? canUpload
                    ? 'No documents yet. Upload one to get started.'
                    : 'No documents yet. An admin can add them.'
                  : 'No documents match.'
            }
          />
        </div>
      </div>
    </>
  );
}
