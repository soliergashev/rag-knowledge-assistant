import { useState } from 'react';
import { Download, Eye, MessageSquare, MoreHorizontal, RefreshCw, Trash2 } from 'lucide-react';
import { useApp } from '../../hooks/useApp';
import { useAuth } from '../../hooks/useAuth';
import { useWorkspace } from '../../hooks/useWorkspace';
import { api } from '../../lib/api';
import { capitalize, errorText, formatBytes, formatDate } from '../../lib/format';
import type { DocumentOut } from '../../types/api';
import { ConfirmDialog } from '../ui/ConfirmDialog';
import { FileIcon } from '../ui/FileIcon';
import { MenuItem, Popover } from '../ui/Popover';
import { DocumentPreview } from './DocumentPreview';
import { DocumentStatusTag } from './DocumentStatusTag';

const CELL = 'border-b border-line p-3 group-last:border-0';

export function DocumentTable({
  documents,
  emptyText,
}: {
  documents: DocumentOut[];
  emptyText: string;
}) {
  const { library } = useApp();
  const { user } = useAuth();
  const { members } = useWorkspace();
  const uploader = (d: DocumentOut) =>
    d.user_id === user?.id
      ? 'you'
      : (members.find((m) => m.user_id === d.user_id)?.email ??
        'a former member');
  const [previewing, setPreviewing] = useState<DocumentOut | null>(null);
  const [deleting, setDeleting] = useState<DocumentOut | null>(null);

  return (
    <div className="mt-[18px] overflow-x-auto rounded-[13px] border border-line">
      <table className="w-full whitespace-nowrap text-left">
        <thead className="bg-quote text-[13px] text-muted">
          <tr>
            {['Document', 'Status', 'Category', 'Passages', 'Added'].map((name) => (
              <th key={name} className="border-b border-line p-3 font-medium">
                {name}
              </th>
            ))}
            <th className="border-b border-line p-3">
              <span className="sr-only">Actions</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {documents.map((d) => (
            <tr key={d.id} className="group">
              <td className={CELL}>
                <button
                  type="button"
                  className="btn p-1 text-left"
                  onClick={() => setPreviewing(d)}
                >
                  <FileIcon filename={d.filename} />
                  <span className="block max-w-[245px]">
                    <span className="block truncate" title={d.filename}>
                      {d.filename}
                    </span>
                    <span className="mt-1 block text-[13px] text-muted">
                      {formatBytes(d.byte_size)}
                    </span>
                  </span>
                </button>
              </td>
              <td className={CELL}>
                <DocumentStatusTag document={d} />
                {d.error && (
                  <div className="mt-1 max-w-[220px] whitespace-normal text-xs text-danger-ink">
                    {d.error}
                  </div>
                )}
              </td>
              <td className={CELL}>
                {d.metadata?.category ? capitalize(d.metadata.category) : '–'}
              </td>
              <td className={CELL}>{d.chunk_count || '–'}</td>
              <td className={CELL}>
                {formatDate(d.created_at)}
                {members.length > 1 && (
                  <div
                    className="mt-1 max-w-[180px] truncate text-[13px] text-muted"
                    title={uploader(d)}
                  >
                    by {uploader(d)}
                  </div>
                )}
              </td>
              <td className={CELL}>
                <DocumentMenu
                  document={d}
                  onPreview={() => setPreviewing(d)}
                  onDelete={() => setDeleting(d)}
                />
              </td>
            </tr>
          ))}
          {documents.length === 0 && (
            <tr>
              <td colSpan={6} className="p-8 text-center text-muted">
                {emptyText}
              </td>
            </tr>
          )}
        </tbody>
      </table>
      {previewing && (
        <DocumentPreview
          document={previewing}
          onClose={() => setPreviewing(null)}
        />
      )}
      {deleting && (
        <ConfirmDialog
          title="Delete document?"
          message={`${deleting.filename} will be deleted and can no longer be searched. Answers that already quote it keep their excerpts.`}
          action="Delete document"
          onConfirm={() => library.remove(deleting.id)}
          onClose={() => setDeleting(null)}
        />
      )}
    </div>
  );
}

function DocumentMenu({
  document: doc,
  onPreview,
  onDelete,
}: {
  document: DocumentOut;
  onPreview: () => void;
  onDelete: () => void;
}) {
  const { startChat, library, toast } = useApp();
  const manage = useWorkspace().canManage(doc);
  return (
    <Popover
      label={`Actions for ${doc.filename}`}
      width={230}
      trigger={<MoreHorizontal size={18} />}
    >
      {(close) => {
        const run = (action: () => void) => () => {
          close();
          action();
        };
        return (
          <>
            <MenuItem icon={<Eye size={16} />} onClick={run(onPreview)}>
              Preview
            </MenuItem>
            {manage && (doc.needs_reprocessing || doc.status === 'failed') && (
              <MenuItem
                icon={<RefreshCw size={16} />}
                onClick={run(() => {
                  library
                    .reprocess(doc.id)
                    .catch((e: unknown) => toast(errorText(e)));
                })}
              >
                {doc.status === 'failed' ? 'Try again' : 'Reprocess'}
              </MenuItem>
            )}
            {doc.status === 'ready' && !doc.needs_reprocessing && (
              <MenuItem
                icon={<MessageSquare size={16} />}
                onClick={run(() => startChat([doc.id]))}
              >
                Ask about this document
              </MenuItem>
            )}
            <MenuItem
              icon={<Download size={16} />}
              onClick={run(() => {
                api
                  .downloadDocument(doc.id)
                  .catch((e: unknown) => toast(errorText(e)));
              })}
            >
              Download original
            </MenuItem>
            {manage && (
              <MenuItem
                danger
                icon={<Trash2 size={16} />}
                onClick={run(onDelete)}
              >
                Delete
              </MenuItem>
            )}
          </>
        );
      }}
    </Popover>
  );
}
