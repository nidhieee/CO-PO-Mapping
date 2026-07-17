export interface TeacherProfile {
  name: string;
  id: string;
  avatar?: string | null;
  designation?: string;
  department?: string;
  email?: string;
}

export interface DashboardStats {
  total_courses: number;
  total_classes: number;
  total_assessments: number;
}

export interface Course {
  course_code: string;
  course_name: string;
  course_slug: string;
  semester: string;
  number_of_classes: number;
  last_updated: string;
}

export interface DashboardData {
  teacher_profile: TeacherProfile;
  stats: DashboardStats;
  courses: Course[];
}
