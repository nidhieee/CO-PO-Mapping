export interface TeacherProfile {
  name: string;
  id: string;
  avatar?: string | null;
  designation?: string;
  department?: string;
  email?: string;
}

/** Counted by the backend (GET /dashboard/stats); active classes only. */
export interface DashboardStats {
  total_courses: number;
  total_classes: number;
  total_students: number;
  total_assessments: number;
}

export interface Course {
  /** Backend UUID — used for every API call and as the key in client state. */
  id: string;
  course_code: string;
  /** Full name */
  course_name: string;
  abbreviation: string;
  /** Which of the two names is shown — use courseLabel() from lib/displayName */
  display_name: "full" | "abbreviation";
  /** Readable URL segment (backend `slug`); only for building links — see lib/routes.ts */
  course_slug: string;
  semester: string;
  /** Backend counts: active classes only, and the sum of their strength. */
  number_of_classes: number;
  student_count: number;
  /** Classes still in "Setup incomplete". */
  draft_class_count: number;
  last_updated: string;
}

export interface DashboardData {
  teacher_profile: TeacherProfile;
  stats: DashboardStats;
  courses: Course[];
}
