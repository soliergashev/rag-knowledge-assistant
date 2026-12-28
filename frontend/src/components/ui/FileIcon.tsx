import { FileText } from 'lucide-react';
import { extensionOf } from '../../lib/files';
import { cn } from '../../lib/utils';

const COLORS: Record<string, string> = {
  '.pdf': 'bg-danger text-danger-ink',
  '.docx': 'bg-accent text-accent-ink',
  '.html': 'bg-html text-html-ink',
  '.htm': 'bg-html text-html-ink',
};

export function FileIcon({ filename }: { filename: string }) {
  return (
    <span
      className={cn(
        'grid h-9 w-[33px] flex-none place-items-center rounded-[7px]',
        COLORS[extensionOf(filename)] ?? 'bg-chip text-muted',
      )}
    >
      <FileText size={20} strokeWidth={1.75} aria-hidden="true" />
    </span>
  );
}
