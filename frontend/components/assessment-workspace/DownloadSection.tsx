"use client";

import { useState } from "react";
import { Button } from "@/components/shared/Button";
import { Download, Loader2 } from "lucide-react";
import { ApiError } from "@/services/apiClient";
import * as reportsApi from "@/services/reports";

interface DownloadSectionProps {
  enabled: boolean;
  calculationId: string | null;
  coursePolicyId?: string | null;
}

export function DownloadSection({ enabled, calculationId, coursePolicyId }: DownloadSectionProps) {
  const [downloading, setDownloading] = useState(false);
  const [error, setError] = useState("");

  const handleDownload = async (regenerate: boolean = false) => {
    if (!calculationId) return;
    setError("");
    setDownloading(true);
    try {
      // Reuses the existing report for this calculation by default; creates/regenerates if requested (B-15)
      const report = await reportsApi.generateReport(
        calculationId,
        coursePolicyId || undefined,
        regenerate
      );
      const blob = await reportsApi.downloadReportBlob(report.id);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `Attainment_Report_${report.id}.xlsx`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to download the report. Please try again.");
    } finally {
      setDownloading(false);
    }
  };

  return (
    <div className="mt-8 pt-8 border-t border-border/40">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-foreground font-heading mb-1">Downloads & Reports</h2>
          <p className="text-sm text-muted-foreground">Export your generated attainment results in various formats.</p>
          {error && <p className="text-xs text-red-500 font-medium mt-2">{error}</p>}
        </div>

        <div className="flex flex-wrap items-center gap-3 w-full sm:w-auto">
          <Button
            variant="outline"
            disabled={!enabled || !calculationId || downloading}
            onClick={() => handleDownload(true)}
            className="w-full sm:w-auto text-xs"
            title="Generate a fresh report file even if one was previously generated"
          >
            Regenerate Report
          </Button>
          <Button
            variant="primary"
            disabled={!enabled || !calculationId || downloading}
            onClick={() => handleDownload(false)}
            className="w-full sm:w-auto"
          >
            {downloading ? (
              <>
                <Loader2 className="mr-2 h-4 w-4 animate-spin" /> Preparing...
              </>
            ) : (
              <>
                <Download className="mr-2 h-4 w-4" /> Download Attainment Report
              </>
            )}
          </Button>
        </div>
      </div>
    </div>
  );
}
