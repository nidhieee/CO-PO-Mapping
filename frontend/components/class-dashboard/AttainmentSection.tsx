"use client";

import { useEffect, useState } from "react";
import { BarChart3, FileSpreadsheet, Loader2, RefreshCw, Target } from "lucide-react";
import { Card } from "@/components/shared/Card";
import { Button } from "@/components/shared/Button";
import { Skeleton } from "@/components/shared/Skeleton";
import { useData } from "@/components/providers/DataProvider";
import { byOutcomeCode } from "@/lib/utils";
import { ApiError } from "@/services/apiClient";
import {
  formatPercent,
  getClassAttainment,
  type ClassAttainmentRead,
  type ClassCOAttainment,
  type ClassOutcomeAttainment,
} from "@/services/attainment";
import { downloadClassReportBlob, generateClassReport } from "@/services/classes";

const WEIGHT_SOURCE: Record<string, string> = {
  course_policy: "marks in the course policy",
  max_marks: "max marks",
  paper_total: "paper total",
};

function weightText(weight: number, source: string | null): string {
  const value = Number.isInteger(weight) ? String(weight) : weight.toFixed(2);
  return source && WEIGHT_SOURCE[source] ? `weight ${value} (${WEIGHT_SOURCE[source]})` : `weight ${value}`;
}

/** One CO: its class % and, on hover or focus, each assessment's % and weight. */
function CoCard({ co }: { co: ClassCOAttainment }) {
  const tooltipId = `co-tip-${co.co_id}`;
  return (
    <div
      className="group relative rounded-xl border border-border/60 bg-white p-4 focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/40"
      tabIndex={0}
      aria-describedby={co.contributions.length ? tooltipId : undefined}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-sm font-semibold text-foreground" title={co.description || undefined}>
          {co.code}
        </span>
        <Target className="h-4 w-4 text-muted-foreground" />
      </div>
      <p className="mt-2 text-2xl font-bold text-foreground font-heading">{formatPercent(co.percentage)}</p>
      <p className="mt-1 text-xs text-muted-foreground">
        {co.assessment_count === 0
          ? "Not tested yet"
          : `from ${co.assessment_count} assessment${co.assessment_count === 1 ? "" : "s"}`}
      </p>
      {co.contributions.length > 0 && (
        <div
          id={tooltipId}
          role="tooltip"
          className="pointer-events-none invisible absolute left-0 top-full z-20 mt-2 w-72 rounded-lg border border-border/60 bg-white p-3 text-xs shadow-lg opacity-0 transition-opacity group-hover:visible group-hover:opacity-100 group-focus:visible group-focus:opacity-100"
        >
          <p className="mb-2 font-semibold text-foreground">{co.code}: weighted average</p>
          <ul className="space-y-1.5">
            {co.contributions.map((c) => (
              <li key={c.assessment_id} className="flex items-start justify-between gap-3">
                <span className="text-foreground">{c.name}</span>
                <span className="text-right text-muted-foreground whitespace-nowrap">
                  {formatPercent(c.percentage)}
                  <br />
                  {weightText(c.weight, c.weight_source)}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function OutcomeChip({ outcome }: { outcome: ClassOutcomeAttainment }) {
  return (
    <span
      className="inline-flex items-center gap-1.5 rounded-full border border-border/60 bg-white px-3 py-1 text-xs"
      title={outcome.percentage === null ? "No CO mapped to it has a value yet" : outcome.description || undefined}
    >
      <span className="font-semibold text-foreground">{outcome.code}</span>
      <span className="text-muted-foreground">{formatPercent(outcome.percentage)}</span>
    </span>
  );
}

/**
 * The class's live CO / PO / PSO attainment (T4.1), from
 * `GET /classes/{id}/attainment`: worked out by the backend from the
 * assessments generated so far, reloaded whenever a result may have changed
 * (DataProvider's `attainmentVersion`).
 */
export function AttainmentSection({ classId }: { classId: string }) {
  const { attainmentVersion } = useData();
  const [data, setData] = useState<ClassAttainmentRead | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [retry, setRetry] = useState(0);
  const [generatingReport, setGeneratingReport] = useState(false);
  const [reportError, setReportError] = useState<string | null>(null);

  useEffect(() => {
    if (!classId) return;
    let cancelled = false;
    getClassAttainment(classId)
      .then((result) => {
        if (cancelled) return;
        setData(result);
        setError(null);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof ApiError ? err.message : "Could not load the attainment.");
      });
    return () => {
      cancelled = true;
    };
  }, [classId, attainmentVersion, retry]);

  const pendingAssessments = data ? data.assessments.filter((a) => !a.generated).map((a) => a.name) : [];
  const canGenerateReport = Boolean(data && data.assessments_total > 0 && pendingAssessments.length === 0);

  const handleGenerateReport = async () => {
    if (!classId || !canGenerateReport || generatingReport) return;
    setGeneratingReport(true);
    setReportError(null);
    try {
      await generateClassReport(classId);
      const blob = await downloadClassReportBlob(classId);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `Class_Attainment_Report.xlsx`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setReportError(
        err instanceof ApiError ? err.message : err instanceof Error ? err.message : "Could not generate report."
      );
    } finally {
      setGeneratingReport(false);
    }
  };

  const header = (
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div className="flex flex-wrap items-baseline gap-3">
        <h2 className="text-xl font-bold text-foreground font-heading">Attainment</h2>
        {data && data.assessments_counted > 0 && (
          <span className="text-sm text-muted-foreground">
            Based on {data.assessments_counted} of {data.assessments_total} assessment
            {data.assessments_total === 1 ? "" : "s"}
          </span>
        )}
      </div>

      <div className="flex items-center gap-2">
        <span
          title={
            !canGenerateReport
              ? pendingAssessments.length > 0
                ? `Pending calculations: ${pendingAssessments.join(", ")}`
                : "No assessments in this class"
              : undefined
          }
        >
          <Button
            variant="secondary"
            onClick={handleGenerateReport}
            disabled={!canGenerateReport || generatingReport}
            className="gap-2 bg-white border border-border/60 hover:bg-slate-50 text-foreground"
          >
            {generatingReport ? (
              <Loader2 className="h-4 w-4 animate-spin text-primary" />
            ) : (
              <FileSpreadsheet className="h-4 w-4 text-emerald-600" />
            )}
            Generate class report
          </Button>
        </span>
      </div>
    </div>
  );

  return (
    <div className="space-y-4">
      {header}

      {reportError && (
        <p role="alert" className="text-xs text-red-600 font-medium">
          {reportError}
        </p>
      )}

      {error && !data ? (
        <Card className="p-6 space-y-3">
          <div className="flex flex-wrap items-center gap-3">
            <p className="text-sm text-red-600">{error}</p>
            <Button variant="outline" size="sm" onClick={() => setRetry((r) => r + 1)}>
              <RefreshCw className="h-4 w-4" />
              Retry
            </Button>
          </div>
        </Card>
      ) : !data ? (
        <Card className="p-6 space-y-4">
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
            {[0, 1, 2, 3, 4].map((i) => (
              <Skeleton key={i} className="h-24 rounded-xl" />
            ))}
          </div>
        </Card>
      ) : data.assessments_counted === 0 ? (
        <Card className="p-8 text-center border-dashed">
          <div className="flex flex-col items-center justify-center max-w-md mx-auto space-y-3">
            <div className="p-3 bg-muted rounded-full text-muted-foreground">
              <BarChart3 className="h-6 w-6" />
            </div>
            <p className="text-sm text-muted-foreground">Generate an assessment to see attainment.</p>
          </div>
        </Card>
      ) : (
        <Card className="p-6 space-y-5">
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
            {data.course_outcomes.map((co) => (
              <CoCard key={co.co_id} co={co} />
            ))}
          </div>
          {data.program_outcomes.length + data.program_specific_outcomes.length > 0 && (
            <div className="space-y-2">
              <p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">PO / PSO</p>
              <div className="flex flex-wrap gap-2">
                {/* By number: PO1, PO2 … PO10, then PSO1 … (NEW-17) */}
                {[...[...data.program_outcomes].sort(byOutcomeCode), ...[...data.program_specific_outcomes].sort(byOutcomeCode)].map((o) => (
                  <OutcomeChip key={o.id} outcome={o} />
                ))}
              </div>
            </div>
          )}
          <p className="text-xs text-muted-foreground">
            A student attains a question with at least {data.threshold}% of its marks. CO % is weighted by each
            assessment&apos;s marks; PO / PSO % is weighted by the CO mapping strength. The term-end exam (TEE) is not counted.
          </p>
        </Card>
      )}
    </div>
  );
}
