import { apiDelete, apiGet, apiPost } from "./apiClient";

export type ReviewStatus = "DRAFT" | "APPROVED";

export interface CourseOutcomeRead {
  id: string;
  code: string;
  description: string;
  display_order: number | null;
}

export interface ProgramOutcomeRead {
  id: string;
  code: string;
  description: string;
  display_order: number | null;
}

export interface ProgramSpecificOutcomeRead {
  id: string;
  code: string;
  description: string;
  display_order: number | null;
}

export interface COPOMappingRead {
  id: string;
  co_id: string;
  po_id: string | null;
  pso_id: string | null;
  strength: number;
}

export interface CoursePolicyRead {
  id: string;
  class_id: string;
  document_id: string | null;
  academic_year: string;
  course_name: string | null;
  course_code: string | null;
  abbreviation: string | null;
  department: string | null;
  program: string | null;
  semester: string | null;
  credits: number | null;
  regulation: string | null;
  academic_year_from_document: string | null;
  assessment_scheme: Record<string, unknown>[] | null;
  status: string;
  /** Teacher sign-off: "DRAFT" until someone marks it as verified */
  review_status: ReviewStatus;
  reviewed_by: string | null;
  reviewed_by_name: string | null;
  reviewed_at: string | null;
  version: number;
  is_active: boolean;
  created_at: string;
  updated_at: string;
  course_outcomes: CourseOutcomeRead[];
  program_outcomes: ProgramOutcomeRead[];
  program_specific_outcomes: ProgramSpecificOutcomeRead[];
  co_po_mappings: COPOMappingRead[];
}

export interface CoursePolicySummary {
  id: string;
  academic_year: string;
  course_name: string | null;
  status: string;
  /** Teacher sign-off: "DRAFT" until someone marks it as verified */
  review_status: ReviewStatus;
  reviewed_by: string | null;
  reviewed_by_name: string | null;
  reviewed_at: string | null;
  version: number;
  is_active: boolean;
  created_at: string;
}

export function getCoursePolicy(coursePolicyId: string): Promise<CoursePolicyRead> {
  return apiGet<CoursePolicyRead>(`/api/v1/course-policies/${coursePolicyId}`);
}

export function deleteCoursePolicy(coursePolicyId: string): Promise<void> {
  return apiDelete(`/api/v1/course-policies/${coursePolicyId}`);
}

/** Marks a course policy as verified by the signed-in user. */
export function approveCoursePolicy(coursePolicyId: string): Promise<CoursePolicyRead> {
  return apiPost<CoursePolicyRead>(`/api/v1/course-policies/${coursePolicyId}/approve`);
}

/** Puts a verified course policy back to "Not verified". */
export function reopenCoursePolicy(coursePolicyId: string): Promise<CoursePolicyRead> {
  return apiPost<CoursePolicyRead>(`/api/v1/course-policies/${coursePolicyId}/reopen`);
}
