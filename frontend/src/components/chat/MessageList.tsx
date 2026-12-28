import { useEffect, useRef } from 'react';
import type { Chat } from '../../hooks/useChats';
import { AssistantMessage } from './AssistantMessage';

const NEAR_BOTTOM = 120;

export function MessageList({ threadId, chat }: { threadId: string; chat: Chat }) {
  const { messages, streaming, searching, error } = chat;
  const pane = useRef<HTMLDivElement>(null);
  const following = useRef(true);
  const count = messages.length;

  // A new question always scrolls into view.
  useEffect(() => {
    following.current = true;
  }, [count, threadId]);

  // Follow the answer while it is written, unless the user scrolled up.
  useEffect(() => {
    const el = pane.current;
    if (el && following.current) el.scrollTop = el.scrollHeight;
  }, [messages, error]);

  return (
    <div
      ref={pane}
      className="min-h-0 flex-1 overflow-y-auto"
      onScroll={(e) => {
        const el = e.currentTarget;
        following.current =
          el.scrollHeight - el.scrollTop - el.clientHeight < NEAR_BOTTOM;
      }}
    >
      <div className="mx-auto w-[91%] max-w-[800px] pb-5 pt-[clamp(22px,4vh,50px)]">
        {messages.map((message, i) => {
          if (message.role === 'user')
            return (
              <div
                key={message.id}
                className="mb-6 ml-auto w-fit max-w-[94%] animate-rise whitespace-pre-wrap break-words rounded-[18px_18px_4px_18px] bg-question px-[19px] py-[13px] text-base leading-normal md:max-w-[86%]"
              >
                {message.content}
              </div>
            );
          const writing = streaming && i === count - 1;
          const doing =
            message.origin === 'general'
              ? 'Not in your documents. Using general knowledge…'
              : searching
                ? 'Searching your documents…'
                : 'Thinking…';
          return (
            <AssistantMessage
              key={i}
              threadId={threadId}
              message={message}
              status={writing ? doing : null}
            />
          );
        })}
        {error && (
          <p role="alert" className="mb-6 rounded-[9px] bg-danger px-4 py-3 text-danger-ink">
            {error}
          </p>
        )}
      </div>
    </div>
  );
}
