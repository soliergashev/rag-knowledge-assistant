import { useCallback, useEffect, useState } from 'react';
import { api } from '../lib/api';
import { errorText } from '../lib/format';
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
        if (!cancelled) setError(errorText(e));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const patch = useCallback((id: string, changes: Partial<Thread>) => {
    setThreads((prev) =>
      prev.map((t) => (t.id === id ? { ...t, ...changes } : t)),
    );
  }, []);

  const create = useCallback(async (): Promise<Thread> => {
    const thread = await api.createThread();
    setThreads((prev) => [thread, ...prev]);
    return thread;
  }, []);

  const update = useCallback(
    async (id: string, changes: { title?: string; starred?: boolean }) => {
      patch(id, await api.updateThread(id, changes));
    },
    [patch],
  );

  const remove = useCallback(async (id: string) => {
    await api.deleteThread(id);
    setThreads((prev) => prev.filter((t) => t.id !== id));
  }, []);

  /** Show new activity at once, matching what the server records. */
  const markActive = useCallback((id: string) => {
    setThreads((prev) => {
      const thread = prev.find((t) => t.id === id);
      if (!thread) return prev;
      const active = { ...thread, updated_at: new Date().toISOString() };
      return [active, ...prev.filter((t) => t.id !== id)];
    });
  }, []);

  return { threads, loading, error, create, update, remove, patch, markActive };
}
