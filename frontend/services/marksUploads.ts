import { apiDelete, apiGet, apiPost, apiUpload } from "./apiClient";
import type { AssessmentRead } from "./assessments";
import type { UnlockImpact, ValidationReport } from "./coursePolicies";

export interface MarksUploadRead {
  id: string;
  assessment_id: string;
  document_id: string | null;
  template_version: string | null;
  file_hash: string | null;
  uploaded_at: string;
  status: string;
  validation_result: Record<string, unknown> | null;
  student_count: number;
}

export interface MarksUploadResult {
  marks_upload: MarksUploadRead;
  validation: Record<string, unknown>;
}

export interface MarksReplaceImpact {
  marks_uploads: number;
  student_marks: number;
  calculations: number;
  reports: number;
}

export function uploadMarks(
  assessmentId: string,
  file: File,
  replace: boolean = false
): Promise<MarksUploadResult> {
  const query = replace ? "?replace=true" : "";
  return apiUpload(`/api/v1/assessments/${assessmentId}/marks-uploads${query}`, file);
}

export function getMarksReplaceImpact(assessmentId: string): Promise<MarksReplaceImpact> {
  return apiGet<MarksReplaceImpact>(`/api/v1/assessments/${assessmentId}/marks/replace-impact`);
}

export function listMarksUploadsForAssessment(assessmentId: string): Promise<MarksUploadRead[]> {
  return apiGet<MarksUploadRead[]>(`/api/v1/assessments/${assessmentId}/marks-uploads`);
}

export function deleteMarksUpload(marksUploadId: string): Promise<void> {
  return apiDelete(`/api/v1/marks-uploads/${marksUploadId}`);
}

// ── Marks verification (T2.4) ──

/** The latest marks upload as students × questions, read-only. */
export interface MarksGrid {
  marks_upload_id: string | null;
  questions: { id: string; question_no: string; max_marks: number }[];
  /** `marks` has one value per question, in `questions` order; null = blank */
  students: { id: string; identifier: string; name: string; marks: (number | null)[] }[];
  summary: { students: number; questions: number; skipped_rows: number; warnings: number };
}

const marks = (assessmentId: string) => `/api/v1/assessments/${assessmentId}/marks`;

export function getMarksGrid(assessmentId: string): Promise<MarksGrid> {
  return apiGet<MarksGrid>(marks(assessmentId));
}

export function validateMarks(assessmentId: string): Promise<ValidationReport> {
  return apiGet<ValidationReport>(`${marks(assessmentId)}/validate`);
}

/** Verified marks are locked: replace and delete answer 409 until an admin unlocks them. */
export function approveMarks(assessmentId: string): Promise<AssessmentRead> {
  return apiPost<AssessmentRead>(`${marks(assessmentId)}/approve`);
}

/** Admin only: what unlocking would delete. */
export function getMarksUnlockImpact(assessmentId: string): Promise<UnlockImpact> {
  return apiGet<UnlockImpact>(`${marks(assessmentId)}/unlock-impact`);
}

/** Admin only: back to "Not verified"; the assessment's calculations and reports are deleted. */
export function unlockMarks(assessmentId: string): Promise<AssessmentRead> {
  return apiPost<AssessmentRead>(`${marks(assessmentId)}/unlock`);
}
