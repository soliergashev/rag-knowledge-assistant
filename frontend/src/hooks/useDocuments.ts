import { useCallback, useEffect, useState } from 'react';
import { api } from '../lib/api';
import { supabase } from '../lib/supabase';
import { useAuth } from '../contexts/AuthContext';
import type { DocumentOut } from '../types/api';

export function useDocuments() {
  const { user } = useAuth();
  const [documents, setDocuments] = useState<DocumentOut[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [isUploading, setIsUploading] = useState(false);

  useEffect(() => {
    if (!user) return;
    let cancelled = false;

    api
      .listDocuments()
      .then((d) => {
        if (!cancelled) setDocuments(d);
      })
      .catch((e: unknown) => {
        if (!cancelled) setError(e instanceof Error ? e.message : String(e));
      });

    const channel = supabase
      .channel(`documents-${user.id}`)
      .on(
        'postgres_changes',
        {
          event: '*',
          schema: 'public',
          table: 'documents',
          filter: `user_id=eq.${user.id}`,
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
                d.id === row.id ? { ...d, ...row } : d,
              );
            }
            if (payload.eventType === 'DELETE') {
              const row = payload.old as { id?: string };
              return prev.filter((d) => d.id !== row.id);
            }
            return prev;
          });
        },
      )
      .subscribe();

    return () => {
      cancelled = true;
      supabase.removeChannel(channel);
    };
  }, [user]);

  const upload = useCallback(async (file: File) => {
    setError(null);
    setIsUploading(true);
    try {
      const result = await api.uploadDocument(file);
      setDocuments((prev) =>
        prev.some((d) => d.id === result.doc.id)
          ? prev
          : [result.doc, ...prev],
      );
      return result;
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      setError(msg);
      throw e;
    } finally {
      setIsUploading(false);
    }
  }, []);

  const remove = useCallback(async (id: string) => {
    await api.deleteDocument(id);
    setDocuments((prev) => prev.filter((d) => d.id !== id));
  }, []);

  return { documents, upload, remove, isUploading, error };
}
