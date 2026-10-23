import { ApiError, apiDelete, apiGet, apiPatch, apiPost, apiPut } from "./apiClient";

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

/** One row of the assessment scheme, as extracted. */
export interface SchemeItem {
  assessment_type: string;
  weightage: string;
  rules: string;
  type?: string | null;
  /** The group heading above it in the scheme table ("Class Tests", "Term-work"), M3.4 */
  group?: string | null;
  [key: string]: unknown;
}

export interface SchemeRowView {
  type: string | null;
  total_marks: number | null;
  scaled_marks: number | null;
  /** How many assessment cards the row makes (0 for a total row such as ICA). */
  cards: number;
  /** A total row (ICA, Total): adds up other rows, no card of its own; its marks are shown (NEW-15). */
  is_total: boolean;
  /** False for the term-end exam (TEE): no card, not in attainment (T4.1b). */
  in_attainment?: boolean;
  note: string | null;
}

/** A row of the course policy's "Assessments and Mapping to Course Outcomes" table (M2.4). */
export interface AssessmentCoMapEntry {
  component: string;
  scheme_index: number | null;
  card: string | null;
  co_codes: string[];
  provenance?: { method?: string; page?: number | null; [key: string]: unknown } | null;
}

/** A card the assessment scheme makes: a row of the "COs tested by each assessment" grid. */
export interface AssessmentCardView {
  name: string;
  scheme_index: number;
  type: string | null;
}

export interface CoursePolicyRead {
  id: string;
  class_id: string;
  document_id: string | null;
  academic_year: string;
  academic_year_updated?: string | null;
  duplicate_code_warning?: string | null;
  assessment_warning?: string | null;
  course_name: string | null;
  course_code: string | null;
  abbreviation: string | null;
  department: string | null;
  program: string | null;
  semester: string | null;
  credits: number | null;
  regulation: string | null;
  academic_year_from_document: string | null;
  assessment_scheme: SchemeItem[] | null;
  /** How each scheme row reads as assessment cards (same order). Read-only. */
  assessment_scheme_rows: SchemeRowView[];
  /** The CO × assessment table (M2.4); null when the course policy has none */
  assessment_co_map: AssessmentCoMapEntry[] | null;
  assessment_cards: AssessmentCardView[];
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

/** Marks a course policy as verified by the signed-in user. It is then
 * locked: no edit, replace or re-verify until an admin unlocks it (T2.2b). */
export function approveCoursePolicy(coursePolicyId: string): Promise<CoursePolicyRead> {
  return apiPost<CoursePolicyRead>(`/api/v1/course-policies/${coursePolicyId}/approve`);
}

/** Admin only: puts a verified (locked) course policy back to "Not verified". */
/** What an admin unlock deletes: the calculations and reports built on the verified data (T2.4). */
export interface UnlockImpact {
  calculations: number;
  reports: number;
}

/** Admin only: the class's calculations and reports that unlocking would delete. */
export function getCoursePolicyUnlockImpact(coursePolicyId: string): Promise<UnlockImpact> {
  return apiGet<UnlockImpact>(`/api/v1/course-policies/${coursePolicyId}/unlock-impact`);
}

export function unlockCoursePolicy(coursePolicyId: string): Promise<CoursePolicyRead> {
  return apiPost<CoursePolicyRead>(`/api/v1/course-policies/${coursePolicyId}/unlock`);
}


// ── Review edits (T2.1 endpoints, used by the review page T2.2) ─────────────

export type OutcomeKind = "course-outcomes" | "program-outcomes" | "program-specific-outcomes";

export interface OutcomeRead {
  id: string;
  code: string;
  description: string;
  display_order: number | null;
}

export type CoursePolicyDetails = Partial<
  Pick<
    CoursePolicyRead,
    | "academic_year" | "course_name" | "course_code" | "department" | "program"
    | "semester" | "credits" | "academic_year_from_document"
  >
>;

export interface ValidationIssue {
  code: string;
  message: string;
  /** The row it is about: kind is course_policy, course_outcome, program_outcome,
   * program_specific_outcome or mapping. */
  ref: { kind: string; id: string | null; label: string | null } | null;
}

export interface ValidationReport {
  errors: ValidationIssue[];
  warnings: ValidationIssue[];
}

const base = (id: string) => `/api/v1/course-policies/${id}`;

export function updateCoursePolicy(id: string, fields: CoursePolicyDetails): Promise<CoursePolicyRead> {
  return apiPatch<CoursePolicyRead>(base(id), fields);
}

export function createOutcome(
  id: string, kind: OutcomeKind, body: { code: string; description: string }
): Promise<OutcomeRead> {
  return apiPost<OutcomeRead>(`${base(id)}/${kind}`, body);
}

export function updateOutcome(
  id: string, kind: OutcomeKind, outcomeId: string, body: { code?: string; description?: string }
): Promise<OutcomeRead> {
  return apiPatch<OutcomeRead>(`${base(id)}/${kind}/${outcomeId}`, body);
}

/** 409 while the CO / PO / PSO is still used ("CO3 is used in … Move these first."). */
export function deleteOutcome(id: string, kind: OutcomeKind, outcomeId: string): Promise<void> {
  return apiDelete(`${base(id)}/${kind}/${outcomeId}`);
}

/** One CO × PO/PSO cell: strength 1–3, or null to clear it. */
export function setMappingCell(
  id: string,
  cell: { co_id: string; po_id?: string; pso_id?: string; strength: number | null }
): Promise<{ co_id: string; po_id: string | null; pso_id: string | null; strength: number | null }> {
  return apiPut(`${base(id)}/mapping`, cell);
}

/** Replaces the whole CO × assessment table (M2.4); returns the policy. */
export function setAssessmentCoMap(id: string, entries: AssessmentCoMapEntry[]): Promise<CoursePolicyRead> {
  return apiPut<CoursePolicyRead>(`${base(id)}/assessment-co-map`, {
    entries: entries.map(({ component, scheme_index, card, co_codes }) => ({ component, scheme_index, card, co_codes })),
  });
}

export function addSchemeItem(id: string, item: Partial<SchemeItem>): Promise<SchemeItem[]> {
  return apiPost<SchemeItem[]>(`${base(id)}/assessment-scheme`, item);
}

export function updateSchemeItem(id: string, index: number, item: Partial<SchemeItem>): Promise<SchemeItem[]> {
  return apiPatch<SchemeItem[]>(`${base(id)}/assessment-scheme/${index}`, item);
}

export function deleteSchemeItem(id: string, index: number): Promise<SchemeItem[]> {
  return apiDelete<SchemeItem[]>(`${base(id)}/assessment-scheme/${index}`);
}

export function validateCoursePolicy(id: string): Promise<ValidationReport> {
  return apiGet<ValidationReport>(`${base(id)}/validate`);
}

/** The blocking errors a refused "Mark as verified" (409) sent back, if any. */
export function verifyBlockingErrors(err: unknown): ValidationIssue[] {
  if (!(err instanceof ApiError) || err.status !== 409) return [];
  const details = err.details as { errors?: ValidationIssue[] } | undefined;
  return Array.isArray(details?.errors) ? details.errors : [];
}
