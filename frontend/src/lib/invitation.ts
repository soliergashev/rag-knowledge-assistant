// An invitation link is /invite#TOKEN. Browsers do not send the part after the "#",
// so the token stays out of server logs. It is remembered until used, because
// confirming an email address opens a new page.
const KEY = 'invitation';

export const invitationLink = (token: string) =>
  `${window.location.origin}/invite#${token}`;

/** Null for other things after a "#", such as the result of a Supabase email link. */
export const tokenFrom = (hash: string) =>
  /^#([\w-]{20,})$/.exec(hash)?.[1] ?? null;

export const pendingInvitation = {
  get: () => localStorage.getItem(KEY),
  set: (token: string) => localStorage.setItem(KEY, token),
  clear: () => localStorage.removeItem(KEY),
};
