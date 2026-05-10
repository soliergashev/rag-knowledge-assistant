import { useEffect, useRef, useState } from 'react';
import { useDocuments } from '../hooks/useDocuments';
import { DocumentDropzone } from '../components/DocumentDropzone';
import { DocumentList } from '../components/DocumentList';
import { TopNav } from '../components/TopNav';

type Notice =
  | { kind: 'deduped'; filename: string }
  | { kind: 'updated'; filename: string };

export default function DocumentsPage() {
  const { documents, upload, remove, isUploading, error } = useDocuments();
  const [notice, setNotice] = useState<Notice | null>(null);
  const noticeTimer = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (noticeTimer.current) window.clearTimeout(noticeTimer.current);
    };
  }, []);

  const flashNotice = (n: Notice) => {
    setNotice(n);
    if (noticeTimer.current) window.clearTimeout(noticeTimer.current);
    noticeTimer.current = window.setTimeout(() => setNotice(null), 3000);
  };

  const handleUpload = async (file: File) => {
    const { doc, kind } = await upload(file);
    if (kind === 'deduped') flashNotice({ kind, filename: doc.filename });
    else if (kind === 'updated') flashNotice({ kind, filename: doc.filename });
    return doc;
  };

  return (
    <div className="flex h-full flex-col bg-slate-50">
      <TopNav />
      <div className="mx-auto w-full max-w-4xl flex-1 overflow-y-auto p-6">
        <h1 className="mb-4 text-xl font-semibold text-slate-900">Documents</h1>
        <DocumentDropzone onUpload={handleUpload} isUploading={isUploading} />
        {notice && (
          <div className="mt-3 rounded border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-700">
            {notice.kind === 'deduped' ? (
              <>
                ✓ Already in your library —{' '}
                <span className="font-medium">{notice.filename}</span>
              </>
            ) : (
              <>
                ↻ Updating <span className="font-medium">{notice.filename}</span> —
                only changed chunks will be re-embedded
              </>
            )}
          </div>
        )}
        {error && (
          <div className="mt-4 rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
            {error}
          </div>
        )}
        <div className="mt-6">
          <DocumentList documents={documents} onDelete={remove} />
        </div>
      </div>
    </div>
  );
}
