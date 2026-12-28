import { useState } from 'react';
import { Check, ChevronDown, Folder } from 'lucide-react';
import { useApp } from '../../hooks/useApp';
import { isProcessing } from '../../lib/api';
import { plural } from '../../lib/format';
import { cn } from '../../lib/utils';
import { Popover } from '../ui/Popover';

const SHOW_FILTER_FROM = 7;

export function DocumentSelector() {
  const { selected } = useApp();
  const name =
    selected.length === 0
      ? 'All documents'
      : selected.length === 1
        ? selected[0].filename
        : plural(selected.length, 'document');
  return (
    <Popover
      label="Choose documents to search"
      width={320}
      triggerClass="btn min-w-0 max-w-[45%] gap-[7px] px-2 text-[13px] text-nav"
      trigger={
        <>
          <Folder size={18} className="flex-none" />
          <span className="truncate">{name}</span>
          <ChevronDown size={14} className="flex-none" />
        </>
      }
    >
      {() => <Options />}
    </Popover>
  );
}

function Options() {
  const { library, selected, select } = useApp();
  const [filter, setFilter] = useState('');
  const ids = selected.map((d) => d.id);
  const usable = library.documents.filter(
    (d) => d.status !== 'failed' && !d.needs_reprocessing,
  );
  const shown = usable.filter((d) =>
    d.filename.toLowerCase().includes(filter.trim().toLowerCase()),
  );

  return (
    <>
      {usable.length >= SHOW_FILTER_FROM && (
        <input
          type="search"
          className="input mb-1.5 w-full py-2"
          placeholder="Find a document"
          aria-label="Find a document"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
        />
      )}
      <Option checked={ids.length === 0} onClick={() => select([])}>
        All documents
      </Option>
      {shown.map((d) => {
        const checked = ids.includes(d.id);
        return (
          <Option
            key={d.id}
            checked={checked}
            note={isProcessing(d) ? 'Processing' : undefined}
            onClick={() =>
              select(checked ? ids.filter((id) => id !== d.id) : [...ids, d.id])
            }
          >
            {d.filename}
          </Option>
        );
      })}
    </>
  );
}

function Option({
  checked,
  note,
  onClick,
  children,
}: {
  checked: boolean;
  note?: string;
  onClick: () => void;
  children: string;
}) {
  return (
    <button
      type="button"
      role="checkbox"
      aria-checked={checked}
      className="btn w-full text-left"
      onClick={onClick}
    >
      <span
        className={cn(
          'grid h-[18px] w-[18px] flex-none place-items-center rounded-[5px] border transition',
          checked ? 'border-primary bg-primary text-white' : 'border-edge',
        )}
      >
        {checked && <Check size={13} strokeWidth={3} />}
      </span>
      <span className="truncate">{children}</span>
      {note && <span className="ml-auto text-xs text-muted">{note}</span>}
    </button>
  );
}
