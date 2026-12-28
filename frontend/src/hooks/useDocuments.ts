import { useCallback, useEffect, useState } from 'react';
import { api, isProcessing, type UploadResult } from '../lib/api';
import { errorText } from '../lib/format';
import { rejectReason } from '../lib/files';
import { supabase } from '../lib/supabase';
import { useWorkspace } from './useWorkspace';
import type { DocumentOut } from '../types/api';

export interface Upload {
  key: string;
  name: string;
  progress: number;
  error: string | null;
}

export function useDocuments() {
  const { workspace } = useWorkspace();
  const workspaceId = workspace.id;
  const [documents, setDocuments] = useState<DocumentOut[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [uploads, setUploads] = useState<Upload[]>([]);

  useEffect(() => {
    let cancelled = false;

    api
      .listDocuments()
      .then((d) => {
        if (!cancelled) setDocuments(d);
      })
      .catch((e: unknown) => {
        if (!cancelled) setError(errorText(e));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    const channel = supabase
      .channel(`documents-${workspaceId}`)
      .on(
        'postgres_changes',
        {
          event: '*',
          schema: 'public',
          table: 'documents',
          filter: `workspace_id=eq.${workspaceId}`,
        },
        (payload) => {
          setDocuments((prev) => {
            if (payload.eventType === 'INSERT') {
              const row = payload.new as DocumentOut;
              if (prev.some((d) => d.id === row.id)) return prev;
              return [row, ...prev];
            }
            if (payload.eventType === 'UPDATE') {
              const row = payload.new as DocumentOut;
              return prev.map((d) =>
                d.id === row.id
                  ? {
                      ...d,
                      ...row,
                      // Processing always uses the current search model.
                      needs_reprocessing:
                        d.needs_reprocessing && row.status === 'ready',
                    }
                  : d,
              );
            }
            return prev;
          });
        },
      )
      // A deletion only reports the id, so it never matches the filter above.
      .on(
        'postgres_changes',
        { event: 'DELETE', schema: 'public', table: 'documents' },
        (payload) => {
          const { id } = payload.old as { id?: string };
          setDocuments((prev) => prev.filter((d) => d.id !== id));
        },
      )
      .subscribe();

    return () => {
      cancelled = true;
      supabase.removeChannel(channel);
    };
  }, [workspaceId]);

  const updateUpload = useCallback((key: string, change: Partial<Upload>) => {
    setUploads((prev) =>
      prev.map((u) => (u.key === key ? { ...u, ...change } : u)),
    );
  }, []);

  const dismissUpload = useCallback((key: string) => {
    setUploads((prev) => prev.filter((u) => u.key !== key));
  }, []);

  /** Uploads one after another. Failures stay listed until dismissed. */
  const upload = useCallback(
    async (files: File[]): Promise<UploadResult[]> => {
      const queue = files.map((file) => ({
        file,
        item: {
          key: crypto.randomUUID(),
          name: file.name,
          progress: 0,
          error: rejectReason(file),
        },
      }));
      setUploads((prev) => [...prev, ...queue.map((q) => q.item)]);

      const results: UploadResult[] = [];
      for (const { file, item } of queue) {
        if (item.error) continue;
        try {
          const result = await api.uploadDocument(file, (progress) =>
            updateUpload(item.key, { progress }),
          );
          setDocuments((prev) => [
            result.doc,
            ...prev.filter((d) => d.id !== result.doc.id),
          ]);
          dismissUpload(item.key);
          results.push(result);
        } catch (e) {
          updateUpload(item.key, { error: errorText(e) });
        }
      }
      return results;
    },
    [dismissUpload, updateUpload],
  );

  const reprocess = useCallback(async (id: string) => {
    await api.reprocessDocument(id);
    setDocuments((prev) =>
      prev.map((d) =>
        d.id === id && !isProcessing(d)
          ? { ...d, status: 'pending', error: null, needs_reprocessing: false }
          : d,
      ),
    );
  }, []);

  /** Returns how many could not be started. */
  const reprocessAll = useCallback(
    async (ids: string[]): Promise<number> => {
      let failed = 0;
      for (const id of ids) {
        try {
          await reprocess(id);
        } catch {
          failed += 1;
        }
      }
      return failed;
    },
    [reprocess],
  );

  const remove = useCallback(async (id: string) => {
    await api.deleteDocument(id);
    setDocuments((prev) => prev.filter((d) => d.id !== id));
  }, []);

  return {
    documents,
    loading,
    error,
    uploads,
    upload,
    dismissUpload,
    reprocess,
    reprocessAll,
    remove,
  };
}
