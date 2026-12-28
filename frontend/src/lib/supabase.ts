import { createClient } from '@supabase/supabase-js';

const url = import.meta.env.VITE_SUPABASE_URL;
const anonKey = import.meta.env.VITE_SUPABASE_ANON_KEY;

if (!url || !anonKey) {
  throw new Error(
    'Missing VITE_SUPABASE_URL or VITE_SUPABASE_ANON_KEY in frontend/.env',
  );
}

// Read before the client below removes it from the address. Links in emails return
// here with their result after the "#".
const link = new URLSearchParams(window.location.hash.slice(1));
export const openedResetLink =
  link.get('type') === 'recovery' && link.has('access_token');
export const openedExpiredLink = link.has('error_code');

export const supabase = createClient(url, anonKey, {
  auth: {
    persistSession: true,
    autoRefreshToken: true,
    detectSessionInUrl: true,
  },
});
