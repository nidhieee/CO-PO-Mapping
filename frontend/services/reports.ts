import { apiGetBlob, apiGet, apiPost } from "./apiClient";

export interface ReportRead {
  id: string;
  assessment_id: string;
  calculation_id: string;
  document_id: string | null;
  report_type: string;
  generated_at: string;
  status: string;
}

export function generateReport(calculationId: string, coursePolicyId?: string): Promise<ReportRead> {
  const query = coursePolicyId ? `?course_policy_id=${encodeURIComponent(coursePolicyId)}` : "";
  return apiPost<ReportRead>(`/api/v1/attainment-calculations/${calculationId}/reports${query}`);
}

export function getReport(reportId: string): Promise<ReportRead> {
  return apiGet<ReportRead>(`/api/v1/reports/${reportId}`);
}

export function downloadReportBlob(reportId: string): Promise<Blob> {
  return apiGetBlob(`/api/v1/reports/${reportId}/download`);
}
