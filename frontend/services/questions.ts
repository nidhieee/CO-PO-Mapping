import { apiGet, apiUpload } from "./apiClient";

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

export function uploadQuestions(
  assessmentId: string,
  coursePolicyId: string,
  file: File
): Promise<QuestionUploadResult> {
  return apiUpload(
    `/api/v1/assessments/${assessmentId}/questions?course_policy_id=${encodeURIComponent(coursePolicyId)}`,
    file
  );
}

export function listQuestionsForAssessment(assessmentId: string): Promise<QuestionRead[]> {
  return apiGet<QuestionRead[]>(`/api/v1/assessments/${assessmentId}/questions`);
}
