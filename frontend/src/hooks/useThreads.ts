import { useCallback, useEffect, useState } from 'react';
import { api } from '../lib/api';
import type { Thread } from '../types/api';

export function useThreads() {
  const [threads, setThreads] = useState<Thread[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      setLoading(true);
      const list = await api.listThreads();
      setThreads(list);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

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

  return { threads, loading, error, refresh, create, remove, updateTitle };
}
