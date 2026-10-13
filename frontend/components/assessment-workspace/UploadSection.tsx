"use client";

import { useEffect, useRef, useState } from "react";
import { Card } from "@/components/shared/Card";
import FileUpload from "@/components/shared/FileUpload";
import { Button } from "@/components/shared/Button";
import { Modal } from "@/components/shared/Modal";
import { Input } from "@/components/shared/Input";
import { ExtractionFailure, ExtractionProgress, JobProgress } from "@/components/shared/ExtractionStatus";
import {
  FileUp,
  FileText,
  CheckCircle2,
  AlertCircle,
  Loader2,
  Clock,
  UploadCloud,
  Users,
  Table,
  Lock,
  RotateCcw,
  BadgeCheck,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { ApiError, isAiUnavailable } from "@/services/apiClient";
import * as questionsApi from "@/services/questions";
import * as assessmentsApi from "@/services/assessments";
import type { AssessmentRead } from "@/services/assessments";
import { VerificationBadge } from "@/components/shared/VerificationBadge";
import * as marksUploadsApi from "@/services/marksUploads";
import type { QuestionRead, QuestionReplaceImpact } from "@/services/questions";
import type { MarksUploadRead, MarksUploadResult, MarksReplaceImpact } from "@/services/marksUploads";
import { QP_JOB_STEPS, getActiveJobForAssessment, qpJobResult } from "@/services/jobs";
import { getJobSnapshot, primeJob, useJob } from "@/hooks/useJob";

const MARKS_VALIDATION_STEPS = [
  "Reading Excel workbook...",
  "Validating student roll numbers...",
  "Matching question columns...",
  "Validating marks bounds...",
  "Saving student marks...",
];

interface UploadSectionProps {
  assessmentId: string;
  assessmentName: string;
  coursePolicyId: string | null;
  savedQuestions: QuestionRead[];
  latestMarksUpload: MarksUploadRead | null;
  marksSummary?: {
    studentCount: number;
    skippedRows: number;
    warnings: string[];
  } | null;
  onQpUploaded: (questions: QuestionRead[], validation?: Record<string, unknown>) => void;
  onQpReplaced: (questions: QuestionRead[], validation?: Record<string, unknown>) => void;
  onMarksUploaded: (result: MarksUploadResult) => void;
  onMarksReplaced: (result: MarksUploadResult) => void;
  hideQp?: boolean;
}

export function UploadSection({
  assessmentId,
  assessmentName,
  coursePolicyId,
  savedQuestions,
  latestMarksUpload,
  marksSummary,
  onQpUploaded,
  onQpReplaced,
  onMarksUploaded,
  onMarksReplaced,
  hideQp = false,
}: UploadSectionProps) {
  // ─── Initial Upload States ───
  const [initialQpFile, setInitialQpFile] = useState<File | null>(null);
  const [initialMarksFile, setInitialMarksFile] = useState<File | null>(null);
  // The upload request itself (quick: it only queues the extraction)
  const [startingQp, setStartingQp] = useState(false);
  const [uploadingMarks, setUploadingMarks] = useState(false);
  const [initialQpError, setInitialQpError] = useState<string | null>(null);
  // The QP failure was "Ollama is not running / model missing" (HTTP 503), not the document
  const [qpAiUnavailable, setQpAiUnavailable] = useState(false);
  const [initialMarksError, setInitialMarksError] = useState<string | null>(null);

  // ─── Replace QP Modal State ───
  const [replaceQpWarningOpen, setReplaceQpWarningOpen] = useState(false);
  const [replaceQpUploadOpen, setReplaceQpUploadOpen] = useState(false);
  const [loadingQpImpact, setLoadingQpImpact] = useState(false);
  const [qpImpact, setQpImpact] = useState<QuestionReplaceImpact | null>(null);
  const [typedQpName, setTypedQpName] = useState("");
  const [newQpFile, setNewQpFile] = useState<File | null>(null);
  const [startingReplaceQp, setStartingReplaceQp] = useState(false);
  const [replaceQpError, setReplaceQpError] = useState<string | null>(null);

  // ─── Question Paper extraction job (first upload or replace) ───
  // Extraction runs in the background; this follows it, also when the job
  // was already running as the page was opened.
  const [qpTracked, setQpTracked] = useState<{ id: string; replace: boolean } | null>(null);
  const qpJob = useJob(qpTracked?.id ?? null);
  // The job finished but the saved questions could not be read back
  const [qpLoadError, setQpLoadError] = useState<string | null>(null);
  const qpJobError =
    qpJob.job?.status === "failed"
      ? qpJob.job.error || "Question Paper extraction failed."
      : qpJob.error ?? qpLoadError;
  // Until the result is on the page: queued, running, or just succeeded
  const qpJobGoing = qpTracked !== null && !qpJobError;
  const uploadingQp = startingQp || (qpJobGoing && !qpTracked.replace);
  const replacingQp = startingReplaceQp || (qpJobGoing && qpTracked.replace);
  const firstQpError =
    initialQpError ?? (qpTracked && !qpTracked.replace && !uploadingQp ? qpJobError : null);
  const replaceError =
    replaceQpError ??
    (qpTracked?.replace && !replacingQp && qpJobError ? `${qpJobError} Nothing was deleted.` : null);

  useEffect(() => {
    if (hideQp || !assessmentId) return;
    let ignore = false;
    getActiveJobForAssessment(assessmentId)
      .then((active) => {
        if (ignore || !active) return;
        primeJob(active);
        setQpTracked({ id: active.id, replace: active.replace });
      })
      .catch(() => {
        // Not reachable right now: the page simply shows no progress
      });
    return () => {
      ignore = true;
    };
  }, [assessmentId, hideQp]);

  // The parent's handlers are new functions on every render
  const qpHandlers = useRef({ onQpUploaded, onQpReplaced });
  useEffect(() => {
    qpHandlers.current = { onQpUploaded, onQpReplaced };
  });

  // The job succeeded: read the saved questions and hand them to the page
  const succeededQpJobId = qpJob.job?.status === "succeeded" ? qpJob.job.id : null;
  const succeededQpJobReplaced = qpTracked?.replace ?? false;
  useEffect(() => {
    if (!succeededQpJobId) return;
    let ignore = false;
    const validation = qpJobResult(getJobSnapshot(succeededQpJobId).job)?.validation;
    questionsApi
      .listQuestionsForAssessment(assessmentId)
      .then((questions) => {
        if (ignore) return;
        setQpTracked(null);
        setInitialQpFile(null);
        setNewQpFile(null);
        setReplaceQpUploadOpen(false);
        if (succeededQpJobReplaced) qpHandlers.current.onQpReplaced(questions, validation);
        else qpHandlers.current.onQpUploaded(questions, validation);
      })
      .catch(() => {
        if (!ignore) {
          setQpLoadError("The questions were extracted, but could not be loaded. Reload the page.");
        }
      });
    return () => {
      ignore = true;
    };
  }, [succeededQpJobId, succeededQpJobReplaced, assessmentId]);

  /** Queues the extraction and starts following its job. */
  const startQpJob = async (file: File, policyId: string, replace: boolean) => {
    setQpLoadError(null);
    try {
      const { job_id } = await questionsApi.uploadQuestions(assessmentId, policyId, file, replace);
      setQpTracked({ id: job_id, replace });
    } catch (err) {
      // Already being extracted (started in another tab): follow that one
      if (err instanceof ApiError && err.status === 409) {
        const active = await getActiveJobForAssessment(assessmentId).catch(() => null);
        if (active) {
          primeJob(active);
          setQpTracked({ id: active.id, replace: active.replace });
          return;
        }
      }
      throw err;
    }
  };

  // ─── Replace Marks Modal State ───
  const [replaceMarksWarningOpen, setReplaceMarksWarningOpen] = useState(false);
  const [replaceMarksUploadOpen, setReplaceMarksUploadOpen] = useState(false);
  const [loadingMarksImpact, setLoadingMarksImpact] = useState(false);
  const [marksImpact, setMarksImpact] = useState<MarksReplaceImpact | null>(null);
  const [newMarksFile, setNewMarksFile] = useState<File | null>(null);
  const [replacingMarks, setReplacingMarks] = useState(false);
  const [replaceMarksError, setReplaceMarksError] = useState<string | null>(null);
  const [marksStepIdx, setMarksStepIdx] = useState(0);
  const [marksElapsedSeconds, setMarksElapsedSeconds] = useState(0);

  // ─── Question Paper verification (Mark as verified / Reopen) ───
  const [qpReview, setQpReview] = useState<Pick<
    AssessmentRead,
    "qp_review_status" | "qp_reviewed_by_name" | "qp_reviewed_at"
  > | null>(null);
  const [qpReviewSaving, setQpReviewSaving] = useState(false);
  const [qpReviewError, setQpReviewError] = useState<string | null>(null);
  const qpVerified = qpReview?.qp_review_status === "APPROVED";
  const hasSavedQuestions = savedQuestions.length > 0;
  // Changes whenever the saved question paper does (upload, replace)
  const savedQpKey = savedQuestions[0]?.id ?? "";

  // A new or replaced question paper starts as "Not verified": read it again
  useEffect(() => {
    if (hideQp || !hasSavedQuestions) return;
    let ignore = false;
    assessmentsApi
      .getAssessment(assessmentId)
      .then((assessment) => {
        if (!ignore) setQpReview(assessment);
      })
      .catch(() => {
        if (!ignore) setQpReview(null);
      });
    return () => {
      ignore = true;
    };
  }, [assessmentId, hideQp, hasSavedQuestions, savedQpKey]);

  const handleToggleQpVerified = async () => {
    setQpReviewSaving(true);
    setQpReviewError(null);
    try {
      const updated = qpVerified
        ? await questionsApi.reopenQuestions(assessmentId)
        : await questionsApi.approveQuestions(assessmentId);
      setQpReview(updated);
    } catch (err) {
      setQpReviewError(
        err instanceof ApiError ? err.message : "Could not update the verification status."
      );
    } finally {
      setQpReviewSaving(false);
    }
  };

  // Timer for the marks validation progress state
  useEffect(() => {
    let interval: NodeJS.Timeout | null = null;
    if (replacingMarks) {
      interval = setInterval(() => {
        setMarksElapsedSeconds((s) => s + 1);
        setMarksStepIdx((prev) => (prev < MARKS_VALIDATION_STEPS.length - 1 ? prev + 1 : prev));
      }, 2000);
    }
    return () => {
      if (interval) clearInterval(interval);
    };
  }, [replacingMarks]);

  // ─── Handle Initial QP Upload ───
  const handleUploadInitialQp = async () => {
    if (!initialQpFile || !coursePolicyId) {
      if (!coursePolicyId) {
        setInitialQpError("No active Course Policy found. Upload a Course Policy first.");
      }
      return;
    }
    setStartingQp(true);
    setInitialQpError(null);
    setQpAiUnavailable(false);
    try {
      // The job is then followed by `qpJob`; its result reaches onQpUploaded
      await startQpJob(initialQpFile, coursePolicyId, false);
    } catch (err) {
      setQpAiUnavailable(isAiUnavailable(err));
      setInitialQpError(err instanceof ApiError ? err.message : "Failed to upload the Question Paper.");
    } finally {
      setStartingQp(false);
    }
  };

  // ─── Handle Initial Marks Upload ───
  const handleUploadInitialMarks = async () => {
    if (!initialMarksFile) return;
    setUploadingMarks(true);
    setInitialMarksError(null);
    try {
      const res = await marksUploadsApi.uploadMarks(assessmentId, initialMarksFile, false);
      setInitialMarksFile(null);
      setUploadingMarks(false);
      onMarksUploaded(res);
    } catch (err) {
      setUploadingMarks(false);
      setInitialMarksError(err instanceof ApiError ? err.message : "Failed to extract Student Marks.");
    }
  };

  // ─── Initiate Replace QP ───
  const handleInitiateReplaceQp = async () => {
    setReplaceQpWarningOpen(true);
    setLoadingQpImpact(true);
    setTypedQpName("");
    setReplaceQpError(null);
    try {
      const impact = await questionsApi.getQuestionReplaceImpact(assessmentId);
      setQpImpact(impact);
    } catch (err) {
      console.error("Failed to get question replace impact:", err);
      setQpImpact({
        questions: savedQuestions.length,
        question_co_mappings: 0,
        marks_uploads: latestMarksUpload ? 1 : 0,
        student_marks: 0,
        calculations: 0,
        reports: 0,
      });
    } finally {
      setLoadingQpImpact(false);
    }
  };

  // Confirm QP Warning -> Open File Picker
  const handleConfirmQpWarning = () => {
    setReplaceQpWarningOpen(false);
    setNewQpFile(null);
    setReplaceQpError(null);
    setQpAiUnavailable(false);
    forgetFailedQpJob();
    setReplaceQpUploadOpen(true);
  };

  // Run QP Replace
  const handleExtractAndReplaceQp = async () => {
    if (!newQpFile || !coursePolicyId) return;
    setStartingReplaceQp(true);
    setReplaceQpError(null);
    setQpAiUnavailable(false);
    try {
      // The job is then followed by `qpJob`; its result reaches onQpReplaced
      await startQpJob(newQpFile, coursePolicyId, true);
    } catch (err) {
      setQpAiUnavailable(isAiUnavailable(err));
      const msg = err instanceof ApiError ? err.message : "Upload failed.";
      setReplaceQpError(`${msg} Nothing was deleted.`);
    } finally {
      setStartingReplaceQp(false);
    }
  };

  // Stops showing a failed job (the next upload starts a new one)
  const forgetFailedQpJob = () => {
    if (!qpJobGoing) setQpTracked(null);
    setQpLoadError(null);
  };

  // ─── Initiate Replace Marks ───
  const handleInitiateReplaceMarks = async () => {
    setReplaceMarksWarningOpen(true);
    setLoadingMarksImpact(true);
    setReplaceMarksError(null);
    try {
      const impact = await marksUploadsApi.getMarksReplaceImpact(assessmentId);
      setMarksImpact(impact);
    } catch (err) {
      console.error("Failed to get marks replace impact:", err);
      setMarksImpact({
        marks_uploads: latestMarksUpload ? 1 : 0,
        student_marks: 0,
        calculations: 0,
        reports: 0,
      });
    } finally {
      setLoadingMarksImpact(false);
    }
  };

  // Confirm Marks Warning -> Open File Picker
  const handleConfirmMarksWarning = () => {
    setReplaceMarksWarningOpen(false);
    setNewMarksFile(null);
    setReplaceMarksError(null);
    setReplaceMarksUploadOpen(true);
  };

  // Run Marks Replace
  const handleValidateAndReplaceMarks = async () => {
    if (!newMarksFile) return;
    setReplacingMarks(true);
    setReplaceMarksError(null);
    setMarksStepIdx(0);
    setMarksElapsedSeconds(0);
    try {
      const res = await marksUploadsApi.uploadMarks(assessmentId, newMarksFile, true);
      setReplacingMarks(false);
      setReplaceMarksUploadOpen(false);
      setNewMarksFile(null);
      onMarksReplaced(res);
    } catch (err) {
      setReplacingMarks(false);
      const msg = err instanceof ApiError ? err.message : "Validation failed.";
      setReplaceMarksError(`${msg} Nothing was deleted.`);
    }
  };

  // Strict order: questions must be saved before marks can be extracted
  const marksLocked = !hideQp && savedQuestions.length === 0;

  const isQpNameMatched =
    typedQpName.trim().toLowerCase() === assessmentName.trim().toLowerCase();

  return (
    <div className="space-y-4 mt-8">
      <div className="flex items-center gap-2 mb-2">
        <FileUp className="h-5 w-5 text-foreground" />
        <h2 className="text-xl font-bold text-foreground font-heading">Upload Files</h2>
      </div>

      <div className={`grid grid-cols-1 ${hideQp ? "" : "lg:grid-cols-2"} gap-6`}>
        {/* ─── Question Paper Card ─── */}
        {!hideQp && (
          <Card className="p-6 transition-all duration-300 hover:shadow-lg border-t-4 border-t-[#1e293b]">
            <div className="flex items-start justify-between gap-4 mb-3">
              <div>
                <h3 className="text-lg font-semibold text-foreground">Question Paper</h3>
                <p className="text-xs text-muted-foreground mt-0.5">
                  Used to extract questions and map them to Course Outcomes.
                </p>
              </div>
              {savedQuestions.length > 0 ? (
                <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-emerald-100 text-emerald-800 shrink-0">
                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-700" />
                  Saved
                </span>
              ) : uploadingQp ? (
                <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-amber-100 text-amber-800 shrink-0">
                  <Loader2 className="h-3.5 w-3.5 text-amber-700 animate-spin motion-reduce:animate-none" />
                  Extracting
                </span>
              ) : initialQpFile ? (
                <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-amber-100 text-amber-800 shrink-0">
                  <Clock className="h-3.5 w-3.5 text-amber-700" />
                  Not extracted yet
                </span>
              ) : null}
            </div>

            {savedQuestions.length === 0 && uploadingQp ? (
              <div className="mt-4">
                <JobProgress
                  icon={<FileText className="h-7 w-7 text-primary absolute" />}
                  title="Extracting Question Paper"
                  job={qpJob.job}
                  fallbackSteps={QP_JOB_STEPS}
                  elapsedSeconds={qpJob.elapsedSeconds}
                />
              </div>
            ) : savedQuestions.length > 0 ? (
              <div className="space-y-4 mt-4">
                <div className="rounded-xl border border-border/60 bg-slate-50/80 p-4 space-y-2 text-sm">
                  <div className="flex items-center gap-2 font-medium text-slate-800">
                    <Table className="h-4 w-4 text-primary" />
                    <span>
                      {savedQuestions.length} question{savedQuestions.length === 1 ? "" : "s"} saved
                    </span>
                  </div>
                  <p className="text-xs text-muted-foreground">
                    Questions and Course Outcome mappings are saved. You can inspect them in the table below.
                  </p>
                  <div className="pt-1">
                    <VerificationBadge
                      verified={qpVerified}
                      name={qpReview?.qp_reviewed_by_name}
                      date={qpReview?.qp_reviewed_at}
                    />
                  </div>
                </div>

                {qpReviewError && (
                  <div className="flex items-center gap-2 rounded-xl bg-red-50 p-3 text-xs text-red-700 border border-red-200">
                    <AlertCircle className="h-4 w-4 shrink-0" />
                    <span>{qpReviewError}</span>
                  </div>
                )}

                {/* A replace is running in the background (also after coming back to this page) */}
                {replacingQp && !replaceQpUploadOpen && (
                  <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-primary/20 bg-primary/5 p-3 text-xs text-foreground">
                    <div className="flex items-center gap-2 min-w-0">
                      <Loader2 className="h-4 w-4 shrink-0 animate-spin motion-reduce:animate-none text-primary" />
                      <span className="truncate">
                        Extracting the new question paper
                        {qpJob.job?.status === "running" && qpJob.job.step ? ` — ${qpJob.job.step}` : "…"}
                      </span>
                    </div>
                    <Button variant="outline" size="sm" onClick={() => setReplaceQpUploadOpen(true)}>
                      View progress
                    </Button>
                  </div>
                )}

                {/* It failed while nobody was watching the dialog */}
                {replaceError && !replaceQpUploadOpen && qpTracked !== null && (
                  <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl bg-red-50 p-3 text-xs text-red-700 border border-red-200">
                    <div className="flex items-start gap-2 min-w-0">
                      <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
                      <span>Replacing the question paper failed: {replaceError}</span>
                    </div>
                    <Button variant="outline" size="sm" onClick={forgetFailedQpJob}>
                      Dismiss
                    </Button>
                  </div>
                )}

                <div className="pt-2 flex flex-wrap items-center gap-3">
                  <Button
                    variant="primary"
                    size="sm"
                    onClick={handleInitiateReplaceQp}
                    disabled={replacingQp}
                    className="gap-2"
                  >
                    <UploadCloud className="h-4 w-4" />
                    Replace
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={handleToggleQpVerified}
                    disabled={qpReviewSaving}
                    className="gap-2"
                  >
                    {qpReviewSaving ? (
                      <Loader2 className="h-4 w-4 animate-spin" />
                    ) : qpVerified ? (
                      <RotateCcw className="h-4 w-4" />
                    ) : (
                      <BadgeCheck className="h-4 w-4" />
                    )}
                    {qpVerified ? "Reopen" : "Mark as verified"}
                  </Button>
                </div>
              </div>
            ) : (
              <div className="space-y-4">
                <FileUpload
                  label=""
                  accept=".pdf"
                  file={initialQpFile}
                  onChange={(file) => {
                    setInitialQpFile(file);
                    setInitialQpError(null);
                    setQpAiUnavailable(false);
                    forgetFailedQpJob();
                  }}
                  theme="slate"
                  title="Click to select or drag & drop the Question Paper here."
                  description="Accepted format: PDF (.pdf) only"
                  statusLabel="Not extracted yet"
                  replaceLabel="Change file"
                />

                {firstQpError && (
                  <div className="flex items-start gap-2 rounded-xl bg-red-50 p-3 text-xs text-red-700 border border-red-200">
                    <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
                    <div className="space-y-1">
                      {qpAiUnavailable && <p className="font-semibold">AI service unavailable</p>}
                      <p>{firstQpError}</p>
                      {qpAiUnavailable ? (
                        <p>Nothing was saved. Fix the above, then press Retry.</p>
                      ) : (
                        !initialQpFile && <p>Nothing was saved. Choose the file again to retry.</p>
                      )}
                    </div>
                  </div>
                )}

                <div className="flex justify-end pt-1">
                  <Button
                    variant="primary"
                    size="sm"
                    disabled={!initialQpFile || uploadingQp}
                    onClick={handleUploadInitialQp}
                    className="gap-2"
                  >
                    {uploadingQp ? (
                      <>
                        <Loader2 className="h-4 w-4 animate-spin" />
                        Extracting questions...
                      </>
                    ) : firstQpError ? (
                      <>
                        <RotateCcw className="h-4 w-4" />
                        Retry
                      </>
                    ) : (
                      <>
                        <FileText className="h-4 w-4" />
                        Extract questions
                      </>
                    )}
                  </Button>
                </div>
              </div>
            )}
          </Card>
        )}

        {/* ─── Student Marks Card ─── */}
        <Card
          aria-disabled={marksLocked}
          className={cn(
            "p-6 transition-all duration-300 border-t-4 border-t-[#1e293b]",
            marksLocked ? "bg-secondary-bg" : "hover:shadow-lg"
          )}
        >
          <div className="flex items-start justify-between gap-4 mb-3">
            <div>
              <h3 className="text-lg font-semibold text-foreground">Student Marks</h3>
              <p className="text-xs text-muted-foreground mt-0.5">
                Used to evaluate student attainment against assessment questions.
              </p>
            </div>
            {marksLocked ? (
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-gray-200 text-gray-600 shrink-0">
                <Lock className="h-3.5 w-3.5" />
                Locked
              </span>
            ) : latestMarksUpload ? (
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-emerald-100 text-emerald-800 shrink-0">
                <CheckCircle2 className="h-3.5 w-3.5 text-emerald-700" />
                Saved
              </span>
            ) : initialMarksFile ? (
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-amber-100 text-amber-800 shrink-0">
                <Clock className="h-3.5 w-3.5 text-amber-700" />
                Not extracted yet
              </span>
            ) : null}
          </div>

          {marksLocked ? (
            <div className="space-y-4 opacity-60">
              <div className="flex flex-col items-center justify-center p-8 text-center rounded-lg border-2 border-dashed border-border/60 bg-white cursor-not-allowed">
                <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-secondary-bg border border-border/40">
                  <Lock className="h-6 w-6 text-gray-500" />
                </div>
                <p className="mb-1 text-sm font-medium text-gray-700">Extract questions first</p>
                <p className="text-xs text-gray-500">
                  Student marks can be added once the questions are saved.
                </p>
              </div>

              <div className="flex justify-end pt-1">
                <Button variant="primary" size="sm" disabled className="gap-2">
                  <FileUp className="h-4 w-4" />
                  Extract marks
                </Button>
              </div>
            </div>
          ) : latestMarksUpload ? (
            <div className="space-y-4 mt-4">
              <div className="rounded-xl border border-border/60 bg-slate-50/80 p-4 space-y-2 text-sm">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2 font-medium text-slate-800">
                    <Users className="h-4 w-4 text-primary" />
                    <span>
                      {latestMarksUpload.student_count} student
                      {latestMarksUpload.student_count === 1 ? "" : "s"} saved
                    </span>
                  </div>
                  <span className="text-xs font-mono text-muted-foreground">
                    Status: {latestMarksUpload.status}
                  </span>
                </div>
                {marksSummary && (marksSummary.skippedRows > 0 || marksSummary.warnings.length > 0) ? (
                  <div className="pt-1 space-y-1 text-xs text-amber-800">
                    {marksSummary.skippedRows > 0 && (
                      <p>• {marksSummary.skippedRows} row(s) skipped without student ID.</p>
                    )}
                    {marksSummary.warnings.length > 0 && (
                      <p>• {marksSummary.warnings.length} validation warning(s) detected.</p>
                    )}
                  </div>
                ) : (
                  <p className="text-xs text-muted-foreground">
                    All student marks rows processed and validated successfully.
                  </p>
                )}
              </div>

              <div className="pt-2">
                <Button
                  variant="primary"
                  size="sm"
                  onClick={handleInitiateReplaceMarks}
                  className="gap-2"
                >
                  <UploadCloud className="h-4 w-4" />
                  Replace
                </Button>
              </div>
            </div>
          ) : (
            <div className="space-y-4">
              <FileUpload
                label=""
                accept=".xlsx"
                file={initialMarksFile}
                onChange={setInitialMarksFile}
                theme="slate"
                title="Click to select or drag & drop Student Marks here."
                description="Accepted format: Excel (.xlsx) only"
                statusLabel="Not extracted yet"
                replaceLabel="Change file"
              />

              {initialMarksError && (
                <div className="flex items-center gap-2 rounded-xl bg-red-50 p-3 text-xs text-red-700 border border-red-200">
                  <AlertCircle className="h-4 w-4 shrink-0" />
                  <span>{initialMarksError}</span>
                </div>
              )}

              <div className="flex justify-end pt-1">
                <Button
                  variant="primary"
                  size="sm"
                  disabled={!initialMarksFile || uploadingMarks}
                  onClick={handleUploadInitialMarks}
                  className="gap-2"
                >
                  {uploadingMarks ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" />
                      Extracting marks...
                    </>
                  ) : (
                    <>
                      <FileUp className="h-4 w-4" />
                      Extract marks
                    </>
                  )}
                </Button>
              </div>
            </div>
          )}
        </Card>
      </div>

      {/* ─── Replace Question Paper: what will be deleted + typed confirmation ─── */}
      <Modal
        isOpen={replaceQpWarningOpen}
        onClose={() => setReplaceQpWarningOpen(false)}
        title="Replace Question Paper"
        subtitle="This cannot be undone"
        size="sm"
        footer={
          <>
            <Button variant="outline" onClick={() => setReplaceQpWarningOpen(false)}>
              Cancel
            </Button>
            <Button
              variant="danger"
              disabled={!isQpNameMatched || loadingQpImpact}
              onClick={handleConfirmQpWarning}
            >
              Continue
            </Button>
          </>
        }
      >
        <p className="text-sm text-gray-600">
          Replacing the question paper deletes all questions and downstream data for this assessment:
        </p>

        <div className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {loadingQpImpact ? (
            <span className="flex items-center gap-2 text-gray-500">
              <Loader2 className="h-4 w-4 animate-spin" />
              Checking what will be deleted...
            </span>
          ) : qpImpact ? (
            <ul className="space-y-1 list-disc list-inside">
              <li>
                <span className="font-semibold">{qpImpact.questions}</span> questions &amp; question-CO mappings
              </li>
              <li>
                <span className="font-semibold">{qpImpact.marks_uploads}</span> marks uploads &amp; {qpImpact.student_marks} student marks
              </li>
              <li>
                <span className="font-semibold">{qpImpact.calculations}</span> attainment calculations
              </li>
              <li>
                <span className="font-semibold">{qpImpact.reports}</span> generated report files &amp; records
              </li>
            </ul>
          ) : null}
        </div>

        <Input
          id="replace-qp-confirm"
          label={`Type "${assessmentName}" to confirm`}
          value={typedQpName}
          onChange={(e) => setTypedQpName(e.target.value)}
          placeholder={assessmentName}
          autoComplete="off"
        />
      </Modal>

      {/* ─── Replace Question Paper: upload & extract ─── */}
      <Modal
        isOpen={replaceQpUploadOpen}
        onClose={() => setReplaceQpUploadOpen(false)}
        title="Replace Question Paper"
        subtitle="The new file is extracted first; old data is deleted only if that succeeds"
        size="md"
        footer={
          replacingQp ? (
            <Button variant="outline" onClick={() => setReplaceQpUploadOpen(false)}>
              Close
            </Button>
          ) : replaceError ? (
            <>
              <Button
                variant="outline"
                onClick={() => {
                  setReplaceQpError(null);
                  setNewQpFile(null);
                  setQpAiUnavailable(false);
                  forgetFailedQpJob();
                }}
              >
                Choose Another File
              </Button>
              {/* After a reload the browser no longer has the file: it must be chosen again */}
              {newQpFile && (
                <Button variant="primary" onClick={handleExtractAndReplaceQp}>
                  <RotateCcw className="h-4 w-4" />
                  Retry
                </Button>
              )}
            </>
          ) : (
            <>
              <Button variant="outline" onClick={() => setReplaceQpUploadOpen(false)}>
                Cancel
              </Button>
              <Button variant="danger" disabled={!newQpFile} onClick={handleExtractAndReplaceQp}>
                <UploadCloud className="h-4 w-4" />
                Extract &amp; Replace
              </Button>
            </>
          )
        }
      >
        {replacingQp ? (
          <JobProgress
            icon={<FileText className="h-7 w-7 text-primary absolute" />}
            title="Extracting New Question Paper"
            job={qpJob.job}
            fallbackSteps={QP_JOB_STEPS}
            elapsedSeconds={qpJob.elapsedSeconds}
          />
        ) : replaceError ? (
          <ExtractionFailure
            title={qpAiUnavailable ? "AI service unavailable" : "Extraction Failed"}
            message={replaceError}
            note="Your existing questions and marks were not modified or deleted."
          />
        ) : (
          <FileUpload
            label="New Question Paper"
            accept=".pdf"
            file={newQpFile}
            onChange={setNewQpFile}
            theme="slate"
            title="Click to select or drag & drop the new Question Paper here."
            description="Accepted format: PDF (.pdf) only"
          />
        )}
      </Modal>

      {/* ─── Replace Marks: what will be deleted ─── */}
      <Modal
        isOpen={replaceMarksWarningOpen}
        onClose={() => setReplaceMarksWarningOpen(false)}
        title="Replace Student Marks"
        subtitle="This cannot be undone"
        size="sm"
        footer={
          <>
            <Button variant="outline" onClick={() => setReplaceMarksWarningOpen(false)}>
              Cancel
            </Button>
            <Button variant="danger" disabled={loadingMarksImpact} onClick={handleConfirmMarksWarning}>
              Continue
            </Button>
          </>
        }
      >
        <p className="text-sm text-gray-600">
          Replacing the marks sheet deletes previous marks uploads, student marks, and calculations
          for this assessment:
        </p>

        <div className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {loadingMarksImpact ? (
            <span className="flex items-center gap-2 text-gray-500">
              <Loader2 className="h-4 w-4 animate-spin" />
              Checking what will be deleted...
            </span>
          ) : marksImpact ? (
            <ul className="space-y-1 list-disc list-inside">
              <li>
                <span className="font-semibold">{marksImpact.marks_uploads}</span> marks uploads &amp; {marksImpact.student_marks} student marks
              </li>
              <li>
                <span className="font-semibold">{marksImpact.calculations}</span> attainment calculations
              </li>
              <li>
                <span className="font-semibold">{marksImpact.reports}</span> generated report files &amp; records
              </li>
            </ul>
          ) : null}
        </div>

        <p className="text-xs text-gray-500">Student records enrolled in the class are not deleted.</p>
      </Modal>

      {/* ─── Replace Marks: upload & validate ─── */}
      <Modal
        isOpen={replaceMarksUploadOpen}
        onClose={() => setReplaceMarksUploadOpen(false)}
        title="Replace Student Marks"
        subtitle="The new sheet is validated first; old marks are deleted only if that succeeds"
        size="md"
        disableClose={replacingMarks}
        footer={
          replacingMarks ? undefined : replaceMarksError ? (
            <>
              <Button
                variant="outline"
                onClick={() => {
                  setReplaceMarksError(null);
                  setNewMarksFile(null);
                }}
              >
                Choose Another File
              </Button>
              <Button variant="primary" onClick={handleValidateAndReplaceMarks} disabled={!newMarksFile}>
                <RotateCcw className="h-4 w-4" />
                Retry
              </Button>
            </>
          ) : (
            <>
              <Button variant="outline" onClick={() => setReplaceMarksUploadOpen(false)}>
                Cancel
              </Button>
              <Button variant="danger" disabled={!newMarksFile} onClick={handleValidateAndReplaceMarks}>
                <UploadCloud className="h-4 w-4" />
                Validate &amp; Replace
              </Button>
            </>
          )
        }
      >
        {replacingMarks ? (
          <ExtractionProgress
            icon={<Users className="h-7 w-7 text-primary absolute" />}
            title="Validating New Marks Sheet"
            notice="Validating student IDs and question columns. Old marks will only be replaced on success."
            steps={MARKS_VALIDATION_STEPS}
            currentStep={marksStepIdx}
            elapsedSeconds={marksElapsedSeconds}
          />
        ) : replaceMarksError ? (
          <ExtractionFailure
            title="Validation Failed"
            message={replaceMarksError}
            note="Your existing marks and calculations were not modified or deleted."
          />
        ) : (
          <FileUpload
            label="New Student Marks sheet"
            accept=".xlsx"
            file={newMarksFile}
            onChange={setNewMarksFile}
            theme="slate"
            title="Click to select or drag & drop the new Marks sheet here."
            description="Accepted format: Excel (.xlsx) only"
          />
        )}
      </Modal>
    </div>
  );
}
