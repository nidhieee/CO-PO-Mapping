export interface ClassEntry {
  /** Backend UUID — used for every API call and as the key in client state. */
  id: string;
  course_id: string;
  /** Full name */
  class_name: string;
  abbreviation: string;
  /** Which of the two names is shown — use classLabel() from lib/displayName */
  display_name: "full" | "abbreviation";
  /** Readable URL segment (backend `slug`); only for building links — see lib/routes.ts */
  class_slug: string;
  division: string;
  branch: string;
  semester: number;
  student_strength: number;
  academic_year: string;
  setup_status?: "draft" | "active";
  last_updated: string;
}

export interface CourseClassesData {
  course_code: string;
  course_name: string;
  /** The course's readable URL segment */
  course_slug: string;
  /** Backend counts: active classes only (drafts excluded). */
  total_classes: number;
  total_students: number;
  /** Every class of the course, drafts included. */
  classes: ClassEntry[];
}

export type SortOption = "name-asc" | "name-desc" | "strength-asc" | "strength-desc" | "updated-desc" | "updated-asc";

export interface SortOptionItem {
  value: SortOption;
  label: string;
}
