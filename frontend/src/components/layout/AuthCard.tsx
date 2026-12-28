import { useState, type FormEvent, type ReactNode } from 'react';
import { Logo } from '../ui/Logo';
import { ThemeToggle } from './ThemeToggle';

interface Props {
  title: string;
  action: string;
  busyText: string;
  /** Resolves to an error message, or null on success. */
  onSubmit: (email: string, password: string) => Promise<string | null>;
  info?: string | null;
  footer: ReactNode;
}

/** The form shared by the sign-in and sign-up pages. */
export function AuthCard({
  title,
  action,
  busyText,
  onSubmit,
  info,
  footer,
}: Props) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setError(await onSubmit(email, password));
    setBusy(false);
  };

  return (
    <div className="flex min-h-dvh items-center justify-center bg-side p-6">
      <div className="fixed right-5 top-5">
        <ThemeToggle />
      </div>
      <form
        onSubmit={(e) => void submit(e)}
        className="w-full max-w-sm animate-rise space-y-4 rounded-[18px] border border-line bg-card p-7 shadow-sm"
      >
        <div className="flex items-center gap-2.5 font-semibold">
          <Logo className="h-8 w-8" />
          RAG Knowledge Assistant
        </div>
        <h1 className="text-xl font-semibold tracking-tight">{title}</h1>
        <label className="block">
          <span className="mb-1.5 block text-nav">Email</span>
          <input
            type="email"
            autoComplete="email"
            required
            className="input w-full"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </label>
        <label className="block">
          <span className="mb-1.5 block text-nav">Password</span>
          <input
            type="password"
            required
            minLength={6}
            className="input w-full"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </label>
        {error && (
          <p role="alert" className="text-danger-ink">
            {error}
          </p>
        )}
        {info && <p className="text-docs-ink">{info}</p>}
        <button className="btn-primary w-full" disabled={busy}>
          {busy ? busyText : action}
        </button>
        <p className="text-center text-[13px] text-muted">{footer}</p>
      </form>
    </div>
  );
}
