import { apiDelete, apiGet, apiPatch, apiPost } from "./apiClient";

export interface CourseCreate {
  code: string;
  /** Full name */
  name: string;
  /** Short name, max 15 characters */
  abbreviation: string;
  /** Which name the UI shows; defaults to "full" */
  display_name?: "full" | "abbreviation";
  department?: string | null;
  credits?: number | null;
}

export type CourseUpdate = Partial<CourseCreate>;

export interface CourseRead {
  id: string;
  code: string;
  name: string;
  abbreviation: string;
  display_name: "full" | "abbreviation";
  /** Readable URL segment, unique across courses */
  slug: string;
  department: string | null;
  credits: number | null;
  created_at: string;
  updated_at: string;
  /** Counted by the backend on every read: active classes only. */
  class_count: number;
  /** Classes still in "Setup incomplete". */
  draft_class_count: number;
  /** Sum of the active classes' strength. */
  student_count: number;
}

export function listCourses(): Promise<CourseRead[]> {
  return apiGet<CourseRead[]>("/api/v1/courses");
}

/** Resolves a course's URL slug to the course; rejects with a 404 ApiError if unknown. */
export function getCourseBySlug(slug: string): Promise<CourseRead> {
  return apiGet<CourseRead>(`/api/v1/courses/by-slug/${encodeURIComponent(slug)}`);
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
