"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AlertCircle, ArrowLeft, ArrowRight, BadgeCheck, Check, Info, ListChecks, Loader2, Lock, LockOpen, Split } from "lucide-react";
import { Button } from "@/components/shared/Button";
import { Modal } from "@/components/shared/Modal";
import { VerificationBadge } from "@/components/shared/VerificationBadge";
import { useAuth } from "@/components/providers/AuthProvider";
import { useUnsavedChangesGuard } from "@/hooks/useUnsavedChangesGuard";
import { ApiError } from "@/services/apiClient";
import * as assessmentsApi from "@/services/assessments";
import type { AssessmentRead } from "@/services/assessments";
import * as cpApi from "@/services/coursePolicies";
import type { OutcomeRead, ValidationIssue, ValidationReport } from "@/services/coursePolicies";
import * as questionsApi from "@/services/questions";
import type {
  QuestionFields,
  QuestionGroupFields,
  QuestionGroupRead,
  QuestionGroupSuggestion,
  QuestionRead,
} from "@/services/questions";
import { QuestionTable, type QuestionTableHandle } from "./QuestionTable";
import { QuestionSetsPanel } from "./QuestionSetsPanel";
import { QuestionGroupsStep, type QuestionGroupsStepHandle } from "./QuestionGroupsStep";
import { ReviewSteps, type ReviewStep } from "./ReviewSteps";
import { UnlockConfirmModal, VerifyConfirmModal, useUnlockImpact } from "./ReviewConfirmModals";
import { ValidationPanel } from "./ValidationPanel";
import { qpIssueStep, type QpStepId } from "./questionPaper";

const STEPS: ReviewStep<QpStepId>[] = [
  { id: "questions", label: "Questions", icon: ListChecks },
  { id: "groups", label: "Optional groups & totals", icon: Split },
];
const STEP_IDS = STEPS.map((s) => s.id);

// ── Review progress, per assessment, in this browser (like the course policy review) ──
interface StoredProgress {
  step: QpStepId;
  confirmed: QpStepId[];
}

const progressKey = (assessmentId: string) => `attainx.qp-review.${assessmentId}`;

function readProgress(assessmentId: string): StoredProgress | null {
  try {
    const raw = window.localStorage.getItem(progressKey(assessmentId));
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<StoredProgress>;
    return {
      step: STEP_IDS.includes(parsed.step as QpStepId) ? (parsed.step as QpStepId) : "questions",
      confirmed: Array.isArray(parsed.confirmed)
        ? parsed.confirmed.filter((id): id is QpStepId => STEP_IDS.includes(id as QpStepId))
        : [],
    };
  } catch {
    return null;
  }
}

function writeProgress(assessmentId: string, progress: StoredProgress): void {
  try {
    window.localStorage.setItem(progressKey(assessmentId), JSON.stringify(progress));
  } catch {
    // Storage unavailable: progress lasts until the modal is closed
  }
}

function countIssues(report: ValidationReport | null) {
  const counts: Record<QpStepId, { errors: number; warnings: number }> = {
    questions: { errors: 0, warnings: 0 },
    groups: { errors: 0, warnings: 0 },
  };
  for (const e of report?.errors ?? []) counts[qpIssueStep(e)].errors += 1;
  for (const w of report?.warnings ?? []) counts[qpIssueStep(w)].warnings += 1;
  return counts;
}

interface QuestionPaperReviewModalProps {
  assessmentId: string;
  assessmentName: string;
  /** The class's course policy: its COs are the ones a question may have */
  coursePolicyId: string | null;
  onClose: () => void;
  /** Something was saved, verified or unlocked: the workspace reloads (badge, table, History) */
  onChanged: (assessment: AssessmentRead | null) => void;
}

/**
 * The question paper review (T2.3): a large modal with two steps — Questions,
 * then Optional groups & totals — the checks from `GET …/questions/validate`,
 * and "Mark as verified" on the last step. A verified paper is locked and
 * shown read-only; an admin can unlock it. Mount it only while open: each
 * opening starts fresh.
 */
export function QuestionPaperReviewModal({
  assessmentId,
  assessmentName,
  coursePolicyId,
  onClose,
  onChanged,
}: QuestionPaperReviewModalProps) {
  const { user } = useAuth();
  const isAdmin = user.role === "ADMIN";

  const [assessment, setAssessment] = useState<AssessmentRead | null>(null);
  const [questions, setQuestions] = useState<QuestionRead[]>([]);
  const [groups, setGroups] = useState<QuestionGroupRead[]>([]);
  const [suggested, setSuggested] = useState<QuestionGroupSuggestion[]>([]);
  const [cos, setCos] = useState<OutcomeRead[]>([]);
  // Set A / B (M2.5): the paper's sets and how they compare
  const [sets, setSets] = useState<questionsApi.QuestionSetsRead | null>(null);
  const [report, setReport] = useState<ValidationReport | null>(null);
  const [loadState, setLoadState] = useState<"loading" | "ready" | "error">("loading");
  const [pageError, setPageError] = useState<string | null>(null);
  const [validating, setValidating] = useState(false);

  // Where this review had got to (kept per assessment in this browser)
  const [step, setStep] = useState<QpStepId>(() => readProgress(assessmentId)?.step ?? "questions");
  const [confirmed, setConfirmed] = useState<QpStepId[]>(() => readProgress(assessmentId)?.confirmed ?? []);
  const [focusId, setFocusId] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const [dirty, setDirty] = useState<Record<QpStepId, boolean>>({ questions: false, groups: false });
  const setQuestionsDirty = useCallback((v: boolean) => setDirty((d) => (d.questions === v ? d : { ...d, questions: v })), []);
  const setGroupsDirty = useCallback((v: boolean) => setDirty((d) => (d.groups === v ? d : { ...d, groups: v })), []);
  const hasUnsaved = dirty.questions || dirty.groups;
  const guard = useUnsavedChangesGuard(hasUnsaved);

  const [verifying, setVerifying] = useState(false);
  const [verifyErrors, setVerifyErrors] = useState<ValidationIssue[]>([]);
  const [verifyMessage, setVerifyMessage] = useState<string | null>(null);
  const [confirmVerifyOpen, setConfirmVerifyOpen] = useState(false);
  const [confirmUnlockOpen, setConfirmUnlockOpen] = useState(false);
  const unlockImpact = useUnlockImpact();
  const [confirmCloseOpen, setConfirmCloseOpen] = useState(false);

  const tableRef = useRef<QuestionTableHandle>(null);
  const groupsRef = useRef<QuestionGroupsStepHandle>(null);
  // Anything saved while open: the workspace reloads when the modal closes
  const changed = useRef(false);

  /** Reloads the paper and its checks; returns the new checks (null if it failed). */
  const refresh = useCallback(async (): Promise<ValidationReport | null> => {
    setValidating(true);
    try {
      const [fresh, list, groupList, checks, suggestions, setList] = await Promise.all([
        assessmentsApi.getAssessment(assessmentId),
        questionsApi.listQuestionsForAssessment(assessmentId),
        questionsApi.listQuestionGroups(assessmentId),
        questionsApi.validateQuestions(assessmentId),
        // Only a hint: the review works without it
        questionsApi.listQuestionGroupSuggestions(assessmentId).catch(() => []),
        // The comparison is read-only: the review works without it too
        questionsApi.getQuestionSets(assessmentId).catch(() => null),
      ]);
      setSets(setList);
      setAssessment(fresh);
      setQuestions(list);
      setGroups(groupList);
      setSuggested(suggestions);
      setReport(checks);
      setPageError(null);
      return checks;
    } catch (err) {
      setPageError(err instanceof ApiError ? err.message : "Could not reload the question paper.");
      return null;
    } finally {
      setValidating(false);
    }
  }, [assessmentId]);

  useEffect(() => {
    let ignore = false;
    const policy = coursePolicyId ? cpApi.getCoursePolicy(coursePolicyId) : Promise.resolve(null);
    // Started from a callback, so the first loading state is not set inside the effect itself
    Promise.resolve()
      .then(() => Promise.all([refresh(), policy]))
      .then(([checks, cp]) => {
        if (ignore) return;
        setCos(cp?.course_outcomes ?? []);
        setLoadState(checks ? "ready" : "error");
      })
      .catch((err) => {
        if (ignore) return;
        setPageError(err instanceof ApiError ? err.message : "Could not load the course policy's COs.");
        setLoadState("error");
      });
    return () => {
      ignore = true;
    };
  }, [assessmentId, coursePolicyId, refresh]);

  useEffect(() => {
    if (loadState === "ready") writeProgress(assessmentId, { step, confirmed });
  }, [assessmentId, loadState, step, confirmed]);

  const isVerified = assessment?.qp_review_status === "APPROVED";
  const counts = useMemo(() => countIssues(report), [report]);
  const errorCount = report?.errors.length ?? 0;
  const stepIndex = STEP_IDS.indexOf(step);
  const isLastStep = stepIndex === STEPS.length - 1;
  const allConfirmed = STEP_IDS.every((id) => confirmed.includes(id));

  const goTo = (id: QpStepId) => {
    setStep(id);
    setFocusId(null);
    document.getElementById("qp-review-top")?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  const selectIssue = (issue: ValidationIssue) => {
    setStep(qpIssueStep(issue));
    setFocusId(issue.ref?.id ?? null);
  };

  /** One immediate save (delete, move): un-confirms its step and reloads. */
  const savedNow = async (stepId: QpStepId, work: () => Promise<unknown>) => {
    await work();
    changed.current = true;
    setConfirmed((list) => list.filter((s) => s !== stepId));
    setVerifyErrors([]);
    setVerifyMessage(null);
    await refresh();
  };

  // ── Saves passed to the steps ──
  const saveQuestion = useCallback(
    async (id: string | null, fields: QuestionFields, coIds: string[] | null) => {
      let questionId = id;
      if (questionId === null) {
        const created = await questionsApi.createQuestion(
          assessmentId,
          fields as QuestionFields & { question_no: string; max_marks: number }
        );
        questionId = created.id;
      } else if (Object.keys(fields).length > 0) {
        await questionsApi.updateQuestion(assessmentId, questionId, fields);
      }
      if (coIds !== null && (id !== null || coIds.length > 0)) {
        await questionsApi.setQuestionCoTags(assessmentId, questionId, coIds);
      }
      changed.current = true;
    },
    [assessmentId]
  );

  const saveGroup = useCallback(
    async (id: string | null, fields: QuestionGroupFields) => {
      if (id === null) {
        await questionsApi.createQuestionGroup(assessmentId, fields as Required<QuestionGroupFields>);
      } else {
        await questionsApi.updateQuestionGroup(assessmentId, id, fields);
      }
      changed.current = true;
    },
    [assessmentId]
  );

  /** "Looks correct (, next)": saves the step's pending edits; moves on only if the step is then free of errors. */
  const confirmStep = async () => {
    setSaving(true);
    try {
      const handle = step === "questions" ? tableRef.current : groupsRef.current;
      const hadEdits = dirty[step];
      const ok = (await handle?.savePending()) ?? true;
      const checks = hadEdits || !ok ? await refresh() : report;
      if (hadEdits) {
        setVerifyErrors([]);
        setVerifyMessage(null);
      }
      if (!ok) return;
      if (countIssues(checks)[step].errors > 0) {
        setConfirmed((list) => list.filter((s) => s !== step));
        return;
      }
      setConfirmed((list) => (list.includes(step) ? list : [...list, step]));
      if (!isLastStep) goTo(STEP_IDS[stepIndex + 1]);
    } finally {
      setSaving(false);
    }
  };

  const verify = async () => {
    setVerifying(true);
    setVerifyErrors([]);
    setVerifyMessage(null);
    try {
      const updated = await questionsApi.approveQuestions(assessmentId);
      setConfirmVerifyOpen(false);
      onChanged(updated);
      onClose();
    } catch (err) {
      setConfirmVerifyOpen(false);
      setVerifyErrors(cpApi.verifyBlockingErrors(err));
      setVerifyMessage(err instanceof ApiError ? err.message : "Could not mark the question paper as verified.");
      await refresh();
    } finally {
      setVerifying(false);
    }
  };

  const unlock = async () => {
    setVerifying(true);
    setVerifyMessage(null);
    try {
      const updated = await questionsApi.unlockQuestions(assessmentId);
      setConfirmUnlockOpen(false);
      // A fresh review: every step is confirmed again
      setConfirmed([]);
      goTo("questions");
      await refresh();
      onChanged(updated);
    } catch (err) {
      setConfirmUnlockOpen(false);
      setVerifyMessage(err instanceof ApiError ? err.message : "Could not unlock the question paper.");
    } finally {
      setVerifying(false);
    }
  };

  const close = () => {
    if (hasUnsaved) {
      setConfirmCloseOpen(true);
      return;
    }
    if (changed.current) onChanged(null);
    onClose();
  };

  const discardAndClose = () => {
    setConfirmCloseOpen(false);
    if (changed.current) onChanged(null);
    onClose();
  };

  const stepErrors = counts[step].errors;
  const nextBlockedReason = stepErrors && !dirty[step] ? "Fix this step's errors first" : undefined;
  const verifyBlockedReason = !allConfirmed
    ? "Confirm every step first"
    : errorCount > 0
      ? "Fix the errors listed above first"
      : hasUnsaved
        ? "Save the open edits first"
        : undefined;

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
                  <li key={`${e.code}-${e.ref?.id ?? i}`}>
                    <button type="button" className="text-left underline-offset-2 hover:underline cursor-pointer" onClick={() => selectIssue(e)}>
                      {e.message}
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
        <div className="flex flex-wrap items-center justify-between gap-3">
          {isVerified ? (
            <span className="text-sm text-muted-foreground">Read only · verified and locked</span>
          ) : (
            <span className="text-sm text-muted-foreground">
              Step {stepIndex + 1} of {STEPS.length}
              {" · "}
              {stepErrors > 0
                ? dirty[step]
                  ? "Save your changes to check this step again."
                  : `Fix ${stepErrors} error${stepErrors === 1 ? "" : "s"} in this step to continue.`
                : isLastStep
                  ? allConfirmed
                    ? "Every step is confirmed."
                    : `${STEPS.length - confirmed.length} step${STEPS.length - confirmed.length === 1 ? "" : "s"} still to confirm.`
                  : "Check this step, then confirm it."}
            </span>
          )}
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
                      unlockImpact.request(() => questionsApi.getQuestionsUnlockImpact(assessmentId));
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
                {!(isLastStep && confirmed.includes(step) && !dirty[step]) && (
                  // A disabled button gets no hover, so the tooltip sits on its wrapper
                  <span title={nextBlockedReason}>
                    <Button
                      variant={isLastStep ? "outline" : "primary"}
                      onClick={() => void confirmStep()}
                      disabled={Boolean(nextBlockedReason) || validating || saving}
                      className={isLastStep ? "bg-white" : undefined}
                    >
                      {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : <Check className="h-4 w-4" />}
                      {isLastStep ? "Looks correct" : "Looks correct, next"}
                      {!isLastStep && <ArrowRight className="h-4 w-4" />}
                    </Button>
                  </span>
                )}
                {isLastStep && (
                  <span title={verifyBlockedReason}>
                    <Button
                      variant="primary"
                      onClick={() => setConfirmVerifyOpen(true)}
                      disabled={Boolean(verifyBlockedReason) || verifying || validating || saving}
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
        subtitle="Question paper review"
        titleExtra={
          assessment ? (
            <VerificationBadge verified={isVerified} name={assessment.qp_reviewed_by_name} date={assessment.qp_reviewed_at} />
          ) : null
        }
        headerBelow={
          loadState === "ready" ? (
            <ReviewSteps steps={STEPS} current={step} confirmed={confirmed} counts={counts} readOnly={isVerified} onSelect={goTo} />
          ) : undefined
        }
        size="full"
        disableClose={verifying}
        footer={footer}
        bodyClassName="bg-page/60"
      >
        <span id="qp-review-top" aria-hidden className="block h-0" />
        {pageError && (
          <div role="alert" className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
            <span>{pageError}</span>
          </div>
        )}

        {loadState === "loading" ? (
          <div className="flex items-center justify-center gap-2 py-16 text-sm text-slate-500">
            <Loader2 className="h-5 w-5 animate-spin" />
            Loading the question paper…
          </div>
        ) : loadState === "ready" ? (
          <>
            {isVerified ? (
              <p className="flex items-start gap-2 rounded-xl border border-border/40 bg-white px-4 py-3 text-sm text-slate-600">
                <Lock className="h-4 w-4 shrink-0 mt-0.5 text-slate-500" />
                This question paper is verified and locked: it can be read but not edited, replaced or verified
                again. Only an admin can unlock it.
              </p>
            ) : (
              <ValidationPanel report={report} loading={validating} onSelect={selectIssue} />
            )}

            {/* Both steps stay mounted, so pending edits survive moving between them */}
            <section aria-label="Questions" hidden={step !== "questions"}>
              {(assessment?.type || "").trim().toLowerCase() === "quiz" && (
                <div role="status" className="mb-4 flex items-start gap-2 rounded-xl border border-primary/20 bg-primary/5 px-4 py-3 text-sm text-primary">
                  <Info className="h-4 w-4 shrink-0 mt-0.5" />
                  <span>Map each question to its CO(s) — quiz papers usually don&apos;t print them.</span>
                </div>
              )}
              {sets && sets.sets.length > 1 && (
                <QuestionSetsPanel
                  data={sets}
                  cos={cos}
                  readOnly={isVerified}
                  onRemove={(label) => savedNow("questions", () => questionsApi.deleteQuestionSet(assessmentId, label))}
                  onSetTags={(label, questionNo, codes) =>
                    savedNow("questions", () => questionsApi.setQuestionSetCoTags(assessmentId, label, questionNo, codes))
                  }
                />
              )}
              <QuestionTable
                ref={tableRef}
                questions={questions}
                cos={cos}
                readOnly={isVerified}
                focusId={step === "questions" ? focusId : null}
                onDirtyChange={setQuestionsDirty}
                onSaveRow={saveQuestion}
                onSaveCoTags={(id, coIds) =>
                  savedNow("questions", () => questionsApi.setQuestionCoTags(assessmentId, id, coIds))
                }
                onDelete={(id) => savedNow("questions", () => questionsApi.deleteQuestion(assessmentId, id))}
                onMove={(id, direction) => savedNow("questions", () => questionsApi.moveQuestion(assessmentId, id, direction))}
              />
            </section>
            <section aria-label="Optional groups and totals" hidden={step !== "groups"}>
              <QuestionGroupsStep
                ref={groupsRef}
                questions={questions}
                groups={groups}
                suggested={suggested}
                totalMarks={assessment?.total_marks ?? null}
                readOnly={isVerified}
                focusId={step === "groups" ? focusId : null}
                onDirtyChange={setGroupsDirty}
                onSave={saveGroup}
                onDelete={(id) => savedNow("groups", () => questionsApi.deleteQuestionGroup(assessmentId, id))}
              />
            </section>
          </>
        ) : null}
      </Modal>

      <VerifyConfirmModal
        isOpen={confirmVerifyOpen}
        what="question paper"
        busy={verifying}
        onClose={() => setConfirmVerifyOpen(false)}
        onConfirm={() => void verify()}
      />

      <UnlockConfirmModal
        isOpen={confirmUnlockOpen}
        what="question paper"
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
          Some questions or groups have changes that are not saved yet. &quot;Looks correct&quot; saves them.
        </p>
      </Modal>
    </>
  );
}
