import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { KeyRound } from 'lucide-react';
import { useApp } from '../../hooks/useApp';
import { api } from '../../lib/api';
import { errorText, formatDate } from '../../lib/format';
import type { ApiKey } from '../../types/api';
import { ConfirmDialog } from '../ui/ConfirmDialog';
import { CopyOnceDialog } from '../ui/CopyOnceDialog';
import { ROW, SECTION } from './styles';

const NEVER = 'never';

function describe(key: ApiKey): string {
  const expired = key.expires_at && new Date(key.expires_at) <= new Date();
  return [
    `Created ${formatDate(key.created_at)}${key.created_by ? ` by ${key.created_by}` : ''}`,
    key.last_used_at ? `last used ${formatDate(key.last_used_at)}` : 'never used',
    key.expires_at
      ? `${expired ? 'expired' : 'expires'} ${formatDate(key.expires_at)}`
      : 'does not expire',
  ].join(' · ');
}

/** For admins: keys with which other systems manage the documents. */
export function ApiKeys() {
  const { toast } = useApp();
  const [keys, setKeys] = useState<ApiKey[]>([]);
  const [name, setName] = useState('');
  const [days, setDays] = useState('365');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [created, setCreated] = useState<string | null>(null);
  const [revoking, setRevoking] = useState<ApiKey | null>(null);

  const load = useCallback(() => api.listApiKeys().then(setKeys), []);
  useEffect(() => {
    load().catch((e: unknown) => setError(errorText(e)));
  }, [load]);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const { key } = await api.createApiKey(
        name.trim(),
        days === NEVER ? null : Number(days),
      );
      // Shown first: the key cannot be fetched again if the list fails to load.
      setCreated(key);
      setName('');
      await load();
    } catch (err) {
      setError(errorText(err));
    }
    setBusy(false);
  };

  return (
    <section className={SECTION} aria-label="API keys">
      <h3 className="font-semibold">API keys</h3>
      <p className="mb-4 mt-1 text-[13px] leading-relaxed text-muted">
        For your developers: other systems can add, update and delete documents
        with a key. A key cannot open chats or manage people.
      </p>
      <form onSubmit={(e) => void submit(e)}>
        <div className="flex flex-wrap gap-2.5">
          <input
            required
            maxLength={80}
            // Not only spaces.
            pattern=".*\S.*"
            className="input flex-1 basis-52"
            aria-label="Name of the new key"
            placeholder="Name, such as: Website sync"
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
          <select
            className="input"
            aria-label="When the new key expires"
            value={days}
            onChange={(e) => setDays(e.target.value)}
          >
            <option value="30">30 days</option>
            <option value="90">90 days</option>
            <option value="365">1 year</option>
            <option value={NEVER}>No expiry</option>
          </select>
          <button className="btn-primary py-2.5" disabled={busy}>
            <KeyRound size={16} />
            {busy ? 'Creating…' : 'Create key'}
          </button>
        </div>
      </form>
      {error && (
        <p role="alert" className="mt-3 text-danger-ink">
          {error}
        </p>
      )}
      {keys.length > 0 && (
        <ul className="mt-5 border-t border-line pt-4">
          {keys.map((k) => (
            <li key={k.id} className={ROW}>
              <div className="min-w-0 flex-1 basis-52">
                <div className="truncate" title={k.name}>
                  {k.name}{' '}
                  <code className="text-[13px] text-muted">{k.prefix}…</code>
                </div>
                <div className="mt-0.5 break-words text-[13px] text-muted">
                  {describe(k)}
                </div>
              </div>
              <button
                type="button"
                className="btn text-danger-ink"
                aria-label={`Revoke ${k.name}`}
                onClick={() => setRevoking(k)}
              >
                Revoke
              </button>
            </li>
          ))}
        </ul>
      )}
      {created && (
        <CopyOnceDialog
          title="API key"
          value={created}
          copyLabel="Copy key"
          note="You cannot see this key again after closing. You can always create a new one."
          onClose={() => setCreated(null)}
        >
          Store this key like a password. Anyone who has it can change and delete
          the documents of this workspace.
        </CopyOnceDialog>
      )}
      {revoking && (
        <ConfirmDialog
          title="Revoke this key?"
          message={`Systems that use “${revoking.name}” lose access at once. This cannot be undone.`}
          action="Revoke"
          onConfirm={async () => {
            await api.revokeApiKey(revoking.id);
            await load();
            toast('Key revoked');
          }}
          onClose={() => setRevoking(null)}
        />
      )}
    </section>
  );
}
