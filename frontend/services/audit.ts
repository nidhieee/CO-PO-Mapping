import { apiGet } from "./apiClient";

/**
 * The audit log: who changed what, and when. Entries are written by the
 * backend in the same transaction as the change; these calls only read.
 */

export interface AuditEntry {
  id: string;
  occurred_at: string;
  /** null = the system, or a user who no longer exists */
  actor_id: string | null;
  actor_email: string | null;
  /** The actor's name if they still exist, else the email saved at the time */
  actor_name: string | null;
  /** e.g. "course.create", "cp.replace", "marks.upload" */
  action: string;
  entity_type: string;
  entity_id: string | null;
  course_id: string | null;
  class_id: string | null;
  /** Changed fields for edits; counts and ids for bulk data */
  before: Record<string, unknown> | null;
  after: Record<string, unknown> | null;
  summary: string;
  request_id: string | null;
}

export interface AuditPage {
  /** Newest first */
  items: AuditEntry[];
  /** Pass as `before` to get the next (older) page; null when there is none */
  next_before: string | null;
}

export const AUDIT_PAGE_SIZE = 20;

function pageQuery(before?: string | null, limit = AUDIT_PAGE_SIZE): string {
  const query = new URLSearchParams({ limit: String(limit) });
  if (before) query.set("before", before);
  return query.toString();
}

/** Everything done in a class: the class, its course policy and its assessments. */
export function getClassAudit(classId: string, before?: string | null): Promise<AuditPage> {
  return apiGet<AuditPage>(`/api/v1/classes/${classId}/audit?${pageQuery(before)}`);
}

/** Everything done to one assessment. */
export function getAssessmentAudit(assessmentId: string, before?: string | null): Promise<AuditPage> {
  return apiGet<AuditPage>(`/api/v1/assessments/${assessmentId}/audit?${pageQuery(before)}`);
}
