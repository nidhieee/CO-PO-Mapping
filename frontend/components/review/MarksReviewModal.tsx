"use client";

import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  BadgeCheck,
  Check,
  FileWarning,
  Grid3x3,
  ListChecks,
  Loader2,
  Lock,
  LockOpen,
  Rows3,
  Users,
} from "lucide-react";
import { Button } from "@/components/shared/Button";
import { Modal } from "@/components/shared/Modal";
import { VerificationBadge } from "@/components/shared/VerificationBadge";
import { useAuth } from "@/components/providers/AuthProvider";
import { cn } from "@/lib/utils";
import { useUnsavedChangesGuard } from "@/hooks/useUnsavedChangesGuard";
import { ApiError } from "@/services/apiClient";
import * as assessmentsApi from "@/services/assessments";
import type { AssessmentRead } from "@/services/assessments";
import { verifyBlockingErrors, type ValidationIssue, type ValidationReport } from "@/services/coursePolicies";
import * as marksApi from "@/services/marksUploads";
import type { MarksGrid } from "@/services/marksUploads";
import { ReviewSteps, type ReviewStep } from "./ReviewSteps";
import { UnlockConfirmModal, VerifyConfirmModal, useUnlockImpact } from "./ReviewConfirmModals";
import { ValidationPanel } from "./ValidationPanel";
import { MarksGridEditor, type MarksGridEditorHandle } from "./MarksGridEditor";

type StepId = "summary" | "marks";

const STEPS: ReviewStep<StepId>[] = [
  { id: "summary", label: "Summary & checks", icon: ListChecks },
  { id: "marks", label: "Marks", icon: Grid3x3 },
];
const STEP_IDS = STEPS.map((s) => s.id);

/** Every marks check is about the upload as a whole: they all belong to the summary. */
function countIssues(report: ValidationReport | null): Record<StepId, { errors: number; warnings: number }> {
  return {
    summary: { errors: report?.errors.length ?? 0, warnings: report?.warnings.length ?? 0 },
    marks: { errors: 0, warnings: 0 },
  };
}

interface MarksReviewModalProps {
  assessmentId: string;
  assessmentName: string;
  onClose: () => void;
  /** Verified or unlocked: the workspace reloads (badge, Generate, History) */
  onChanged: (assessment: AssessmentRead) => void;
}

/**
 * The marks review (T2.4, DEC-70): a summary with the checks from
 * `GET …/marks/validate`, then the marks as students × questions, and "Mark
 * as verified" on the last step. Until verified the grid is editable (T3.4,
 * DEC-83): pending cell / name edits are saved by "Looks correct" and the
 * checks run again; adding or removing a student saves at once. Verified
 * marks are locked and shown read-only; an admin can unlock them (their
 * results are deleted).
 * Mount it only while open.
 */
export function MarksReviewModal({ assessmentId, assessmentName, onClose, onChanged }: MarksReviewModalProps) {
  const { user } = useAuth();
  const isAdmin = user.role === "ADMIN";

  const [assessment, setAssessment] = useState<AssessmentRead | null>(null);
  const [grid, setGrid] = useState<MarksGrid | null>(null);
  const [report, setReport] = useState<ValidationReport | null>(null);
  const [loadState, setLoadState] = useState<"loading" | "ready" | "error">("loading");
  const [loadError, setLoadError] = useState<string | null>(null);
  const [step, setStep] = useState<StepId>("summary");
  const [confirmed, setConfirmed] = useState<StepId[]>([]);
  const [filter, setFilter] = useState("");
  const editorRef = useRef<MarksGridEditorHandle>(null);
  const [gridDirty, setGridDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [confirmCloseOpen, setConfirmCloseOpen] = useState(false);
  const changed = useRef(false);
  const guard = useUnsavedChangesGuard(gridDirty);

  const [verifying, setVerifying] = useState(false);
  const [verifyErrors, setVerifyErrors] = useState<ValidationIssue[]>([]);
  const [verifyMessage, setVerifyMessage] = useState<string | null>(null);
  const [confirmVerifyOpen, setConfirmVerifyOpen] = useState(false);
  const [confirmUnlockOpen, setConfirmUnlockOpen] = useState(false);
  const unlockImpact = useUnlockImpact();

  const load = useCallback(async () => {
    try {
      const [fresh, marks, checks] = await Promise.all([
        assessmentsApi.getAssessment(assessmentId),
        marksApi.getMarksGrid(assessmentId),
        marksApi.validateMarks(assessmentId),
      ]);
      setAssessment(fresh);
      setGrid(marks);
      setReport(checks);
      setLoadError(null);
      setLoadState("ready");
    } catch (err) {
      setLoadError(err instanceof ApiError ? err.message : "Could not load the marks.");
      setLoadState("error");
    }
  }, [assessmentId]);

  useEffect(() => {
    // Started from a callback, so no loading state is set inside the effect itself
    void Promise.resolve().then(load);
  }, [load]);

  const isVerified = assessment?.marks_review_status === "APPROVED";
  const counts = useMemo(() => countIssues(report), [report]);
  const errorCount = report?.errors.length ?? 0;
  const stepIndex = STEP_IDS.indexOf(step);
  const isLastStep = stepIndex === STEPS.length - 1;
  const allConfirmed = STEP_IDS.every((id) => confirmed.includes(id));

  const goTo = (id: StepId) => {
    setStep(id);
    document.getElementById("marks-review-top")?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  /** Something was saved in the grid: show it, and run the checks again (the step needs confirming again). */
  const handleSaved = useCallback(
    (fresh: MarksGrid) => {
      changed.current = true;
      setGrid(fresh);
      setConfirmed((list) => list.filter((s) => s !== "marks"));
      void marksApi.validateMarks(assessmentId).then(setReport, () => undefined);
    },
    [assessmentId]
  );

  /** "Looks correct (, next)": on the marks step, saves the pending edits first. */
  const confirmStep = async () => {
    if (step === "marks" && gridDirty) {
      setSaving(true);
      try {
        const ok = (await editorRef.current?.savePending()) ?? true;
        setVerifyErrors([]);
        setVerifyMessage(null);
        await load();
        if (!ok) return;
      } finally {
        setSaving(false);
      }
    }
    setConfirmed((list) => (list.includes(step) ? list : [...list, step]));
    if (!isLastStep) goTo(STEP_IDS[stepIndex + 1]);
  };

  const close = () => {
    if (gridDirty) {
      setConfirmCloseOpen(true);
      return;
    }
    if (changed.current && assessment) onChanged(assessment);
    onClose();
  };

  const discardAndClose = () => {
    setConfirmCloseOpen(false);
    if (changed.current && assessment) onChanged(assessment);
    onClose();
  };

  const verify = async () => {
    setVerifying(true);
    setVerifyErrors([]);
    setVerifyMessage(null);
    try {
      const updated = await marksApi.approveMarks(assessmentId);
      setConfirmVerifyOpen(false);
      onChanged(updated);
      onClose();
    } catch (err) {
      setConfirmVerifyOpen(false);
      setVerifyErrors(verifyBlockingErrors(err));
      setVerifyMessage(err instanceof ApiError ? err.message : "Could not mark the marks as verified.");
      await load();
    } finally {
      setVerifying(false);
    }
  };

  const unlock = async () => {
    setVerifying(true);
    setVerifyMessage(null);
    try {
      const updated = await marksApi.unlockMarks(assessmentId);
      setConfirmUnlockOpen(false);
      setConfirmed([]);
      goTo("summary");
      await load();
      onChanged(updated);
    } catch (err) {
      setConfirmUnlockOpen(false);
      setVerifyMessage(err instanceof ApiError ? err.message : "Could not unlock the marks.");
    } finally {
      setVerifying(false);
    }
  };

  const verifyBlockedReason = gridDirty
    ? "Save the open edits first (Looks correct)"
    : !allConfirmed
      ? "Confirm every step first"
      : errorCount > 0
        ? "Fix the errors listed in the summary first"
        : undefined;

  const stat = (icon: ReactNode, label: string, value: number, warn = false) => (
    <div className="flex items-center gap-3 rounded-xl border border-border/40 bg-white px-4 py-3">
      <div
        className={cn(
          "flex h-9 w-9 items-center justify-center rounded-lg",
          warn ? "bg-amber-50 text-amber-700" : "bg-primary/10 text-primary"
        )}
      >
        {icon}
      </div>
      <div>
        <p className="text-lg font-semibold text-foreground leading-tight">{value}</p>
        <p className="text-xs text-muted-foreground">{label}</p>
      </div>
    </div>
  );

  const footer =
    loadState !== "ready" ? (
      <Button variant="outline" onClick={close}>
        Close
      </Button>
    ) : (
      <div className="flex w-full flex-col gap-3">
        {verifyMessage && (
          <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
            <p className="flex items-start gap-2">
              <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
              <span>{verifyErrors.length ? "Fix these before verifying:" : verifyMessage}</span>
            </p>
            {verifyErrors.length > 0 && (
              <ul className="mt-1 ml-6 list-disc space-y-0.5">
                {verifyErrors.map((e, i) => (
                  <li key={`${e.code}-${i}`}>{e.message}</li>
                ))}
              </ul>
            )}
          </div>
        )}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <span className="text-sm text-muted-foreground">
            {isVerified
              ? "Read only · verified and locked"
              : `Step ${stepIndex + 1} of ${STEPS.length} · ${
                  isLastStep
                    ? allConfirmed
                      ? "Every step is confirmed."
                      : gridDirty
                        ? "Unsaved edits: Looks correct saves them."
                        : "Check the marks (click a cell to correct it), then confirm."
                    : "Check the summary, then confirm it."
                }`}
          </span>
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="outline" onClick={() => goTo(STEP_IDS[stepIndex - 1])} disabled={stepIndex === 0} className="bg-white">
              <ArrowLeft className="h-4 w-4" />
              Back
            </Button>
            {isVerified ? (
              <>
                {!isLastStep && (
                  <Button variant="outline" onClick={() => goTo(STEP_IDS[stepIndex + 1])} className="bg-white">
                    Next
                    <ArrowRight className="h-4 w-4" />
                  </Button>
                )}
                {isAdmin && (
                  <Button
                    variant="outline"
                    onClick={() => {
                      unlockImpact.request(() => marksApi.getMarksUnlockImpact(assessmentId));
                      setConfirmUnlockOpen(true);
                    }}
                    disabled={verifying}
                    className="bg-white"
                  >
                    <LockOpen className="h-4 w-4" />
                    Unlock
                  </Button>
                )}
              </>
            ) : (
              <>
                {!(isLastStep && confirmed.includes(step) && !gridDirty) && (
                  <Button
                    variant={isLastStep ? "outline" : "primary"}
                    onClick={() => void confirmStep()}
                    disabled={saving}
                    className={isLastStep ? "bg-white" : undefined}
                  >
                    {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : <Check className="h-4 w-4" />}
                    {isLastStep ? "Looks correct" : "Looks correct, next"}
                    {!isLastStep && <ArrowRight className="h-4 w-4" />}
                  </Button>
                )}
                {isLastStep && (
                  // A disabled button gets no hover, so the tooltip sits on its wrapper
                  <span title={verifyBlockedReason}>
                    <Button
                      variant="primary"
                      onClick={() => setConfirmVerifyOpen(true)}
                      disabled={Boolean(verifyBlockedReason) || verifying}
                    >
                      {verifying ? <Loader2 className="h-4 w-4 animate-spin" /> : <BadgeCheck className="h-4 w-4" />}
                      Mark as verified
                    </Button>
                  </span>
                )}
              </>
            )}
          </div>
        </div>
      </div>
    );

  return (
    <>
      <Modal
        isOpen
        onClose={close}
        title={assessment?.name || assessmentName}
        subtitle="Marks review"
        titleExtra={
          assessment ? (
            <VerificationBadge
              verified={isVerified}
              name={assessment.marks_reviewed_by_name}
              date={assessment.marks_reviewed_at}
            />
          ) : null
        }
        headerBelow={
          loadState === "ready" ? (
            <ReviewSteps steps={STEPS} current={step} confirmed={confirmed} counts={counts} readOnly={isVerified} onSelect={goTo} />
          ) : undefined
        }
        size="full"
        disableClose={verifying || saving}
        footer={footer}
        bodyClassName="bg-page/60"
      >
        <span id="marks-review-top" aria-hidden className="block h-0" />
        {loadError && (
          <div role="alert" className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
            <span>{loadError}</span>
          </div>
        )}
        {loadState === "loading" ? (
          <div className="flex items-center justify-center gap-2 py-16 text-sm text-slate-500">
            <Loader2 className="h-5 w-5 animate-spin" />
            Loading the marks…
          </div>
        ) : loadState === "ready" && grid ? (
          <>
            {isVerified ? (
              <p className="flex items-start gap-2 rounded-xl border border-border/40 bg-white px-4 py-3 text-sm text-slate-600">
                <Lock className="h-4 w-4 shrink-0 mt-0.5 text-slate-500" />
                These marks are verified and locked: they can be read but not replaced, deleted or verified again.
                Only an admin can unlock them.
              </p>
            ) : (
              <ValidationPanel report={report} loading={false} onSelect={() => goTo("summary")} />
            )}

            <section aria-label="Summary" hidden={step !== "summary"} className="space-y-4">
              <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                {stat(<Users className="h-5 w-5" />, "Students", grid.summary.students)}
                {stat(<Rows3 className="h-5 w-5" />, "Questions with marks", grid.summary.questions)}
                {stat(<FileWarning className="h-5 w-5" />, "Rows skipped (no student ID)", grid.summary.skipped_rows, grid.summary.skipped_rows > 0)}
                {stat(<AlertCircle className="h-5 w-5" />, "Import warnings", grid.summary.warnings, grid.summary.warnings > 0)}
              </div>
              <p className="text-sm text-muted-foreground">
                Compare these counts with the marks sheet, then check the marks themselves in the next step.
                {isVerified
                  ? " Verified marks cannot be changed."
                  : " A wrong mark, a missing student or a misspelt name can be corrected there; every change is recorded in the History."}
              </p>
            </section>

            <section aria-label="Marks" hidden={step !== "marks"} className="space-y-3">
              <div className="flex flex-wrap items-end justify-between gap-3">
                <div>
                  <h3 className="text-base font-semibold text-foreground">Marks</h3>
                  <p className="text-sm text-muted-foreground">
                    {grid.summary.students} students × {grid.summary.questions} questions. A dash is a blank cell;
                    it counts as 0 inside a question the student answered (or a compulsory one), and a whole optional
                    question left blank is not attempted. AB is absent. Final is worked out by AttainX (best answers
                    of optional questions).
                    {!isVerified &&
                      " Click a cell to correct it (a number, AB, or clear it); Tab or Enter moves on. Edits are saved with Looks correct."}
                  </p>
                </div>
                <input
                  type="search"
                  value={filter}
                  onChange={(e) => setFilter(e.target.value)}
                  placeholder="Find by SAP ID or name"
                  aria-label="Find a student by SAP ID or name"
                  className="w-56 rounded-lg border border-border/60 bg-white px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-primary/20 focus:border-primary/50"
                />
              </div>
              <MarksGridEditor
                ref={editorRef}
                assessmentId={assessmentId}
                grid={grid}
                readOnly={isVerified}
                filter={filter}
                onDirtyChange={setGridDirty}
                onSaved={handleSaved}
              />
            </section>
          </>
        ) : null}
      </Modal>

      <VerifyConfirmModal
        isOpen={confirmVerifyOpen}
        what="marks sheet"
        busy={verifying}
        onClose={() => setConfirmVerifyOpen(false)}
        onConfirm={() => void verify()}
      />
      <UnlockConfirmModal
        isOpen={confirmUnlockOpen}
        what="marks sheet"
        busy={verifying}
        impact={unlockImpact.impact}
        onClose={() => setConfirmUnlockOpen(false)}
        onConfirm={() => void unlock()}
      />
      <Modal
        isOpen={confirmCloseOpen || guard.pendingHref !== null}
        onClose={() => {
          setConfirmCloseOpen(false);
          guard.stay();
        }}
        title="Close without saving?"
        size="sm"
        footer={
          <>
            <Button
              variant="outline"
              onClick={() => {
                setConfirmCloseOpen(false);
                guard.stay();
              }}
            >
              Keep reviewing
            </Button>
            <Button variant="danger" onClick={guard.pendingHref !== null ? guard.leave : discardAndClose}>
              Discard changes
            </Button>
          </>
        }
      >
        <p className="text-sm text-gray-600">
          Some marks or student details have changes that are not saved yet. &quot;Looks correct&quot; saves them.
        </p>
      </Modal>
    </>
  );
}
