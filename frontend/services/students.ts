import { apiGet } from "./apiClient";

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
