import { MessageSquare, Star } from 'lucide-react';
import { Link, useParams } from 'react-router-dom';
import { useApp } from '../../hooks/useApp';
import { groupThreads } from '../../lib/format';
import { cn } from '../../lib/utils';
import { ThreadMenu } from './ThreadMenu';

export function ConversationList({ onNavigate }: { onNavigate: () => void }) {
  const { threadId } = useParams();
  const { threads, loading, error } = useApp().threads;

  if (loading)
    return (
      <div className="space-y-3 px-3 pt-7" aria-label="Loading chats">
        {[70, 90, 55].map((width) => (
          <div
            key={width}
            className="h-4 animate-pulse rounded bg-chip"
            style={{ width: `${width}%` }}
          />
        ))}
      </div>
    );
  if (error) return <p className="px-3 pt-6 text-danger-ink">{error}</p>;
  if (threads.length === 0)
    return <p className="px-3 pt-6 text-faint">Your chats will appear here.</p>;

  return groupThreads(threads).map(([name, group]) => (
    <section key={name}>
      <h2 className="mx-3 mb-2 mt-6 text-xs font-medium text-faint">{name}</h2>
      <ul>
        {group.map((thread) => {
          const active = thread.id === threadId;
          const Icon = thread.starred ? Star : MessageSquare;
          return (
            <li
              key={thread.id}
              className={cn(
                'group flex items-center rounded-[9px] transition duration-150',
                active ? 'bg-accent text-accent-ink' : 'text-nav hover:bg-hover',
              )}
            >
              <Link
                to={`/chat/${thread.id}`}
                onClick={onNavigate}
                aria-current={active ? 'page' : undefined}
                className={cn(
                  'flex min-w-0 flex-1 items-center gap-2.5 rounded-[9px] py-[11px] pl-3',
                  active && 'font-medium',
                )}
              >
                <Icon size={16} className="flex-none opacity-70" />
                <span className="truncate">{thread.title}</span>
              </Link>
              <ThreadMenu
                thread={thread}
                triggerClass={cn(
                  'icon-btn mr-1 p-1.5 md:opacity-0 md:focus-visible:opacity-100 md:group-hover:opacity-100 md:aria-expanded:opacity-100',
                  active && 'text-accent-ink',
                )}
              />
            </li>
          );
        })}
      </ul>
    </section>
  ));
}
