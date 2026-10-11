import { apiDelete, apiGet, apiUpload } from "./apiClient";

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

