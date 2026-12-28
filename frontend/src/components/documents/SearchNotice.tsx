import { useState } from 'react';
import { RefreshCw, TriangleAlert } from 'lucide-react';
import { useApp } from '../../hooks/useApp';
import { useWorkspace } from '../../hooks/useWorkspace';
import { isProcessing } from '../../lib/api';
import { plural } from '../../lib/format';
import { cn } from '../../lib/utils';

/**
 * Says which part of the library questions do not reach. Without it, "not found"
 * would look like an answer about every document.
 */
export function SearchNotice({ className }: { className?: string }) {
  const { library, toast } = useApp();
  const { canManage } = useWorkspace();
  const [busy, setBusy] = useState(false);
  const { documents } = library;
  const outdated = documents.filter((d) => d.needs_reprocessing);
  const mine = outdated.filter(canManage);
  const processing = documents.filter(isProcessing).length;

  if (outdated.length === 0) {
    if (processing === 0) return null;
    return (
      <p role="status" className={cn('text-[13px] text-muted', className)}>
        {plural(processing, 'document')} being prepared. Answers may miss{' '}
        {processing === 1 ? 'it' : 'them'} until then.
      </p>
    );
  }

  const reprocess = async () => {
    setBusy(true);
    const failed = await library.reprocessAll(mine.map((d) => d.id));
    setBusy(false);
    if (failed > 0) toast(`${plural(failed, 'document')} could not be reprocessed`);
  };

  return (
    <div
      role="status"
      className={cn(
        'flex flex-wrap items-center gap-x-3 gap-y-2 rounded-[13px] bg-html px-4 py-3 text-html-ink',
        className,
      )}
    >
      <TriangleAlert size={18} className="flex-none" />
      <p className="min-w-0 flex-1 basis-56 leading-relaxed">
        {outdated.length} of {plural(documents.length, 'document')}{' '}
        {outdated.length === 1 ? 'is' : 'are'} not searched, because the search
        model has changed.
        {mine.length < outdated.length &&
          ` Ask an admin to reprocess ${mine.length > 0 ? 'the others' : outdated.length === 1 ? 'it' : 'them'}.`}
      </p>
      {mine.length > 0 && (
        <button
          type="button"
          className="btn flex-none border border-current font-medium hover:bg-transparent hover:brightness-90"
          disabled={busy}
          onClick={() => void reprocess()}
        >
          <RefreshCw size={16} className={cn(busy && 'animate-spin')} />
          {mine.length < outdated.length ? 'Reprocess mine' : 'Reprocess all'}
        </button>
      )}
    </div>
  );
}
