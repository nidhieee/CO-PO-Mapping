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
  /** Bloom's levels printed beside it, e.g. [1, 3] (M3.3); null when none */
  bloom_levels?: number[] | null;
}

/** "Attempt `choose_count` of these questions" (T2.1, DEC-48). */
export interface QuestionGroupRead {
  id: string;
  assessment_id: string;
  /** Worked out from the questions in number order: "Q2–Q4", "Q2, Q4" (NEW-11) */
  label: string;
  choose_count: number;
  question_ids: string[];
  question_nos: string[];
}

/** Top-level questions the extraction marked as one choice (T2.3b): confirmed by entering k. */
export interface QuestionGroupSuggestion {
  /** The label a group of these questions gets (NEW-11) */
  label: string;
  /** The extracted choice label, as read from the paper */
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
  /** Bloom's levels 1-6; [] or null clears them (M3.3) */
  bloom_levels?: number[] | null;
}

/** A group's label is not sent: it is worked out from its questions (NEW-11). */
export interface QuestionGroupFields {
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

/**
 * The up / down arrow (NEW-19): swaps the question's number with its previous
 * / next sibling's, sub-parts included (Q3 up: Q3 -> Q2, Q2 -> Q3). Returns
 * the paper in question-number order.
 */
export function moveQuestion(assessmentId: string, questionId: string, direction: "up" | "down"): Promise<QuestionRead[]> {
  return apiPost<QuestionRead[]>(`${qp(assessmentId)}/questions/${questionId}/move`, { direction });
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

// ── Set A / B papers (M2.5) ─────────────────────────────────────────────────

export interface QuestionSetSummary {
  label: string;
  primary: boolean;
  filename: string | null;
  question_count: number;
  extracted_at: string | null;
}

export interface QuestionSetCell {
  marks: number | null;
  co_codes: string[];
}

export interface QuestionSetComparison {
  label: string;
  primary_label: string;
  errors: string[];
  /** CO differences: info only — each student is scored with their own set's COs (M2.5b) */
  notes: string[];
  rows: {
    question_no: string;
    /** By set label; null = the question is not in that set */
    cells: Record<string, QuestionSetCell | null>;
    structure_mismatch: boolean;
    co_mismatch: boolean;
  }[];
}

export interface QuestionSetsRead {
  sets: QuestionSetSummary[];
  comparisons: QuestionSetComparison[];
}

/** "Add another set": queues its extraction (poll the job); saved for comparison only. */
export function uploadQuestionSet(assessmentId: string, file: File): Promise<JobAccepted> {
  return apiUpload(`/api/v1/assessments/${assessmentId}/question-sets`, file);
}

export function getQuestionSets(assessmentId: string): Promise<QuestionSetsRead> {
  return apiGet<QuestionSetsRead>(`/api/v1/assessments/${assessmentId}/question-sets`);
}

/** One question's CO tags in a non-primary set (M2.5b); codes of the class's CP COs. */
export function setQuestionSetCoTags(
  assessmentId: string,
  label: string,
  questionNo: string,
  coCodes: string[]
): Promise<QuestionSetsRead> {
  return apiPut<QuestionSetsRead>(
    `/api/v1/assessments/${assessmentId}/question-sets/${encodeURIComponent(label)}/co-tags`,
    { question_no: questionNo, co_codes: coCodes }
  );
}

/** Removes a non-primary set while the question paper is not verified. */
export function deleteQuestionSet(assessmentId: string, label: string): Promise<void> {
  return apiDelete(`/api/v1/assessments/${assessmentId}/question-sets/${encodeURIComponent(label)}`);
}
