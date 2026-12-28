import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { Check, Copy, UserPlus, Users } from 'lucide-react';
import { Navigate } from 'react-router-dom';
import { PageHeader } from '../components/layout/PageHeader';
import { ConfirmDialog } from '../components/ui/ConfirmDialog';
import { Modal } from '../components/ui/Modal';
import { Switch } from '../components/ui/Switch';
import { useApp } from '../hooks/useApp';
import { useAuth } from '../hooks/useAuth';
import { useWorkspace } from '../hooks/useWorkspace';
import { api } from '../lib/api';
import { errorText, formatDate } from '../lib/format';
import { invitationLink } from '../lib/invitation';
import type { Invitation, Member, Role } from '../types/api';

const SECTION = 'mt-6 rounded-[13px] border border-line bg-card p-4 md:p-5';
const ROW =
  'flex flex-wrap items-center gap-x-3 gap-y-2 border-t border-line py-3 first:border-0 first:pt-0 last:pb-0';
const ROLE_NAMES: Record<Role, string> = { admin: 'Admin', user: 'User' };

export default function MembersPage() {
  const { isAdmin } = useWorkspace();
  // Also when an admin loses the role while this page is open.
  return isAdmin ? <Members /> : <Navigate to="/chat" replace />;
}

function Members() {
  const { user } = useAuth();
  const { workspace, members, refresh } = useWorkspace();
  const { toast } = useApp();
  const [invitations, setInvitations] = useState<Invitation[]>([]);
  const [removing, setRemoving] = useState<Member | null>(null);
  const [steppingDown, setSteppingDown] = useState(false);
  const [busy, setBusy] = useState(false);

  const loadInvitations = useCallback(
    () => api.listInvitations().then(setInvitations),
    [],
  );
  useEffect(() => {
    loadInvitations().catch((e: unknown) => toast(errorText(e)));
    // With every refresh of the members: someone who joined is no longer invited.
    // eslint-disable-next-line react-hooks/exhaustive-deps -- toast is not a cause
  }, [members, loadInvitations]);

  const change = async (action: () => Promise<void>, done: string) => {
    setBusy(true);
    try {
      await action();
      toast(done);
    } catch (e) {
      toast(errorText(e));
    }
    // Also after a refusal: someone else may have changed something meanwhile.
    await refresh();
    setBusy(false);
  };

  const setRole = (member: Member, role: Role) => {
    if (member.user_id === user?.id) setSteppingDown(true);
    else
      void change(
        () => api.setRole(member.user_id, role),
        `${member.email} is now ${role === 'admin' ? 'an admin' : 'a user'}`,
      );
  };

  return (
    <>
      <PageHeader icon={<Users size={18} />} title="Members" />
      <div className="min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto my-5 w-[92%] max-w-[760px] md:my-10">
          <h2 className="text-[28px] font-semibold tracking-tight">Members</h2>
          <p className="mt-1.5 text-muted">
            Everyone here can ask questions about the shared documents. Chats are
            private, also from admins.
          </p>

          <section className={SECTION} aria-label="Workspace settings">
            <WorkspaceName
              key={workspace.name}
              busy={busy}
              onSave={(name) =>
                change(() => api.updateWorkspace({ name }), 'Name saved')
              }
            />
            <div className="mt-5 flex items-center gap-4 border-t border-line pt-4">
              <div className="min-w-0 flex-1">
                <div className="font-medium">Users can upload documents</div>
                <p className="mt-1 text-[13px] leading-relaxed text-muted">
                  To the shared library. They can change and delete only their own
                  uploads.
                </p>
              </div>
              <Switch
                label="Users can upload documents"
                checked={workspace.members_can_upload}
                disabled={busy}
                onChange={(allowed) =>
                  void change(
                    () => api.updateWorkspace({ members_can_upload: allowed }),
                    allowed
                      ? 'Users can now upload documents'
                      : 'Only admins can upload documents now',
                  )
                }
              />
            </div>
          </section>

          <section className={SECTION} aria-label="Invite someone">
            <Invite onCreated={loadInvitations} />
          </section>

          {invitations.length > 0 && (
            <section className={SECTION} aria-label="Pending invitations">
              <h3 className="mb-4 font-semibold">Pending invitations</h3>
              <ul>
                {invitations.map((i) => (
                  <li key={i.id} className={ROW}>
                    <div className="min-w-0 flex-1 basis-52">
                      <div className="truncate" title={i.email}>
                        {i.email}
                      </div>
                      <div className="mt-0.5 text-[13px] text-muted">
                        {ROLE_NAMES[i.role]} ·{' '}
                        {new Date(i.expires_at) > new Date()
                          ? `expires ${formatDate(i.expires_at)}`
                          : 'expired'}
                      </div>
                    </div>
                    <button
                      type="button"
                      className="btn text-danger-ink"
                      aria-label={`Cancel the invitation for ${i.email}`}
                      onClick={() =>
                        void change(async () => {
                          await api.revokeInvitation(i.id);
                          await loadInvitations();
                        }, 'Invitation canceled')
                      }
                    >
                      Cancel
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          )}

          <section className={SECTION} aria-label="People">
            <h3 className="mb-4 font-semibold">People ({members.length})</h3>
            <ul>
              {members.map((m) => {
                const me = m.user_id === user?.id;
                return (
                  <li key={m.user_id} className={ROW}>
                    <div className="min-w-0 flex-1 basis-52">
                      <div className="truncate" title={m.email}>
                        {m.email}
                        {me && <span className="text-muted"> (you)</span>}
                      </div>
                      <div className="mt-0.5 text-[13px] text-muted">
                        Joined {formatDate(m.created_at)}
                      </div>
                    </div>
                    <select
                      className="input py-2"
                      aria-label={`Role of ${m.email}`}
                      value={m.role}
                      disabled={busy}
                      onChange={(e) => setRole(m, e.target.value as Role)}
                    >
                      {Object.entries(ROLE_NAMES).map(([role, name]) => (
                        <option key={role} value={role}>
                          {name}
                        </option>
                      ))}
                    </select>
                    {!me && (
                      <button
                        type="button"
                        className="btn text-danger-ink"
                        aria-label={`Remove ${m.email}`}
                        onClick={() => setRemoving(m)}
                      >
                        Remove
                      </button>
                    )}
                  </li>
                );
              })}
            </ul>
          </section>
        </div>
      </div>
      {removing && (
        <ConfirmDialog
          title="Remove from workspace?"
          message={`${removing.email} loses access to the documents and to their chats here. Documents they uploaded stay in the library.`}
          action="Remove"
          onConfirm={async () => {
            await api.removeMember(removing.user_id);
            await Promise.all([refresh(), loadInvitations()]);
          }}
          onClose={() => setRemoving(null)}
        />
      )}
      {steppingDown && user && (
        <ConfirmDialog
          title="Stop being an admin?"
          message="You will no longer manage people and documents. Only another admin can make you an admin again."
          action="Become a user"
          onConfirm={async () => {
            await api.setRole(user.id, 'user');
            await refresh();
          }}
          onClose={() => setSteppingDown(false)}
        />
      )}
    </>
  );
}

function WorkspaceName({
  busy,
  onSave,
}: {
  busy: boolean;
  onSave: (name: string) => Promise<void>;
}) {
  const { workspace } = useWorkspace();
  const [name, setName] = useState(workspace.name);
  const changed = name.trim() !== '' && name.trim() !== workspace.name;
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (changed) void onSave(name.trim());
      }}
    >
      <label htmlFor="workspace-name" className="mb-1.5 block font-medium">
        Workspace name
      </label>
      <div className="flex gap-2.5">
        <input
          id="workspace-name"
          className="input flex-1"
          maxLength={80}
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <button
          className="btn border border-line font-medium"
          disabled={!changed || busy}
        >
          Save
        </button>
      </div>
    </form>
  );
}

function Invite({ onCreated }: { onCreated: () => Promise<void> }) {
  const [email, setEmail] = useState('');
  const [role, setRole] = useState<Role>('user');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [created, setCreated] = useState<{ email: string; link: string } | null>(
    null,
  );

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const { token } = await api.createInvitation(email.trim(), role);
      // Shown first: the link cannot be fetched again if the list fails to load.
      setCreated({ email: email.trim(), link: invitationLink(token) });
      setEmail('');
      setRole('user');
      await onCreated();
    } catch (err) {
      setError(errorText(err));
    }
    setBusy(false);
  };

  return (
    <form onSubmit={(e) => void submit(e)}>
      <label htmlFor="invite-email" className="mb-1.5 block font-medium">
        Invite someone
      </label>
      <div className="flex flex-wrap gap-2.5">
        <input
          id="invite-email"
          type="email"
          required
          className="input flex-1 basis-52"
          placeholder="name@company.com"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <select
          className="input"
          aria-label="Role of the invited person"
          value={role}
          onChange={(e) => setRole(e.target.value as Role)}
        >
          <option value="user">User</option>
          <option value="admin">Admin</option>
        </select>
        <button className="btn-primary py-2.5" disabled={busy}>
          <UserPlus size={16} />
          {busy ? 'Creating…' : 'Create link'}
        </button>
      </div>
      {error && (
        <p role="alert" className="mt-3 text-danger-ink">
          {error}
        </p>
      )}
      {created && (
        <InvitationLink {...created} onClose={() => setCreated(null)} />
      )}
    </form>
  );
}

function InvitationLink({
  email,
  link,
  onClose,
}: {
  email: string;
  link: string;
  onClose: () => void;
}) {
  const [copied, setCopied] = useState(false);
  return (
    <Modal title="Invitation link" onClose={onClose}>
      <p className="break-words leading-relaxed text-prose">
        Send this link to <strong>{email}</strong>. The app does not email it for
        you. It works once, only for this address, for 7 days.
      </p>
      <input
        readOnly
        aria-label="Invitation link"
        className="input mt-4 w-full"
        value={link}
        onFocus={(e) => e.target.select()}
      />
      <p className="mt-2 text-[13px] text-muted">
        You cannot see this link again after closing. You can always create a new
        one.
      </p>
      <div className="mt-5 flex justify-end">
        <button
          type="button"
          className="btn-primary py-2.5"
          onClick={() =>
            // If the browser refuses, the link can still be copied by hand.
            void navigator.clipboard.writeText(link).then(
              () => setCopied(true),
              () => undefined,
            )
          }
        >
          {copied ? <Check size={16} /> : <Copy size={16} />}
          {copied ? 'Copied' : 'Copy link'}
        </button>
      </div>
    </Modal>
  );
}
