import { useState, type ReactNode } from 'react';
import { Check, Copy } from 'lucide-react';
import { Modal } from './Modal';

interface Props {
  title: string;
  value: string;
  copyLabel: string;
  note: string;
  /** What the value is for. */
  children: ReactNode;
  onClose: () => void;
}

/** Shows a secret that cannot be fetched again. */
export function CopyOnceDialog({
  title,
  value,
  copyLabel,
  note,
  children,
  onClose,
}: Props) {
  const [copied, setCopied] = useState(false);
  return (
    <Modal title={title} onClose={onClose}>
      <p className="break-words leading-relaxed text-prose">{children}</p>
      <input
        readOnly
        aria-label={title}
        className="input mt-4 w-full"
        value={value}
        onFocus={(e) => e.target.select()}
      />
      <p className="mt-2 text-[13px] text-muted">{note}</p>
      <div className="mt-5 flex justify-end">
        <button
          type="button"
          className="btn-primary py-2.5"
          onClick={() =>
            // If the browser refuses, the value can still be copied by hand.
            void navigator.clipboard.writeText(value).then(
              () => setCopied(true),
              () => undefined,
            )
          }
        >
          {copied ? <Check size={16} /> : <Copy size={16} />}
          {copied ? 'Copied' : copyLabel}
        </button>
      </div>
    </Modal>
  );
}
