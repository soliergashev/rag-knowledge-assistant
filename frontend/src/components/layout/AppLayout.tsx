import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Outlet, useNavigate } from 'react-router-dom';
import { AppContext, type AppState } from '../../hooks/useApp';
import { useChats } from '../../hooks/useChats';
import { useDocuments } from '../../hooks/useDocuments';
import { useMediaQuery } from '../../hooks/useMediaQuery';
import { useModels } from '../../hooks/useModels';
import { useThreads } from '../../hooks/useThreads';
import { plural } from '../../lib/format';
import type { AnswerMode } from '../../types/api';
import { SearchDialog } from './SearchDialog';
import { Sidebar } from './Sidebar';

const TOAST_MS = 3200;

export function AppLayout() {
  const navigate = useNavigate();
  const threads = useThreads();
  const library = useDocuments();
  const { patch, markActive } = threads;
  const onTitle = useCallback(
    (id: string, title: string) => patch(id, { title }),
    [patch],
  );
  const chats = useChats({ onTitle, onActivity: markActive });

  // Never remembered between visits: answers without sources are always a
  // deliberate choice.
  const [mode, setMode] = useState<AnswerMode>('documents');
  const { models, model, choose, refresh } = useModels();
  const [selectedIds, select] = useState<string[]>([]);
  const selected = useMemo(
    () => library.documents.filter((d) => selectedIds.includes(d.id)),
    [library.documents, selectedIds],
  );

  const mobile = useMediaQuery('(max-width: 800px)');
  const [drawer, setDrawer] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const setSidebar = (visible: boolean) =>
    mobile ? setDrawer(visible) : setCollapsed(!visible);

  const [notice, setNotice] = useState<string | null>(null);
  const timer = useRef<number | undefined>(undefined);
  const toast = (text: string) => {
    window.clearTimeout(timer.current);
    setNotice(text);
    timer.current = window.setTimeout(() => setNotice(null), TOAST_MS);
  };

  const uploadFiles = async (files: File[]) => {
    const results = await library.upload(files);
    const count = (kind: string) => results.filter((r) => r.kind === kind).length;
    const failed = files.length - results.length;
    const parts = [
      count('created') && `${plural(count('created'), 'file')} uploaded`,
      count('updated') && `${plural(count('updated'), 'file')} updated`,
      count('deduped') && `${plural(count('deduped'), 'file')} already in your library`,
      failed && `${plural(failed, 'file')} failed`,
    ].filter(Boolean);
    if (parts.length) toast(parts.join(' · '));
    return results.map((r) => r.doc);
  };

  const [searching, setSearching] = useState(false);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        if (!document.querySelector('dialog[open]')) setSearching(true);
      }
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, []);

  const app: AppState = {
    threads,
    chats,
    library,
    mode,
    setMode,
    models,
    model,
    setModel: choose,
    refreshModels: refresh,
    selected,
    select,
    startChat: (documentIds = []) => {
      select(documentIds);
      navigate('/chat');
    },
    uploadFiles,
    toast,
    sidebar: {
      visible: mobile ? drawer : !collapsed,
      show: () => setSidebar(true),
      hide: () => setSidebar(false),
    },
  };

  return (
    <AppContext value={app}>
      <div className="flex h-dvh overflow-hidden">
        <Sidebar
          onSearch={() => {
            setDrawer(false);
            setSearching(true);
          }}
        />
        <main className="flex min-w-0 flex-1 flex-col">
          <Outlet />
        </main>
      </div>
      {searching && <SearchDialog onClose={() => setSearching(false)} />}
      <div
        role="status"
        className="pointer-events-none fixed inset-x-0 bottom-40 z-50 flex justify-center px-4"
      >
        {notice && (
          <div className="animate-rise rounded-[10px] bg-ink px-[18px] py-[11px] text-page shadow-lg">
            {notice}
          </div>
        )}
      </div>
    </AppContext>
  );
}
