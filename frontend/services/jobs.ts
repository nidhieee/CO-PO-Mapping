import { apiGet, apiPost } from "./apiClient";
import type { AssessmentRead } from "./assessments";

/**
 * Background extraction jobs. A Course Policy or Question Paper upload only
 * queues a job (HTTP 202 + `job_id`); the backend's worker extracts and
 * saves. Progress and the result are read here — see hooks/useJob.ts.
 */

export type JobKind = "cp_extract" | "qp_extract";
export type JobStatus = "queued" | "running" | "succeeded" | "failed";

/** Answer of an upload that was queued (HTTP 202). */
export interface JobAccepted {
  job_id: string;
}

/** `result` of a finished Course Policy job. */
export interface CpJobResult {
  course_policy_id: string;
  validation: Record<string, unknown>;
  /** Assessment cards created from the CP's assessment scheme */
  created_assessments: AssessmentRead[];
  assessment_warning: string | null;
}

/** `result` of a finished Question Paper job. */
export interface QpJobResult {
  assessment_id: string;
  question_ids: string[];
  question_count: number;
  validation: Record<string, unknown>;
}

export interface JobRead {
  id: string;
  kind: JobKind;
  status: JobStatus;
  class_id: string | null;
  assessment_id: string | null;
  /** Question Paper jobs: true when it replaces an existing question paper */
  replace: boolean;
  /** "add_set": another set (A / B) of the question paper (M2.5); null otherwise */
  mode?: string | null;
  original_filename: string;
  /** The step running now */
  step: string | null;
  /** Steps before this index are done; equals `steps_total` on success */
  step_index: number;
  steps_total: number;
  /** Every step of this kind of job, in order */
  steps: string[];
  /** User-safe text, set when the job failed */
  error: string | null;
  /** What was saved, set when the job succeeded */
  result: Record<string, unknown> | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  /** Set once a failed job was dismissed (T2.5) */
  dismissed_at: string | null;
  /** Seconds since the upload, by the server's clock */
  elapsed_seconds: number;
}

/** The steps each kind of job reports — shown before the job has been read. */
export const CP_JOB_STEPS = [
  "Reading PDF",
  "Course details",
  "Course outcomes",
  "Program outcomes",
  "CO-PO mapping",
  "Assessment scheme",
  "Saving",
];
export const QP_JOB_STEPS = ["Reading PDF", "Questions", "CO tags", "Saving"];

export function isJobActive(job: JobRead | null | undefined): boolean {
  return job?.status === "queued" || job?.status === "running";
}

export function isJobFinished(job: JobRead | null | undefined): boolean {
  return job?.status === "succeeded" || job?.status === "failed";
}

export function cpJobResult(job: JobRead | null | undefined): CpJobResult | null {
  return job?.kind === "cp_extract" && job.status === "succeeded" && job.result
    ? (job.result as unknown as CpJobResult)
    : null;
}

export function qpJobResult(job: JobRead | null | undefined): QpJobResult | null {
  return job?.kind === "qp_extract" && job.status === "succeeded" && job.result
    ? (job.result as unknown as QpJobResult)
    : null;
}

export function getJob(jobId: string): Promise<JobRead> {
  return apiGet<JobRead>(`/api/v1/jobs/${jobId}`);
}

/** The class's queued or running Course Policy job, or null. */
export function getActiveJobForClass(classId: string): Promise<JobRead | null> {
  return apiGet<JobRead | null>(`/api/v1/classes/${classId}/jobs/active`);
}

/** The assessment's queued or running Question Paper job, or null. */
export function getActiveJobForAssessment(assessmentId: string): Promise<JobRead | null> {
  return apiGet<JobRead | null>(`/api/v1/assessments/${assessmentId}/jobs/active`);
}

/** Hides a failed job: the class page / workspace stop showing it, also after a reload (T2.5). */
export function dismissJob(jobId: string): Promise<JobRead> {
  return apiPost<JobRead>(`/api/v1/jobs/${jobId}/dismiss`);
}
