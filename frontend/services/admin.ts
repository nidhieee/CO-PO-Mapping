import { apiDelete, apiGet, apiPatch, apiPost } from "./apiClient";
import type { AuditPage } from "./audit";
import { AUDIT_PAGE_SIZE } from "./audit";
import type { UserRole } from "./me";

/**
 * The admin panel (ADMIN only; the backend answers 404 to anyone else).
 * Sign-in accounts are managed by the backend: the browser never holds a
 * Supabase key that could create or change users.
 */

export interface AdminUser {
  id: string;
  full_name: string;
  email: string;
  role: UserRole;
  is_active: boolean;
  /** They still have a temporary password and must set their own */
  must_change_password: boolean;
  courses_owned: number;
  last_sign_in_at: string | null;
  created_at: string;
}

/** Answer of "create user" and "reset password": the temporary password is
 * in this response only — it cannot be read again. */
export interface AdminUserWithPassword {
  user: AdminUser;
  temporary_password: string;
}

export interface AdminCourse {
  id: string;
  code: string;
  name: string;
  abbreviation: string;
  slug: string;
  owner_id: string | null;
  owner_name: string | null;
  owner_email: string | null;
  /** Active classes */
  class_count: number;
  /** Classes still in "Setup incomplete" */
  draft_class_count: number;
  created_at: string;
}

export interface UserFilters {
  search?: string;
  role?: UserRole | "";
  status?: "active" | "inactive" | "";
}

function queryString(params: Record<string, string | number | null | undefined>): string {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") query.set(key, String(value));
  }
  const text = query.toString();
  return text ? `?${text}` : "";
}

export function listUsers(filters: UserFilters = {}): Promise<AdminUser[]> {
  return apiGet<AdminUser[]>(`/api/v1/admin/users${queryString({ ...filters })}`);
}

export function createUser(data: {
  full_name: string;
  email: string;
  role: UserRole;
}): Promise<AdminUserWithPassword> {
  return apiPost<AdminUserWithPassword>("/api/v1/admin/users", data);
}

export function updateUser(
  userId: string,
  data: { full_name?: string; role?: UserRole }
): Promise<AdminUser> {
  return apiPatch<AdminUser>(`/api/v1/admin/users/${userId}`, data);
}

export function deactivateUser(userId: string): Promise<AdminUser> {
  return apiPost<AdminUser>(`/api/v1/admin/users/${userId}/deactivate`);
}

export function reactivateUser(userId: string): Promise<AdminUser> {
  return apiPost<AdminUser>(`/api/v1/admin/users/${userId}/reactivate`);
}

export function resetUserPassword(userId: string): Promise<AdminUserWithPassword> {
  return apiPost<AdminUserWithPassword>(`/api/v1/admin/users/${userId}/reset-password`);
}

export function deleteUser(userId: string): Promise<void> {
  return apiDelete(`/api/v1/admin/users/${userId}`);
}

export function listCourses(): Promise<AdminCourse[]> {
  return apiGet<AdminCourse[]>("/api/v1/admin/courses");
}

export function transferCourse(courseId: string, newOwnerId: string): Promise<AdminCourse> {
  return apiPost<AdminCourse>(`/api/v1/admin/courses/${courseId}/transfer`, {
    new_owner_id: newOwnerId,
  });
}

export interface AuditFilters {
  /** User id of who did it */
  actor?: string;
  /** Exact action, e.g. "cp.replace" */
  action?: string;
  /** Course id */
  course?: string;
  /** ISO timestamps */
  date_from?: string;
  date_to?: string;
}

/** The whole audit log, newest first (also covers deleted courses and classes). */
export function getAudit(filters: AuditFilters = {}, before?: string | null): Promise<AuditPage> {
  return apiGet<AuditPage>(
    `/api/v1/audit${queryString({ ...filters, limit: AUDIT_PAGE_SIZE, before })}`
  );
}
