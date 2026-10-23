import { apiDownload, apiGet, apiPost } from "./apiClient";

export interface ReportRead {
  id: string;
  assessment_id: string;
  calculation_id: string;
  document_id: string | null;
  report_type: string;
  generated_at: string;
  status: string;
}

export function generateReport(
  calculationId: string,
  coursePolicyId?: string
): Promise<ReportRead> {
  const params = new URLSearchParams();
  if (coursePolicyId) params.set("course_policy_id", coursePolicyId);
  const query = params.toString() ? `?${params.toString()}` : "";
  return apiPost<ReportRead>(`/api/v1/attainment-calculations/${calculationId}/reports${query}`);
}

export function getReport(reportId: string): Promise<ReportRead> {
  return apiGet<ReportRead>(`/api/v1/reports/${reportId}`);
}

/** Downloads and saves a per-assessment attainment report under the backend's file name. */
export function downloadReport(reportId: string): Promise<string> {
  return apiDownload(`/api/v1/reports/${reportId}/download`, `Attainment_Report_${reportId}.xlsx`);
}
