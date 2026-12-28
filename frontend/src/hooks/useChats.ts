import { useCallback, useRef, useState } from 'react';
import { api } from '../lib/api';
import { errorText } from '../lib/format';
import { parseSSE } from '../lib/stream';
import type { Message, Question, Rating } from '../types/api';

export interface Chat {
  messages: Message[];
  loaded: boolean;
  streaming: boolean;
  searching: boolean;
  error: string | null;
}

export const EMPTY_CHAT: Chat = {
  messages: [],
  loaded: false,
  streaming: false,
  searching: false,
  error: null,
};

interface Options {
  onTitle: (threadId: string, title: string) => void;
  onActivity: (threadId: string) => void;
}

/**
 * Messages of every chat opened in this session. Kept above the pages, so an
 * answer keeps streaming while the user looks at another chat or the library.
 */
export function useChats({ onTitle, onActivity }: Options) {
  const [chats, setChats] = useState<Record<string, Chat>>({});
  const running = useRef(new Map<string, AbortController>());

  const patch = useCallback(
    (threadId: string, change: (chat: Chat) => Partial<Chat>) =>
      setChats((prev) => {
        const chat = prev[threadId] ?? EMPTY_CHAT;
        return { ...prev, [threadId]: { ...chat, ...change(chat) } };
      }),
    [],
  );

  const load = useCallback(
    async (threadId: string) => {
      // While an answer streams, the messages here are newer than the server's.
      const busy = () => running.current.has(threadId);
      if (busy()) return;
      try {
        const messages = await api.listMessages(threadId);
        if (!busy()) patch(threadId, () => ({ messages, loaded: true, error: null }));
      } catch (e) {
        if (!busy()) patch(threadId, () => ({ loaded: true, error: errorText(e) }));
      }
    },
    [patch],
  );

  const send = useCallback(
    async (threadId: string, question: Question) => {
      if (running.current.has(threadId)) return;
      const controller = new AbortController();
      running.current.set(threadId, controller);
      onActivity(threadId);

      const updateAnswer = (change: (answer: Message) => Partial<Message>) =>
        patch(threadId, ({ messages }) => {
          const answer = messages[messages.length - 1];
          return {
            messages: [...messages.slice(0, -1), { ...answer, ...change(answer) }],
          };
        });

      patch(threadId, ({ messages }) => ({
        messages: [
          ...messages,
          { id: crypto.randomUUID(), role: 'user', content: question.content },
          { id: crypto.randomUUID(), role: 'assistant', content: '' },
        ],
        loaded: true,
        streaming: true,
        error: null,
      }));

      try {
        const response = await api.sendMessage(threadId, question, controller.signal);
        for await (const event of parseSSE(response)) {
          switch (event.type) {
            case 'start':
              updateAnswer(() => ({ id: event.message_id, model: event.model }));
              break;
            case 'delta':
              updateAnswer((a) => ({ content: a.content + event.content }));
              break;
            case 'tool_start':
              patch(threadId, () => ({ searching: true }));
              break;
            case 'tool_end':
              patch(threadId, () => ({ searching: false }));
              break;
            case 'origin':
              updateAnswer(() => ({ origin: event.origin }));
              break;
            case 'sources':
              updateAnswer(() => ({ sources: event.sources, origin: event.origin }));
              break;
            case 'title':
              onTitle(threadId, event.title);
              break;
            case 'error':
              patch(threadId, () => ({ error: event.message }));
              break;
          }
        }
      } catch (e) {
        if (!controller.signal.aborted)
          patch(threadId, () => ({ error: errorText(e) }));
      } finally {
        running.current.delete(threadId);
        patch(threadId, ({ messages }) => ({
          // Nothing arrived: drop the empty answer.
          messages: messages[messages.length - 1]?.content
            ? messages
            : messages.slice(0, -1),
          streaming: false,
          searching: false,
        }));
      }
    },
    [patch, onTitle, onActivity],
  );

  const stop = useCallback((threadId: string) => {
    running.current.get(threadId)?.abort();
  }, []);

  const rate = useCallback(
    async (threadId: string, message: Message, value: Rating) => {
      const show = (feedback: Rating | undefined) =>
        patch(threadId, ({ messages }) => ({
          messages: messages.map((m) =>
            m.id === message.id ? { ...m, feedback } : m,
          ),
        }));
      show(value);
      try {
        await api.rateMessage(threadId, message.id, value);
      } catch (e) {
        show(message.feedback);
        throw e;
      }
    },
    [patch],
  );

  return { chats, load, send, stop, rate };
}
