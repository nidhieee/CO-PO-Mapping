import { apiDelete, apiGet, apiPatch, apiPost } from "./apiClient";

export interface AssessmentCreate {
  name: string;
  type?: string | null;
  total_marks?: number | null;
  date?: string | null; // ISO date (YYYY-MM-DD)
}

export interface AssessmentUpdate {
  name?: string;
  type?: string | null;
  total_marks?: number | null;
  date?: string | null;
  status?: string;
}

export interface AssessmentInput {
  name: string;
  type?: string | null;
  totalMarks?: number | null;
  date?: string | null;
  status?: string;
}

export interface AssessmentRead {
  id: string;
  class_id: string;
  name: string;
  type: string | null;
  total_marks: number | null;
  date: string | null;
  status: string;
  created_at: string;
  updated_at: string;
}

export function listAssessmentsForClass(classId: string): Promise<AssessmentRead[]> {
  return apiGet<AssessmentRead[]>(`/api/v1/classes/${classId}/assessments`);
}

export function createAssessment(classId: string, data: AssessmentInput): Promise<AssessmentRead> {
  const payload: AssessmentCreate = {
    name: data.name,
    type: data.type,
    total_marks: data.totalMarks,
    date: data.date,
  };
  return apiPost<AssessmentRead>(`/api/v1/classes/${classId}/assessments`, payload);
}

export function getAssessment(assessmentId: string): Promise<AssessmentRead> {
  return apiGet<AssessmentRead>(`/api/v1/assessments/${assessmentId}`);
}

export function updateAssessment(assessmentId: string, data: AssessmentInput): Promise<AssessmentRead> {
  const payload: AssessmentUpdate = {
    name: data.name,
    type: data.type,
    total_marks: data.totalMarks,
    date: data.date,
    status: data.status,
  };
  return apiPatch<AssessmentRead>(`/api/v1/assessments/${assessmentId}`, payload);
}

export function deleteAssessment(assessmentId: string): Promise<void> {
  return apiDelete(`/api/v1/assessments/${assessmentId}`);
}
