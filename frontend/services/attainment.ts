import { apiGet, apiPost } from "./apiClient";

export interface QuestionAttainmentRead {
  id: string;
  question_id: string;
  co_id: string;
  max_marks: number;
  threshold_marks: number;
  valid_student_count: number;
  students_above_threshold: number;
  attainment_percentage: number;
}

export interface COAttainmentRead {
  id: string;
  co_id: string;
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
