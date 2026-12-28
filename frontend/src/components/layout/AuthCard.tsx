import { useState, type FormEvent, type ReactNode } from 'react';
import { Logo } from '../ui/Logo';
import { ThemeToggle } from './ThemeToggle';

type Field = 'email' | 'current-password' | 'new-password';

interface Props {
  title: string;
  text?: string;
  /** Without fields, the card is only a message. */
  fields?: Field[];
  /** Fills in the email, which can then not be changed. */
  email?: string;
  action?: string;
  busyText?: string;
  /** Resolves to an error message, or null on success. */
  onSubmit?: (values: {
    email: string;
    password: string;
  }) => Promise<string | null>;
  info?: string | null;
  footer?: ReactNode;
}

/** The form shared by the pages for signing in, signing up, and passwords. */
export function AuthCard({
  title,
  text,
  fields = [],
  email: fixedEmail,
  action,
  busyText,
  onSubmit,
  info,
  footer,
}: Props) {
  const [email, setEmail] = useState(fixedEmail ?? '');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!onSubmit) return;
    setBusy(true);
    setError(null);
    setError(await onSubmit({ email, password }));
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
        {text && <p className="text-muted">{text}</p>}
        {fields.map((field) => {
          const isEmail = field === 'email';
          return (
            <label key={field} className="block">
              <span className="mb-1.5 block text-nav">
                {isEmail
                  ? 'Email'
                  : field === 'new-password'
                    ? 'New password'
                    : 'Password'}
              </span>
              <input
                type={isEmail ? 'email' : 'password'}
                autoComplete={field}
                required
                readOnly={isEmail && fixedEmail !== undefined}
                minLength={isEmail ? undefined : 6}
                className="input w-full read-only:bg-quote read-only:text-muted"
                value={isEmail ? email : password}
                onChange={(e) =>
                  (isEmail ? setEmail : setPassword)(e.target.value)
                }
              />
            </label>
          );
        })}
        {error && (
          <p role="alert" className="text-danger-ink">
            {error}
          </p>
        )}
        {info && <p className="text-docs-ink">{info}</p>}
        {action && (
          <button className="btn-primary w-full" disabled={busy}>
            {busy ? busyText : action}
          </button>
        )}
        {footer && (
          <p className="text-center text-[13px] text-muted">{footer}</p>
        )}
      </form>
    </div>
  );
}
