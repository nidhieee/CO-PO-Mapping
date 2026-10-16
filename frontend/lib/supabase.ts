/**
 * The Supabase client — used for sign-in only (email + password, session
 * storage and refresh). All app data goes through the FastAPI backend
 * (services/apiClient.ts), which checks the session's access token.
 *
 * Only the public URL and anon key belong here. The service-role key must
 * never reach the frontend.
 */

import { createClient, type SupabaseClient } from "@supabase/supabase-js";

const SUPABASE_URL = process.env.NEXT_PUBLIC_SUPABASE_URL;
const SUPABASE_ANON_KEY = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;

export const SUPABASE_NOT_CONFIGURED_MESSAGE =
  "Sign-in is not set up: add NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_ANON_KEY to the .env file in the repository root and restart.";

export function isSupabaseConfigured(): boolean {
  return Boolean(SUPABASE_URL && SUPABASE_ANON_KEY);
}

let client: SupabaseClient | null = null;

/** Created on first use (in the browser), so a build without the env vars still succeeds. */
export function getSupabase(): SupabaseClient {
  if (!client) {
    if (!SUPABASE_URL || !SUPABASE_ANON_KEY) {
      throw new Error(SUPABASE_NOT_CONFIGURED_MESSAGE);
    }
    client = createClient(SUPABASE_URL, SUPABASE_ANON_KEY, {
      auth: { persistSession: true, autoRefreshToken: true, detectSessionInUrl: false },
    });
  }
  return client;
}
