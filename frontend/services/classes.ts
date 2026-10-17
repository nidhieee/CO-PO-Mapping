import { apiDelete, apiGet, apiPatch, apiPost, apiUpload } from "./apiClient";
import type { CoursePolicySummary } from "./coursePolicies";
import type { JobAccepted } from "./jobs";

export interface ClassCreate {
  academic_year: string;
  /** Full name */
  class_name: string;
  /** Short name, max 15 characters */
  abbreviation: string;
  division?: string | null;
  branch?: string | null;
  semester?: string | null;
  strength?: number | null;
  setup_status?: "draft" | "active";
}

export type ClassUpdate = Partial<Omit<ClassCreate, "academic_year">>;

export interface ClassRead {
  id: string;
  course_id: string;
  academic_year: string;
  class_name: string;
  abbreviation: string;
  /** Readable URL segment, unique within the course */
  slug: string;
  division: string | null;
  branch: string | null;
  semester: string | null;
  /** Derived from semester by the backend (1-2 → 1, 3-4 → 2, …) */
  year_of_study: number | null;
  strength: number | null;
  student_count?: number | null;
  setup_status: "draft" | "active";
  created_at: string;
  updated_at: string;
}

export function listClassesForCourse(
  courseId: string,
  options?: { includeDrafts?: boolean }
): Promise<ClassRead[]> {
  const params = new URLSearchParams();
  if (options?.includeDrafts) params.set("include_drafts", "true");
  const query = params.toString() ? `?${params.toString()}` : "";
  return apiGet<ClassRead[]>(`/api/v1/courses/${courseId}/classes${query}`);
}

/** Resolves a class's URL slug within its course; rejects with a 404 ApiError if unknown. */
export function getClassBySlug(courseId: string, slug: string): Promise<ClassRead> {
  return apiGet<ClassRead>(
    `/api/v1/courses/${courseId}/classes/by-slug/${encodeURIComponent(slug)}`
  );
}

export function getClass(classId: string): Promise<ClassRead> {
  return apiGet<ClassRead>(`/api/v1/classes/${classId}`);
}

export function createClass(courseId: string, data: ClassCreate): Promise<ClassRead> {
  return apiPost<ClassRead>(`/api/v1/courses/${courseId}/classes`, data);
}

export function updateClass(classId: string, data: ClassUpdate): Promise<ClassRead> {
  return apiPatch<ClassRead>(`/api/v1/classes/${classId}`, data);
}

export function deleteClass(classId: string): Promise<void> {
  return apiDelete(`/api/v1/classes/${classId}`);
}

export interface CoursePolicyReplaceImpact {
  assessments: number;
  questions: number;
  marks_uploads: number;
  student_marks: number;
  students: number;
  calculations: number;
  reports: number;
}

export function getCoursePolicyReplaceImpact(classId: string): Promise<CoursePolicyReplaceImpact> {
  return apiGet<CoursePolicyReplaceImpact>(`/api/v1/classes/${classId}/course-policy/replace-impact`);
}

/** Queues the extraction of a Course Policy (first upload or replace) and
 * resolves with the job to follow (hooks/useJob.ts). Rejects with 503 when
 * the AI service is not running and 409 when the class already has one going. */
export function uploadCoursePolicy(classId: string, file: File): Promise<JobAccepted> {
  return apiUpload(`/api/v1/classes/${classId}/course-policy`, file);
}

export function listCoursePoliciesForClass(classId: string): Promise<CoursePolicySummary[]> {
  return apiGet<CoursePolicySummary[]>(`/api/v1/classes/${classId}/course-policies`);
}


export interface StudentRead {
  id: string;
  class_id: string;
  student_identifier: string;
  name: string;
  created_at: string;
}

export function listStudentsForClass(classId: string): Promise<StudentRead[]> {
  return apiGet<StudentRead[]>(`/api/v1/classes/${classId}/students`);
}

export interface ClassReportResponse {
  document_id: string;
  class_id: string;
  generated_at: string;
  file_name: string;
  file_size: number;
}

export interface ClassReportStatusResponse {
  class_id: string;
  can_generate: boolean;
  pending_assessments: string[];
  total_assessments: number;
  calculated_assessments: number;
  has_report: boolean;
  document_id: string | null;
  generated_at: string | null;
  file_size: number | null;
}

export function generateClassReport(classId: string): Promise<ClassReportResponse> {
  return apiPost<ClassReportResponse>(`/api/v1/classes/${classId}/report`);
}

export async function downloadClassReportBlob(classId: string): Promise<Blob> {
  const token = typeof window !== "undefined" ? localStorage.getItem("attainx_auth_token") : null;
  const res = await fetch(`/api/v1/classes/${classId}/report/download`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!res.ok) {
    let msg = `Download failed with HTTP ${res.status}`;
    try {
      const body = await res.json();
      if (body?.error?.message) msg = body.error.message;
    } catch {
      // not json
    }
    throw new Error(msg);
  }
  return res.blob();
}

export function getClassReportStatus(classId: string): Promise<ClassReportStatusResponse> {
  return apiGet<ClassReportStatusResponse>(`/api/v1/classes/${classId}/report/status`);
}

