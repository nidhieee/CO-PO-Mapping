import { apiDelete, apiGet, apiPatch, apiPost, apiUpload } from "./apiClient";
import type { CoursePolicyRead, CoursePolicySummary } from "./coursePolicies";

export interface ClassCreate {
  academic_year: string;
  class_name: string;
  division?: string | null;
  branch?: string | null;
  semester?: string | null;
  year_of_study?: number | null;
  strength?: number | null;
}

export type ClassUpdate = Partial<Omit<ClassCreate, "academic_year">>;

export interface ClassRead {
  id: string;
  course_id: string;
  academic_year: string;
  class_name: string;
  division: string | null;
  branch: string | null;
  semester: string | null;
  year_of_study: number | null;
  strength: number | null;
  created_at: string;
  updated_at: string;
}

export function listClassesForCourse(courseId: string): Promise<ClassRead[]> {
  return apiGet<ClassRead[]>(`/api/v1/courses/${courseId}/classes`);
}

export function getClass(classId: string): Promise<ClassRead> {
  return apiGet<ClassRead>(`/api/v1/classes/${classId}`);
}

export function createClass(courseId: string, data: ClassCreate): Promise<ClassRead> {
  return apiPost<ClassRead>(`/api/v1/courses/${courseId}/classes`, data);
}

export function updateClass(classId: string, data: ClassUpdate): Promise<ClassRead> {
  return apiPatch<ClassRead>(`/api/v1/classes/${classId}`, data);
}

export function deleteClass(classId: string): Promise<void> {
  return apiDelete(`/api/v1/classes/${classId}`);
}

export function uploadCoursePolicy(
  classId: string,
  file: File
): Promise<{ course_policy: CoursePolicyRead; validation: Record<string, unknown> }> {
  return apiUpload(`/api/v1/classes/${classId}/course-policy`, file);
}

export function listCoursePoliciesForClass(classId: string): Promise<CoursePolicySummary[]> {
  return apiGet<CoursePolicySummary[]>(`/api/v1/classes/${classId}/course-policies`);
}

export interface StudentRead {
  id: string;
  class_id: string;
  student_identifier: string;
  name: string;
  created_at: string;
}

export function listStudentsForClass(classId: string): Promise<StudentRead[]> {
  return apiGet<StudentRead[]>(`/api/v1/classes/${classId}/students`);
}

