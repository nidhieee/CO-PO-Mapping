import { apiDelete, apiGet, apiPost, apiUpload } from "./apiClient";
import type { AssessmentRead } from "./assessments";
import type { JobAccepted } from "./jobs";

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

export interface QuestionReplaceImpact {
  questions: number;
  question_co_mappings: number;
  marks_uploads: number;
  student_marks: number;
  calculations: number;
  reports: number;
}

/** Queues the extraction of a Question Paper and resolves with the job to
 * follow (hooks/useJob.ts). Rejects with 503 when the AI service is not
 * running and 409 when the assessment already has one going. */
export function uploadQuestions(
  assessmentId: string,
  coursePolicyId: string,
  file: File,
  replace: boolean = false
): Promise<JobAccepted> {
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
