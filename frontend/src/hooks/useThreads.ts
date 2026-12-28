import { useCallback, useEffect, useState } from 'react';
import { api } from '../lib/api';
import type { Thread } from '../types/api';

export function useThreads() {
  const [threads, setThreads] = useState<Thread[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .listThreads()
      .then((list) => {
        if (!cancelled) setThreads(list);
      })
      .catch((e: unknown) => {
        if (!cancelled) setError(e instanceof Error ? e.message : String(e));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const create = useCallback(async (title?: string): Promise<Thread> => {
    const t = await api.createThread(title);
    setThreads((prev) => [t, ...prev]);
    return t;
  }, []);

  const remove = useCallback(async (id: string) => {
    await api.deleteThread(id);
    setThreads((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const updateTitle = useCallback((id: string, title: string) => {
    setThreads((prev) =>
      prev.map((t) => (t.id === id ? { ...t, title } : t)),
    );
  }, []);

  return { threads, loading, error, create, remove, updateTitle };
}
