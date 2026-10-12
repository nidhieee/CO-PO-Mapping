/**
 * The signed-in session, for code outside React (services/apiClient.ts):
 * the access token for a request, a forced refresh, and ending the session.
 */

import { getSupabase, isSupabaseConfigured, SUPABASE_NOT_CONFIGURED_MESSAGE } from "@/lib/supabase";
import { LOGIN_PATH } from "@/lib/routes";

/** The current access token, or null when nobody is signed in. Supabase
 * refreshes a token that has expired (or is about to) before returning it. */
export async function getAccessToken(): Promise<string | null> {
  if (!isSupabaseConfigured()) return null;
  const { data } = await getSupabase().auth.getSession();
  return data.session?.access_token ?? null;
}

/** Asks Supabase for a new access token; null when the session cannot be renewed. */
export async function refreshAccessToken(): Promise<string | null> {
  if (!isSupabaseConfigured()) return null;
  const { data, error } = await getSupabase().auth.refreshSession();
  return error ? null : data.session?.access_token ?? null;
}

/** Ends the session in this browser. Never throws: signing out must always work. */
export async function signOut(): Promise<void> {
  if (!isSupabaseConfigured()) return;
  try {
    await getSupabase().auth.signOut();
  } catch {
    // The session is cleared locally even when Supabase cannot be reached
    await getSupabase().auth.signOut({ scope: "local" }).catch(() => undefined);
  }
}

/** Sets a new password for the signed-in user (Supabase Auth). Throws with
 * a message that can be shown to the user. */
export async function changePassword(newPassword: string): Promise<void> {
  if (!isSupabaseConfigured()) throw new Error(SUPABASE_NOT_CONFIGURED_MESSAGE);
  const { error } = await getSupabase().auth.updateUser({ password: newPassword });
  if (error) throw new Error(error.message || "Could not change the password.");
}

let leaving = false;

/** The backend refused the session (401): sign out and start again at /login.
 * A full page load, so nothing the previous user loaded stays in memory. */
export async function endSessionAndGoToLogin(): Promise<void> {
  if (leaving || typeof window === "undefined") return;
  leaving = true;
  await signOut();
  window.location.assign(LOGIN_PATH);
}
