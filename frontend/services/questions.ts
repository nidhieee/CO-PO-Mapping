import { apiDelete, apiGet, apiPost, apiUpload } from "./apiClient";
import type { AssessmentRead } from "./assessments";

export interface QuestionRead {
  id: string;
  assessment_id: string;
  question_no: string;
  question_text: string | null;
  max_marks: number;
  section: string | null;
  is_compulsory: boolean | null;
  choice_group: string | null;
  parent_question_id: string | null;
  display_order: number | null;
  created_at: string;
  co_codes: string[];
}

export interface QuestionUploadResult {
  questions: QuestionRead[];
  validation: Record<string, unknown>;
}

export interface QuestionReplaceImpact {
  questions: number;
  question_co_mappings: number;
  marks_uploads: number;
  student_marks: number;
  calculations: number;
  reports: number;
}

export function uploadQuestions(
  assessmentId: string,
  coursePolicyId: string,
  file: File,
  replace: boolean = false
): Promise<QuestionUploadResult> {
  const query = new URLSearchParams({
    course_policy_id: coursePolicyId,
    ...(replace ? { replace: "true" } : {}),
  });
  return apiUpload(
    `/api/v1/assessments/${assessmentId}/questions?${query.toString()}`,
    file
  );
}

export function getQuestionReplaceImpact(assessmentId: string): Promise<QuestionReplaceImpact> {
  return apiGet<QuestionReplaceImpact>(`/api/v1/assessments/${assessmentId}/questions/replace-impact`);
}

export function deleteQuestionsForAssessment(assessmentId: string): Promise<void> {
  return apiDelete(`/api/v1/assessments/${assessmentId}/questions`);
}

export function listQuestionsForAssessment(assessmentId: string): Promise<QuestionRead[]> {
  return apiGet<QuestionRead[]>(`/api/v1/assessments/${assessmentId}/questions`);
}

/** Marks an assessment's question paper as verified by the signed-in user. */
export function approveQuestions(assessmentId: string): Promise<AssessmentRead> {
  return apiPost<AssessmentRead>(`/api/v1/assessments/${assessmentId}/questions/approve`);
}

/** Puts a verified question paper back to "Not verified". */
export function reopenQuestions(assessmentId: string): Promise<AssessmentRead> {
  return apiPost<AssessmentRead>(`/api/v1/assessments/${assessmentId}/questions/reopen`);
}
