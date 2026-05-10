import { cn } from '../lib/utils';
import type { Thread } from '../types/api';
import { TopNav } from './TopNav';

interface Props {
  threads: Thread[];
  activeId: string | null;
  loading: boolean;
  onSelect: (id: string) => void;
  onNew: () => void;
  onDelete: (id: string) => void;
  onSignOut: () => void;
  userEmail?: string;
}

export function ThreadSidebar({
  threads,
  activeId,
  loading,
  onSelect,
  onNew,
  onDelete,
  onSignOut,
  userEmail,
}: Props) {
  return (
    <aside className="flex h-full w-72 flex-col border-r border-slate-200 bg-white">
      <TopNav />
      <div className="border-b border-slate-200 p-3">
        <button
          type="button"
          onClick={onNew}
          className="w-full rounded-md bg-slate-900 px-3 py-2 text-sm font-medium text-white hover:bg-slate-700"
        >
          + New chat
        </button>
      </div>
      <div className="flex-1 overflow-y-auto">
        {loading && <div className="p-3 text-sm text-slate-400">Loading…</div>}
        {!loading && threads.length === 0 && (
          <div className="p-3 text-sm text-slate-400">No chats yet.</div>
        )}
        <ul>
          {threads.map((t) => (
            <li
              key={t.id}
              className={cn(
                'group flex cursor-pointer items-center justify-between border-b border-slate-100 px-3 py-2 hover:bg-slate-50',
                activeId === t.id && 'bg-slate-100',
              )}
              onClick={() => onSelect(t.id)}
            >
              <span className="truncate text-sm text-slate-700">{t.title}</span>
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  if (confirm(`Delete "${t.title}"?`)) onDelete(t.id);
                }}
                className="ml-2 hidden text-xs text-slate-400 hover:text-red-500 group-hover:inline"
                aria-label="Delete chat"
              >
                ✕
              </button>
            </li>
          ))}
        </ul>
      </div>
      <div className="border-t border-slate-200 p-3 text-xs text-slate-500">
        {userEmail && <div className="mb-2 truncate">{userEmail}</div>}
        <button
          type="button"
          onClick={onSignOut}
          className="text-slate-500 hover:text-slate-900"
        >
          Sign out
        </button>
      </div>
    </aside>
  );
}
