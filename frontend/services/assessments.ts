import { apiDelete, apiGet, apiPatch, apiPost } from "./apiClient";
import type { ReviewStatus } from "./coursePolicies";

export interface AssessmentCreate {
  name: string;
  type?: string | null;
  total_marks?: number | null;
  date?: string | null; // ISO date (YYYY-MM-DD)
}

export interface AssessmentUpdate {
  name?: string;
  type?: string | null;
  total_marks?: number | null;
  date?: string | null;
  status?: string;
  /** Marks-only assessments: the COs it tests (T4.1) */
  co_ids?: string[];
}

export interface AssessmentInput {
  name: string;
  type?: string | null;
  totalMarks?: number | null;
  date?: string | null;
  status?: string;
  /** Marks-only assessments: the COs it tests ("COs tested", T4.1) */
  coIds?: string[];
}

export interface AssessmentRead {
  id: string;
  class_id: string;
  name: string;
  type: string | null;
  total_marks: number | null;
  date: string | null;
  status: string;
  /** Readable URL segment, unique within the class */
  slug: string;
  created_at: string;
  updated_at: string;
  /** "course_policy" when created from the CP's assessment scheme (T0.12) */
  source: "manual" | "course_policy";
  /** Set when the scheme scales the component (e.g. TEE 100 → 50); total_marks stays raw */
  scaled_marks: number | null;
  source_note: string | null;
  /** Teacher sign-off on the question paper: "DRAFT" until marked as verified */
  qp_review_status: ReviewStatus;
  qp_reviewed_by: string | null;
  qp_reviewed_by_name: string | null;
  qp_reviewed_at: string | null;
  /** Teacher sign-off on the marks (T2.4): "DRAFT" until verified; verified marks are locked */
  marks_review_status: ReviewStatus;
  marks_reviewed_by: string | null;
  marks_reviewed_by_name: string | null;
  marks_reviewed_at: string | null;
  /** Set when the question paper is entered by hand (T2.5): it has a question set, maybe still empty */
  qp_manual_started_at: string | null;
  /** Marks-only assessments: the COs it tests, chosen on the card (T4.1); needed before Generate */
  co_ids: string[];
  co_codes: string[];
  /** No-paper cards: "table" (the course policy's assessment–CO table), "all" (no row: every CO) or "card" (set on the card) */
  co_source?: "table" | "all" | "card" | null;
  student_count?: number;
  co_percentage?: number | null;
}

export interface AssessmentsFromCoursePolicyResult {
  created: AssessmentRead[];
  skipped_existing: string[];
  /** Set (and nothing is created) when the policy has no readable assessment scheme */
  warning: string | null;
}

export function createAssessmentsFromCoursePolicy(
  classId: string
): Promise<AssessmentsFromCoursePolicyResult> {
  return apiPost<AssessmentsFromCoursePolicyResult>(
    `/api/v1/classes/${classId}/assessments/from-course-policy`
  );
}

export function listAssessmentsForClass(classId: string): Promise<AssessmentRead[]> {
  return apiGet<AssessmentRead[]>(`/api/v1/classes/${classId}/assessments`);
}

export function createAssessment(classId: string, data: AssessmentInput): Promise<AssessmentRead> {
  const payload: AssessmentCreate = {
    name: data.name,
    type: data.type,
    total_marks: data.totalMarks,
    date: data.date,
  };
  return apiPost<AssessmentRead>(`/api/v1/classes/${classId}/assessments`, payload);
}

/** Resolves an assessment's URL slug within its class; rejects with a 404 ApiError if unknown. */
export function getAssessmentBySlug(classId: string, slug: string): Promise<AssessmentRead> {
  return apiGet<AssessmentRead>(
    `/api/v1/classes/${classId}/assessments/by-slug/${encodeURIComponent(slug)}`
  );
}

export function getAssessment(assessmentId: string): Promise<AssessmentRead> {
  return apiGet<AssessmentRead>(`/api/v1/assessments/${assessmentId}`);
}

export function updateAssessment(assessmentId: string, data: AssessmentInput): Promise<AssessmentRead> {
  const payload: AssessmentUpdate = {
    name: data.name,
    type: data.type,
    total_marks: data.totalMarks,
    date: data.date,
    status: data.status,
    co_ids: data.coIds,
  };
  return apiPatch<AssessmentRead>(`/api/v1/assessments/${assessmentId}`, payload);
}

export function deleteAssessment(assessmentId: string): Promise<void> {
  return apiDelete(`/api/v1/assessments/${assessmentId}`);
}
