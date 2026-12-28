import { useEffect, useState } from 'react';
import { MessageSquare } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { useApp } from '../../hooks/useApp';
import { api } from '../../lib/api';
import { errorText } from '../../lib/format';
import type { Thread } from '../../types/api';
import { Modal } from '../ui/Modal';

interface Result {
  text: string;
  threads: Thread[];
  error?: string;
}

export function SearchDialog({ onClose }: { onClose: () => void }) {
  const { threads } = useApp().threads;
  const navigate = useNavigate();
  const [text, setText] = useState('');
  const [result, setResult] = useState<Result>({ text: '', threads: [] });
  const query = text.trim();

  useEffect(() => {
    if (!query) return;
    let cancelled = false;
    const timer = window.setTimeout(() => {
      api
        .searchThreads(query)
        .then((found) => {
          if (!cancelled) setResult({ text: query, threads: found });
        })
        .catch((e: unknown) => {
          if (!cancelled)
            setResult({ text: query, threads: [], error: errorText(e) });
        });
    }, 200);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [query]);

  const shown = query ? result.threads : threads.slice(0, 8);
  const open = (id: string) => {
    navigate(`/chat/${id}`);
    onClose();
  };

  return (
    <Modal title="Search chats" onClose={onClose}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (result.text === query && shown[0]) open(shown[0].id);
        }}
      >
        <input
          autoFocus
          type="search"
          className="input w-full"
          placeholder="Search titles, questions and answers"
          aria-label="Search chats"
          maxLength={200}
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
      </form>
      <div className="mt-3 min-h-[180px]" aria-live="polite">
        {shown.map((thread) => (
          <button
            key={thread.id}
            type="button"
            className="btn w-full text-left"
            onClick={() => open(thread.id)}
          >
            <MessageSquare size={16} className="flex-none text-faint" />
            <span className="truncate">{thread.title}</span>
          </button>
        ))}
        {query && result.text === query && shown.length === 0 && (
          <p className="p-3 text-muted">{result.error ?? 'No matching chats'}</p>
        )}
      </div>
    </Modal>
  );
}
