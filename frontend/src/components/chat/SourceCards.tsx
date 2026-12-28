import { ChevronRight } from 'lucide-react';
import { capitalize, pageLabel, plural } from '../../lib/format';
import type { Source } from '../../types/api';
import { FileIcon } from '../ui/FileIcon';

/** One card for each cited document, however many of its passages were used. */
export function SourceCards({
  sources,
  onOpen,
}: {
  sources: Source[];
  onOpen: (sources: Source[]) => void;
}) {
  const groups = new Map<string, Source[]>();
  for (const source of sources)
    groups.set(source.document_id, [
      ...(groups.get(source.document_id) ?? []),
      source,
    ]);

  return (
    <div className="mt-4 flex flex-wrap gap-2">
      {[...groups.values()].map((group) => {
        const [first] = group;
        const detail = [
          first.category && capitalize(first.category),
          group.length > 1
            ? plural(group.length, 'excerpt')
            : (pageLabel(first) ?? 'View excerpt'),
        ];
        return (
          <button
            key={first.document_id}
            type="button"
            onClick={() => onOpen(group)}
            className="flex max-w-full items-center gap-[11px] rounded-[11px] border border-edge bg-card py-[9px] pl-2.5 pr-3 text-left shadow-sm transition duration-150 hover:border-brand active:scale-[.99]"
          >
            <FileIcon filename={first.document_name} />
            <span className="min-w-0">
              <span className="block truncate font-medium">
                {first.document_name}
              </span>
              <span className="mt-0.5 block truncate text-xs text-muted">
                {detail.filter(Boolean).join(' · ')}
              </span>
            </span>
            <ChevronRight size={16} className="ml-2 flex-none text-faint" />
          </button>
        );
      })}
    </div>
  );
}
