import { useState } from 'react';
import { errorText } from '../../lib/format';
import { Modal } from './Modal';

interface Props {
  title: string;
  message: string;
  action: string;
  onConfirm: () => Promise<void>;
  onClose: () => void;
}

export function ConfirmDialog({
  title,
  message,
  action,
  onConfirm,
  onClose,
}: Props) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const confirm = async () => {
    setBusy(true);
    try {
      await onConfirm();
      onClose();
    } catch (e) {
      setError(errorText(e));
      setBusy(false);
    }
  };

  return (
    <Modal title={title} onClose={onClose}>
      <p className="break-words leading-relaxed text-prose">{message}</p>
      {error && <p className="mt-3 text-danger-ink">{error}</p>}
      <div className="mt-5 flex justify-end gap-2">
        <button type="button" className="btn" onClick={onClose}>
          Cancel
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={() => void confirm()}
          className="btn bg-danger font-medium text-danger-ink hover:bg-danger hover:brightness-95"
        >
          {busy ? 'Working…' : action}
        </button>
      </div>
    </Modal>
  );
}
