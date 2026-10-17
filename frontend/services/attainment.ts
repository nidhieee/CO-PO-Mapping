import { apiGet, apiPost } from "./apiClient";

/** One (leaf question, CO) result of a calculation (T4.1). */
export interface QuestionAttainmentRead {
  id: string;
  question_id: string;
  question_no: string | null;
  display_order: number | null;
  co_id: string;
  co_code: string | null;
  max_marks: number;
  threshold_marks: number;
  /** Attempted: students with a number entered (blank and AB left out) */
  valid_student_count: number;
  /** Attained: of those, marks >= 40% of the max */
  students_above_threshold: number;
  /** attained / attempted × 100, full precision; null when nobody attempted it */
  attainment_percentage: number | null;
}

/** The assessment CO %: the average of its questions' %. */
export interface COAttainmentRead {
  id: string;
  co_id: string;
  co_code: string | null;
  attainment_percentage: number;
}

export interface AttainmentCalculationRead {
  id: string;
  assessment_id: string;
  marks_upload_id: string;
  calculation_version: string;
  threshold: number;
  status: string;
  created_at: string;
  completed_at: string | null;
  question_attainments: QuestionAttainmentRead[];
  co_attainments: COAttainmentRead[];
}

export function runAttainmentCalculation(
  assessmentId: string,
  marksUploadId: string
): Promise<AttainmentCalculationRead> {
  return apiPost<AttainmentCalculationRead>(`/api/v1/assessments/${assessmentId}/attainment-calculations`, {
    marks_upload_id: marksUploadId,
  });
}

export function listAttainmentCalculations(assessmentId: string): Promise<AttainmentCalculationRead[]> {
  return apiGet<AttainmentCalculationRead[]>(`/api/v1/assessments/${assessmentId}/attainment-calculations`);
}

export function getAttainmentCalculation(calculationId: string): Promise<AttainmentCalculationRead> {
  return apiGet<AttainmentCalculationRead>(`/api/v1/attainment-calculations/${calculationId}`);
}

/** A % for display: values are stored at full precision and rounded only here (2 decimals). */
export function formatPercent(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return `${value.toFixed(2)}%`;
}

// ── Class attainment (T4.1): GET /classes/{id}/attainment ──

export interface ClassCOContribution {
  assessment_id: string;
  name: string;
  type: string | null;
  percentage: number;
  weight: number;
  /** "course_policy" (marks in the scheme), "max_marks" or "paper_total" */
  weight_source: string | null;
}

export interface ClassCOAttainment {
  co_id: string;
  code: string;
  description: string | null;
  /** Weighted average over the contributing assessments; null when none tests it */
  percentage: number | null;
  assessment_count: number;
  contributions: ClassCOContribution[];
}

export interface ClassOutcomeAttainment {
  id: string;
  code: string;
  description: string | null;
  percentage: number | null;
}

export interface ClassAttainmentRead {
  class_id: string;
  threshold: number;
  /** "Based on N of M assessments" (the TEE and ICA never count) */
  assessments_total: number;
  assessments_counted: number;
  assessments: {
    assessment_id: string;
    name: string;
    type: string | null;
    slug: string;
    generated: boolean;
    weight: number | null;
    weight_source: string | null;
  }[];
  course_outcomes: ClassCOAttainment[];
  program_outcomes: ClassOutcomeAttainment[];
  program_specific_outcomes: ClassOutcomeAttainment[];
}

export function getClassAttainment(classId: string): Promise<ClassAttainmentRead> {
  return apiGet<ClassAttainmentRead>(`/api/v1/classes/${classId}/attainment`);
}

/** The backend only returns per-CO attainment percentages — there is no
 * single blended figure. Documented assumption (see docs/backend code
 * needed.md, BE item on dashboard/rollup aggregation): the simple average
 * of this calculation's per-CO percentages is used wherever the UI needs
 * one overall number (assessment cards, workspace statistics). */
export function overallAttainmentPercentage(calculation: AttainmentCalculationRead): number {
  const { co_attainments } = calculation;
  if (co_attainments.length === 0) return 0;
  const sum = co_attainments.reduce((acc, co) => acc + co.attainment_percentage, 0);
  return Math.round((sum / co_attainments.length) * 100) / 100;
}
