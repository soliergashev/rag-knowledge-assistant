import { useState } from 'react';
import { MoreHorizontal, Pencil, Star, Trash2 } from 'lucide-react';
import { useNavigate, useParams } from 'react-router-dom';
import { useApp } from '../../hooks/useApp';
import { errorText } from '../../lib/format';
import type { Thread } from '../../types/api';
import { ConfirmDialog } from '../ui/ConfirmDialog';
import { Modal } from '../ui/Modal';
import { MenuItem, Popover } from '../ui/Popover';

/** Rename, star, and delete; used in the sidebar and the chat header. */
export function ThreadMenu({
  thread,
  triggerClass,
}: {
  thread: Thread;
  triggerClass?: string;
}) {
  const { threads, chats, toast } = useApp();
  const { threadId } = useParams();
  const navigate = useNavigate();
  const [dialog, setDialog] = useState<'rename' | 'delete' | null>(null);

  const star = () =>
    threads
      .update(thread.id, { starred: !thread.starred })
      .catch((e: unknown) => toast(errorText(e)));

  const remove = async () => {
    chats.stop(thread.id);
    await threads.remove(thread.id);
    if (threadId === thread.id) navigate('/chat');
  };

  return (
    <>
      <Popover
        label="Chat options"
        trigger={<MoreHorizontal size={18} />}
        triggerClass={triggerClass}
      >
        {(close) => (
          <>
            <MenuItem
              icon={<Star size={16} />}
              onClick={() => {
                close();
                void star();
              }}
            >
              {thread.starred ? 'Remove star' : 'Star'}
            </MenuItem>
            <MenuItem
              icon={<Pencil size={16} />}
              onClick={() => {
                close();
                setDialog('rename');
              }}
            >
              Rename
            </MenuItem>
            <MenuItem
              danger
              icon={<Trash2 size={16} />}
              onClick={() => {
                close();
                setDialog('delete');
              }}
            >
              Delete
            </MenuItem>
          </>
        )}
      </Popover>
      {dialog === 'rename' && (
        <RenameDialog thread={thread} onClose={() => setDialog(null)} />
      )}
      {dialog === 'delete' && (
        <ConfirmDialog
          title="Delete this chat?"
          message={`“${thread.title}” and all its messages will be deleted. This cannot be undone.`}
          action="Delete chat"
          onConfirm={remove}
          onClose={() => setDialog(null)}
        />
      )}
    </>
  );
}

function RenameDialog({
  thread,
  onClose,
}: {
  thread: Thread;
  onClose: () => void;
}) {
  const { threads } = useApp();
  const [title, setTitle] = useState(thread.title);
  const [error, setError] = useState<string | null>(null);

  const save = async () => {
    try {
      await threads.update(thread.id, { title: title.trim() });
      onClose();
    } catch (e) {
      setError(errorText(e));
    }
  };

  return (
    <Modal title="Rename chat" onClose={onClose}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void save();
        }}
      >
        <input
          autoFocus
          className="input w-full"
          aria-label="Chat name"
          maxLength={120}
          value={title}
          onFocus={(e) => e.target.select()}
          onChange={(e) => setTitle(e.target.value)}
        />
        {error && <p className="mt-3 text-danger-ink">{error}</p>}
        <div className="mt-5 flex justify-end gap-2">
          <button type="button" className="btn" onClick={onClose}>
            Cancel
          </button>
          <button className="btn-primary py-2" disabled={!title.trim()}>
            Save
          </button>
        </div>
      </form>
    </Modal>
  );
}
