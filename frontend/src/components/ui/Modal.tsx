import { useEffect, useRef, type ReactNode } from 'react';
import { X } from 'lucide-react';
import { cn } from '../../lib/utils';

interface Props {
  title: string;
  onClose: () => void;
  wide?: boolean;
  children: ReactNode;
}

/** A native dialog: the browser handles focus, Escape, and the backdrop. */
export function Modal({ title, onClose, wide, children }: Props) {
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = ref.current;
    if (dialog && !dialog.open) dialog.showModal();
    return () => dialog?.close();
  }, []);

  return (
    <dialog
      ref={ref}
      aria-label={title}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onPointerDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
      className={cn(
        'w-[94%] animate-pop rounded-[18px] border border-edge bg-card p-0 text-ink shadow-2xl',
        wide ? 'max-w-[680px]' : 'max-w-[475px]',
      )}
    >
      <div className="flex max-h-[85dvh] flex-col p-[23px]">
        <div className="mb-4 flex items-center gap-3">
          <h2 className="min-w-0 truncate text-[19px] font-semibold">{title}</h2>
          <button
            type="button"
            className="icon-btn ml-auto"
            aria-label="Close"
            onClick={onClose}
          >
            <X size={18} />
          </button>
        </div>
        <div className="-m-1 min-h-0 overflow-y-auto p-1">{children}</div>
      </div>
    </dialog>
  );
}
