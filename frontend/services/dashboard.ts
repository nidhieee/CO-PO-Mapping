import { apiGet } from "./apiClient";

/** Totals counted by the backend: active classes only (drafts excluded). */
export interface DashboardStatsRead {
  total_courses: number;
  total_classes: number;
  total_students: number;
  total_assessments: number;
}

export function getDashboardStats(): Promise<DashboardStatsRead> {
  return apiGet<DashboardStatsRead>("/api/v1/dashboard/stats");
}
