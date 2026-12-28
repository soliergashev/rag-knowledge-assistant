import Markdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { cn } from '../lib/utils';
import type { Message } from '../types/api';
import { Citations } from './Citations';

export function MessageBubble({
  msg,
  toolBadge,
}: {
  msg: Message;
  toolBadge?: string | null;
}) {
  const isUser = msg.role === 'user';
  return (
    <div
      className={cn('flex w-full', isUser ? 'justify-end' : 'justify-start')}
    >
      <div
        className={cn(
          'max-w-[75%] rounded-2xl px-4 py-3 text-sm',
          isUser
            ? 'bg-slate-900 text-white'
            : 'border border-slate-200 bg-white text-slate-900',
        )}
      >
        {!isUser && toolBadge && (
          <div className="mb-2 inline-block rounded bg-slate-100 px-2 py-0.5 text-xs text-slate-600">
            🔍 Searching {toolBadge}…
          </div>
        )}
        {isUser ? (
          <div className="whitespace-pre-wrap">{msg.content}</div>
        ) : (
          // Images are dropped: text in an uploaded document could make the
          // model emit an image URL that leaks chat content when it loads.
          <div className="prose prose-sm prose-slate max-w-none break-words">
            <Markdown
              remarkPlugins={[remarkGfm]}
              disallowedElements={['img']}
              components={{
                a: ({ href, children }) => (
                  <a href={href} target="_blank" rel="noreferrer">
                    {children}
                  </a>
                ),
              }}
            >
              {msg.content || '\u00a0'}
            </Markdown>
          </div>
        )}
        {!isUser && <Citations sources={msg.sources} />}
      </div>
    </div>
  );
}
