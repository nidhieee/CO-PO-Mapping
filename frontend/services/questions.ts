import { apiDelete, apiGet, apiPatch, apiPost, apiPut, apiUpload } from "./apiClient";
import type { AssessmentRead } from "./assessments";
import type { UnlockImpact, ValidationReport } from "./coursePolicies";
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
  /** The optional group ("attempt k of n") it belongs to, if any */
  group_id: string | null;
  created_at: string;
  co_codes: string[];
  /** The same COs by id, for editing the tags */
  co_ids: string[];
}

/** "Attempt `choose_count` of these questions" (T2.1, DEC-48). */
export interface QuestionGroupRead {
  id: string;
  assessment_id: string;
  label: string;
  choose_count: number;
  question_ids: string[];
  question_nos: string[];
}

/** Top-level questions the extraction marked as one choice (T2.3b): confirmed by entering k. */
export interface QuestionGroupSuggestion {
  choice_group: string;
  question_ids: string[];
  question_nos: string[];
}

/** The editable fields of a question; only the ones sent change. */
export interface QuestionFields {
  question_no?: string;
  question_text?: string | null;
  max_marks?: number;
  section?: string | null;
  /** null makes it a top-level question */
  parent_question_id?: string | null;
}

export interface QuestionGroupFields {
  label?: string;
  choose_count?: number;
  question_ids?: string[];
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

/** Marks an assessment's question paper as verified by the signed-in user.
 * A verified paper is locked: every edit, replace and a second verify answer
 * 409 until an admin unlocks it. */
export function approveQuestions(assessmentId: string): Promise<AssessmentRead> {
  return apiPost<AssessmentRead>(`/api/v1/assessments/${assessmentId}/questions/approve`);
}

/** "Enter questions manually" (T2.5): an empty DRAFT question set, filled in the review
 * modal. Needs the course policy verified; 409 if questions exist or one is being extracted. */
export function startManualQuestionPaper(assessmentId: string): Promise<AssessmentRead> {
  return apiPost<AssessmentRead>(`/api/v1/assessments/${assessmentId}/questions/start-manual`);
}

/** Admin only: what unlocking the question paper would delete. */
export function getQuestionsUnlockImpact(assessmentId: string): Promise<UnlockImpact> {
  return apiGet<UnlockImpact>(`/api/v1/assessments/${assessmentId}/questions/unlock-impact`);
}

/** Admin only: puts a verified question paper back to "Not verified"; its calculations and reports are deleted. */
export function unlockQuestions(assessmentId: string): Promise<AssessmentRead> {
  return apiPost<AssessmentRead>(`/api/v1/assessments/${assessmentId}/questions/unlock`);
}

// ── Review edits (T2.1 API, T2.3 screen) ──

const qp = (assessmentId: string) => `/api/v1/assessments/${assessmentId}`;

export function validateQuestions(assessmentId: string): Promise<ValidationReport> {
  return apiGet<ValidationReport>(`${qp(assessmentId)}/questions/validate`);
}

export function createQuestion(
  assessmentId: string,
  fields: QuestionFields & { question_no: string; max_marks: number }
): Promise<QuestionRead> {
  return apiPost<QuestionRead>(`${qp(assessmentId)}/questions/manual`, fields);
}

export function updateQuestion(assessmentId: string, questionId: string, fields: QuestionFields): Promise<QuestionRead> {
  return apiPatch<QuestionRead>(`${qp(assessmentId)}/questions/${questionId}`, fields);
}

export function deleteQuestion(assessmentId: string, questionId: string): Promise<void> {
  return apiDelete(`${qp(assessmentId)}/questions/${questionId}`);
}

/** `questionIds` lists every question of the paper once, in the new order. */
export function reorderQuestions(assessmentId: string, questionIds: string[]): Promise<QuestionRead[]> {
  return apiPut<QuestionRead[]>(`${qp(assessmentId)}/questions/reorder`, { question_ids: questionIds });
}

/** Replaces the question's COs (COs of the class's course policy only); [] clears. */
export function setQuestionCoTags(assessmentId: string, questionId: string, coIds: string[]): Promise<QuestionRead> {
  return apiPut<QuestionRead>(`${qp(assessmentId)}/questions/${questionId}/co-tags`, { co_ids: coIds });
}

export function listQuestionGroups(assessmentId: string): Promise<QuestionGroupRead[]> {
  return apiGet<QuestionGroupRead[]>(`${qp(assessmentId)}/question-groups`);
}

export function listQuestionGroupSuggestions(assessmentId: string): Promise<QuestionGroupSuggestion[]> {
  return apiGet<QuestionGroupSuggestion[]>(`${qp(assessmentId)}/question-groups/suggestions`);
}

export function createQuestionGroup(
  assessmentId: string,
  fields: Required<QuestionGroupFields>
): Promise<QuestionGroupRead> {
  return apiPost<QuestionGroupRead>(`${qp(assessmentId)}/question-groups`, fields);
}

export function updateQuestionGroup(
  assessmentId: string,
  groupId: string,
  fields: QuestionGroupFields
): Promise<QuestionGroupRead> {
  return apiPatch<QuestionGroupRead>(`${qp(assessmentId)}/question-groups/${groupId}`, fields);
}

export function deleteQuestionGroup(assessmentId: string, groupId: string): Promise<void> {
  return apiDelete(`${qp(assessmentId)}/question-groups/${groupId}`);
}
