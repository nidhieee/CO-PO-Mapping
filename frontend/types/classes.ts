export interface ClassEntry {
  /** Backend UUID. `class_slug` below is also populated with this same
   * value (see frontend/services and DataProvider.tsx) — the backend has
   * no separate slug concept. */
  id: string;
  course_id: string;
  class_name: string;
  class_slug: string;
  division: string;
  branch: string;
  semester: number;
  student_strength: number;
  academic_year: string;
  last_updated: string;
}

export interface CourseClassesData {
  course_code: string;
  course_name: string;
  course_slug: string;
  total_classes: number;
  total_students: number;
  classes: ClassEntry[];
}

export type SortOption = "name-asc" | "name-desc" | "strength-asc" | "strength-desc" | "updated-desc" | "updated-asc";

export interface SortOptionItem {
  value: SortOption;
  label: string;
}
