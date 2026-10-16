import { apiGet, apiPost } from "./apiClient";

export type UserRole = "ADMIN" | "FACULTY";

/** The signed-in user (GET /api/v1/me). */
export interface CurrentUser {
  id: string;
  email: string;
  full_name: string;
  role: UserRole;
  /** When the account was first seen (ISO timestamp) */
  created_at: string;
  /** True while they still have the temporary password an admin gave them:
   * the app keeps them on /profile until they have set their own. */
  must_change_password: boolean;
}

export function getMe(): Promise<CurrentUser> {
  return apiGet<CurrentUser>("/api/v1/me");
}

/** Tells the backend the temporary password was replaced (call it right
 * after Supabase accepted the new one); clears `must_change_password`. */
export function confirmPasswordChanged(): Promise<CurrentUser> {
  return apiPost<CurrentUser>("/api/v1/me/password-changed");
}

export const ROLE_LABELS: Record<UserRole, string> = {
  ADMIN: "Admin",
  FACULTY: "Faculty",
};
