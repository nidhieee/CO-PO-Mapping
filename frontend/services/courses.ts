import { apiDelete, apiGet, apiPatch, apiPost } from "./apiClient";

export interface CourseCreate {
  code: string;
  name: string;
  abbreviation?: string | null;
  department?: string | null;
  program?: string | null;
  credits?: number | null;
}

export type CourseUpdate = Partial<CourseCreate>;

export interface CourseRead {
  id: string;
  code: string;
  name: string;
  abbreviation: string | null;
  department: string | null;
  program: string | null;
  credits: number | null;
  created_at: string;
  updated_at: string;
}

export function listCourses(): Promise<CourseRead[]> {
  return apiGet<CourseRead[]>("/api/v1/courses");
}

export function getCourse(courseId: string): Promise<CourseRead> {
  return apiGet<CourseRead>(`/api/v1/courses/${courseId}`);
}

export function createCourse(data: CourseCreate): Promise<CourseRead> {
  return apiPost<CourseRead>("/api/v1/courses", data);
}

export function updateCourse(courseId: string, data: CourseUpdate): Promise<CourseRead> {
  return apiPatch<CourseRead>(`/api/v1/courses/${courseId}`, data);
}

export function deleteCourse(courseId: string): Promise<void> {
  return apiDelete(`/api/v1/courses/${courseId}`);
}
