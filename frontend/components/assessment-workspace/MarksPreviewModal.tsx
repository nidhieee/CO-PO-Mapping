"use client";

import { AlertCircle, AlertTriangle, CheckCircle2, Loader2, Save, UserPlus, Users } from "lucide-react";
import { Modal } from "@/components/shared/Modal";
import { Button } from "@/components/shared/Button";
import { formatMarks } from "@/components/review/questionPaper";
import type { MarksIssue, MarksPreview } from "@/services/marksUploads";

interface MarksPreviewModalProps {
  isOpen: boolean;
  fileName: string;
  preview: MarksPreview | null;
  /** The check itself is running */
  checking: boolean;
  saving: boolean;
  /** The check or the save failed as a whole (not the template, etc.) */
  error: string | null;
  /** Problems the save reported (422), shown instead of the preview's */
  saveErrors?: MarksIssue[] | null;
  onSave: () => void;
  onClose: () => void;
  onDownloadTemplate?: () => void;
}

function IssueList({ items, tone }: { items: MarksIssue[]; tone: "error" | "warning" }) {
  const styles =
    tone === "error"
      ? "border-red-200 bg-red-50 text-red-800"
      : "border-amber-200 bg-amber-50 text-amber-800";
  return (
    <ul className={`max-h-56 overflow-auto rounded-xl border p-3 text-sm space-y-1 ${styles}`}>
      {items.map((item, i) => (
        <li key={`${item.cell}-${i}`} className="flex gap-2">
          {tone === "error" ? (
            <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
          ) : (
            <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
          )}
          <span>{item.message}</span>
        </li>
      ))}
    </ul>
  );
}

/**
 * The dry run of a filled-in marks template (T3.3): what would be saved —
 * students found (new / already in the class), how many attempted each
 * question — and every problem with its cell. "Save marks" only when there
 * are no errors; warnings never block.
 */
export function MarksPreviewModal({
  isOpen,
  fileName,
  preview,
  checking,
  saving,
  error,
  saveErrors,
  onSave,
  onClose,
  onDownloadTemplate,
}: MarksPreviewModalProps) {
  const errors = saveErrors ?? preview?.errors ?? [];
  const warnings = preview?.warnings ?? [];
  const canSave = Boolean(preview?.can_save) && errors.length === 0 && !checking && !saving && !error;

  const stat = (icon: React.ReactNode, label: string, value: number) => (
    <div className="rounded-xl border border-border/40 bg-white p-3">
      <div className="flex items-center gap-2 text-xs font-medium text-muted-foreground">
        {icon}
        {label}
      </div>
      <p className="mt-1 text-xl font-semibold tabular-nums text-foreground">{value}</p>
    </div>
  );

  return (
    <Modal
      isOpen={isOpen}
      onClose={onClose}
      title="Check marks"
      subtitle={fileName}
      size="lg"
      disableClose={saving}
      footer={
        <>
          <Button variant="outline" onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <span title={errors.length > 0 ? "Fix the errors in the file and check it again" : undefined}>
            <Button
              variant={preview?.replaces_existing ? "danger" : "primary"}
              onClick={onSave}
              disabled={!canSave}
              className="gap-2"
            >
              {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : <Save className="h-4 w-4" />}
              {saving ? "Saving…" : preview?.replaces_existing ? "Replace marks" : "Save marks"}
            </Button>
          </span>
        </>
      }
    >
      {checking ? (
        <div className="flex items-center justify-center gap-2 py-10 text-sm text-muted-foreground">
          <Loader2 className="h-5 w-5 animate-spin text-primary" />
          Checking every row of the file…
        </div>
      ) : error ? (
        <div className="flex items-start justify-between gap-3 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
          <div className="flex items-start gap-2">
            <AlertCircle className="h-5 w-5 shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
          {onDownloadTemplate && (
            <button
              type="button"
              onClick={onDownloadTemplate}
              className="text-xs font-semibold text-primary underline hover:text-primary/80 shrink-0 cursor-pointer"
            >
              Download template
            </button>
          )}
        </div>
      ) : preview ? (
        <div className="space-y-5">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            {stat(<Users className="h-4 w-4 text-primary" />, "Students found", preview.students_found)}
            {stat(<UserPlus className="h-4 w-4 text-primary" />, "New to the class", preview.new_students)}
            {stat(<CheckCircle2 className="h-4 w-4 text-primary" />, "Already in the class", preview.existing_students)}
          </div>
          {preview.sets && Object.keys(preview.sets).length > 1 && (
            <p className="text-sm text-slate-700" aria-label="Students per set">
              {Object.entries(preview.sets)
                .map(([label, count]) => `Set ${label}: ${count} student${count === 1 ? "" : "s"}`)
                .join(" · ")}
              <span className="text-muted-foreground"> — each student is scored with their own set&apos;s COs.</span>
            </p>
          )}

          {preview.replaces_existing && (
            <p className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700">
              Saving replaces this assessment&apos;s current marks and deletes its calculations and reports.
            </p>
          )}

          {errors.length > 0 ? (
            <section className="space-y-2">
              <h4 className="text-sm font-semibold text-red-800">
                {errors.length} error{errors.length === 1 ? "" : "s"} — fix {errors.length === 1 ? "it" : "them"} in
                the file, then check it again
              </h4>
              <IssueList items={errors} tone="error" />
            </section>
          ) : (
            <p className="flex items-center gap-2 text-sm text-emerald-800">
              <CheckCircle2 className="h-4 w-4" />
              No errors. The marks can be saved.
            </p>
          )}

          {warnings.length > 0 && (
            <section className="space-y-2">
              <h4 className="text-sm font-semibold text-amber-800">
                {warnings.length} warning{warnings.length === 1 ? "" : "s"} (do not block saving)
              </h4>
              <IssueList items={warnings} tone="warning" />
            </section>
          )}

          <section className="space-y-2">
            <h4 className="text-sm font-semibold text-foreground">Per question</h4>
            <div className="overflow-auto rounded-xl border border-border/40 bg-white max-h-64">
              <table className="w-full text-sm">
                <thead className="sticky top-0 bg-secondary-bg text-left text-xs font-semibold uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="px-3 py-2">Question</th>
                    <th className="px-3 py-2">CO</th>
                    <th className="px-3 py-2 text-right">Max</th>
                    <th className="px-3 py-2 text-right">Attempted</th>
                    <th className="px-3 py-2 text-right">Absent</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/20">
                  {preview.questions.map((q) => (
                    <tr key={q.label}>
                      <td className="px-3 py-1.5 font-mono">{q.label}</td>
                      <td className="px-3 py-1.5 text-slate-600">{q.co || "—"}</td>
                      <td className="px-3 py-1.5 text-right tabular-nums">{formatMarks(q.max_marks)}</td>
                      <td className="px-3 py-1.5 text-right tabular-nums">{q.attempted}</td>
                      <td className="px-3 py-1.5 text-right tabular-nums">{q.absent}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="text-xs text-muted-foreground">
              {preview.marks_only
                ? "Blank counts as 0 for a present student. AB = absent."
                : "Blank inside a question the student answered counts as 0. A whole optional question left blank is not attempted. AB = absent. Final is worked out by AttainX; the file's Final column is not read."}
              {preview.ignored_rows > 0 &&
                ` ${preview.ignored_rows} row${preview.ignored_rows === 1 ? "" : "s"} without a SAP ID or marks ignored.`}
            </p>
          </section>
        </div>
      ) : null}
    </Modal>
  );
}
