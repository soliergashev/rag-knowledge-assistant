import { useCallback, useEffect, useState } from 'react';
import { api } from '../lib/api';
import { parseSSE } from '../lib/stream';
import type { Message } from '../types/api';

interface UseChatOptions {
  threadId: string | null;
  onTitle?: (threadId: string, title: string) => void;
}

export function useChat({ threadId, onTitle }: UseChatOptions) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [isStreaming, setIsStreaming] = useState(false);
  const [activeTool, setActiveTool] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!threadId) {
      setMessages([]);
      return;
    }
    let cancelled = false;
    api
      .listMessages(threadId)
      .then((msgs) => {
        if (!cancelled) setMessages(msgs);
      })
      .catch((e: unknown) => {
        if (!cancelled) setError(e instanceof Error ? e.message : String(e));
      });
    return () => {
      cancelled = true;
    };
  }, [threadId]);

  const send = useCallback(
    async (content: string) => {
      if (!threadId) return;
      setError(null);
      setIsStreaming(true);
      const userMsg: Message = {
        id: `local-user-${Date.now()}`,
        role: 'user',
        content,
      };
      const assistantMsg: Message = {
        id: `local-assistant-${Date.now()}`,
        role: 'assistant',
        content: '',
      };
      setMessages((prev) => [...prev, userMsg, assistantMsg]);

      try {
        const res = await api.sendMessage(threadId, content);
        for await (const event of parseSSE(res)) {
          switch (event.type) {
            case 'delta':
              setMessages((prev) => {
                const next = [...prev];
                const last = next[next.length - 1];
                if (last && last.role === 'assistant') {
                  next[next.length - 1] = {
                    ...last,
                    content: last.content + event.content,
                  };
                }
                return next;
              });
              break;
            case 'tool_start':
              setActiveTool(event.tool);
              break;
            case 'tool_end':
              setActiveTool(null);
              if (event.sources && event.sources.length > 0) {
                const incoming = event.sources;
                setMessages((prev) => {
                  const next = [...prev];
                  const last = next[next.length - 1];
                  if (last && last.role === 'assistant') {
                    next[next.length - 1] = {
                      ...last,
                      sources: [...(last.sources ?? []), ...incoming],
                    };
                  }
                  return next;
                });
              }
              break;
            case 'title':
              onTitle?.(threadId, event.title);
              break;
            case 'done':
              setIsStreaming(false);
              setActiveTool(null);
              break;
            case 'error':
              setError(event.message);
              setIsStreaming(false);
              setActiveTool(null);
              break;
          }
        }
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e));
      } finally {
        setIsStreaming(false);
        setActiveTool(null);
      }
    },
    [threadId, onTitle],
  );

  return { messages, send, isStreaming, activeTool, error };
}
