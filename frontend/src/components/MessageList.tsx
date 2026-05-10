import { useEffect, useRef } from 'react';
import { MessageBubble } from './MessageBubble';
import type { Message } from '../types/api';

interface Props {
  messages: Message[];
  activeTool: string | null;
}

export function MessageList({ messages, activeTool }: Props) {
  const endRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [messages]);

  if (messages.length === 0) {
    return (
      <div className="flex h-full items-center justify-center text-slate-400">
        Ask me anything about the seeded documents.
      </div>
    );
  }

  return (
    <div className="flex h-full flex-col gap-3 overflow-y-auto p-6">
      {messages.map((m, i) => {
        const isLast = i === messages.length - 1;
        const isAssistant = m.role === 'assistant';
        return (
          <MessageBubble
            key={m.id}
            msg={m}
            toolBadge={isLast && isAssistant ? activeTool : null}
          />
        );
      })}
      <div ref={endRef} />
    </div>
  );
}
