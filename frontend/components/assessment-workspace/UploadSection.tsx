"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { Card } from "@/components/shared/Card";
import FileUpload from "@/components/shared/FileUpload";
import { Button } from "@/components/shared/Button";
import { Modal } from "@/components/shared/Modal";
import { Input } from "@/components/shared/Input";
import { ExtractionFailure, JobProgress } from "@/components/shared/ExtractionStatus";
import {
  FileUp,
  FileDown,
  FileText,
  SearchCheck,
  CheckCircle2,
  AlertCircle,
  Loader2,
  Clock,
  UploadCloud,
  Users,
  Table,
  Lock,
  RotateCcw,
  ClipboardCheck,
  PencilLine,
  X,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { ApiError, isAiUnavailable } from "@/services/apiClient";
import * as questionsApi from "@/services/questions";
import type { AssessmentRead } from "@/services/assessments";
import { VerificationBadge, verificationDetails } from "@/components/shared/VerificationBadge";
import { QuestionPaperReviewModal } from "@/components/review/QuestionPaperReviewModal";
import { MarksReviewModal } from "@/components/review/MarksReviewModal";
import { VerificationChecklist } from "@/components/assessment-workspace/VerificationChecklist";
import { MarksPreviewModal } from "@/components/assessment-workspace/MarksPreviewModal";
import * as marksUploadsApi from "@/services/marksUploads";
import type { QuestionRead, QuestionReplaceImpact } from "@/services/questions";
import type {
  MarksIssue,
  MarksPreview,
  MarksUploadRead,
  MarksUploadResult,
  MarksReplaceImpact,
} from "@/services/marksUploads";
import { QP_JOB_STEPS, dismissJob, getActiveJobForAssessment, qpJobResult } from "@/services/jobs";
import { getJobSnapshot, primeJob, useJob } from "@/hooks/useJob";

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
  /** Sign-off of this assessment's question paper and marks (the page reads it; T2.4) */
  review: AssessmentRead | null;
  /** The class's course policy is verified: the gate for the QP (and for a marks-only assessment's marks) */
  cpVerified: boolean;
  /** Who verified the course policy and when, for the checklist */
  cpDetail?: string;
  /** The course policy review page */
  cpReviewHref: string;
  /** A review saved, verified or unlocked something: reload the statuses, questions and History */
  onReviewChanged: (assessment: AssessmentRead | null) => void;
  hideQp?: boolean;
}

/** The verification part of the props, which the workspace page owns and the templates pass on (T2.4). */
export type UploadWorkflowProps = Pick<
  UploadSectionProps,
  "review" | "cpVerified" | "cpDetail" | "cpReviewHref" | "onReviewChanged"
>;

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
  review,
  cpVerified,
  cpDetail,
  cpReviewHref,
  onReviewChanged,
  hideQp = false,
}: UploadSectionProps) {
  // ─── Initial Upload States ───
  const [initialQpFile, setInitialQpFile] = useState<File | null>(null);
  const [initialMarksFile, setInitialMarksFile] = useState<File | null>(null);
  // The upload request itself (quick: it only queues the extraction)
  const [startingQp, setStartingQp] = useState(false);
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

  // ─── Marks template (T3.2) and the dry-run check before saving (T3.3) ───
  const [downloadingTemplate, setDownloadingTemplate] = useState(false);
  const [templateError, setTemplateError] = useState<string | null>(null);
  const [check, setCheck] = useState<{
    file: File;
    replace: boolean;
    preview: MarksPreview | null;
    checking: boolean;
    saving: boolean;
    error: string | null;
    saveErrors: MarksIssue[] | null;
  } | null>(null);

  // ─── Verification: the QP review (T2.3) and marks review (T2.4) modals ───
  const [reviewOpen, setReviewOpen] = useState(false);
  const [marksReviewOpen, setMarksReviewOpen] = useState(false);
  const qpReview = review;
  const qpVerified = review?.qp_review_status === "APPROVED";
  // Entered by hand (T2.5): a question set, possibly still empty
  const qpManual = Boolean(review?.qp_manual_started_at);
  const hasQuestionSet = savedQuestions.length > 0 || qpManual;
  const marksVerified = review?.marks_review_status === "APPROVED";
  const handleQpReviewChanged = (assessment: AssessmentRead | null) => onReviewChanged(assessment);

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

  // ─── Marks template download ───
  const handleDownloadTemplate = async () => {
    setDownloadingTemplate(true);
    setTemplateError(null);
    try {
      await marksUploadsApi.downloadMarksTemplate(assessmentId);
    } catch (err) {
      setTemplateError(err instanceof ApiError ? err.message : "Could not download the template.");
    } finally {
      setDownloadingTemplate(false);
    }
  };

  // ─── Check a filled-in template (dry run), then save from the preview ───
  const runMarksCheck = async (file: File, replace: boolean) => {
    setInitialMarksError(null);
    setCheck({ file, replace, preview: null, checking: true, saving: false, error: null, saveErrors: null });
    try {
      const preview = await marksUploadsApi.checkMarks(assessmentId, file);
      setCheck((c) => (c && c.file === file ? { ...c, preview, checking: false } : c));
    } catch (err) {
      const message = err instanceof ApiError ? err.message : "Could not check the file.";
      setCheck((c) => (c && c.file === file ? { ...c, error: message, checking: false } : c));
    }
  };

  const handleSaveCheckedMarks = async () => {
    if (!check) return;
    const { file, replace } = check;
    setCheck({ ...check, saving: true, saveErrors: null });
    try {
      const res = await marksUploadsApi.uploadMarks(assessmentId, file, replace);
      setCheck(null);
      if (replace) {
        setNewMarksFile(null);
        onMarksReplaced(res);
      } else {
        setInitialMarksFile(null);
        onMarksUploaded(res);
      }
    } catch (err) {
      const details = err instanceof ApiError ? (err.details as { errors?: MarksIssue[] } | undefined) : undefined;
      if (details?.errors?.length) {
        setCheck((c) => (c ? { ...c, saving: false, saveErrors: details.errors ?? null } : c));
      } else {
        const message = err instanceof ApiError ? err.message : "Could not save the marks.";
        setCheck((c) => (c ? { ...c, saving: false, error: `${message} Nothing was saved.` } : c));
      }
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

  /** "Dismiss": the failure is not shown again, here or after a reload (T2.5). */
  const dismissFailedQpJob = async () => {
    const id = qpTracked?.id;
    if (id && !qpJobGoing) {
      await dismissJob(id).catch(() => {
        // Not reachable: hidden here, shown again after a reload
      });
    }
    setInitialQpError(null);
    setQpAiUnavailable(false);
    forgetFailedQpJob();
  };

  // ─── Manual question paper (T2.5, DEC-73) ───
  const [startingManualQp, setStartingManualQp] = useState(false);
  const [manualQpError, setManualQpError] = useState<string | null>(null);
  /** "Enter questions manually": an empty question set, filled in the review modal. */
  const handleEnterQuestionsManually = async () => {
    setStartingManualQp(true);
    setManualQpError(null);
    try {
      const updated = await questionsApi.startManualQuestionPaper(assessmentId);
      setInitialQpFile(null);
      setInitialQpError(null);
      forgetFailedQpJob();
      onReviewChanged(updated);
      setReviewOpen(true);
    } catch (err) {
      setManualQpError(err instanceof ApiError ? err.message : "Could not start the question paper.");
    } finally {
      setStartingManualQp(false);
    }
  };

  // ─── Initiate Replace Marks ───
  const handleInitiateReplaceMarks = async () => {
    setReplaceMarksWarningOpen(true);
    setLoadingMarksImpact(true);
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
    setReplaceMarksUploadOpen(true);
  };

  // Check the new file; the preview's "Replace marks" saves it (old marks are deleted only then)
  const handleCheckReplacementMarks = () => {
    if (!newMarksFile) return;
    setReplaceMarksUploadOpen(false);
    void runMarksCheck(newMarksFile, true);
  };

  // "Download template" above the upload box: marks come in only through it (T3.2, DEC-82)
  const templateDownload = (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border/60 bg-slate-50/80 p-3">
      <p className="text-xs text-muted-foreground">
        Download the template, fill in SAP ID, roll no, name and marks, then upload it here.
      </p>
      <Button
        variant="outline"
        size="sm"
        className="gap-1.5 bg-white"
        onClick={handleDownloadTemplate}
        disabled={downloadingTemplate}
      >
        {downloadingTemplate ? <Loader2 className="h-4 w-4 animate-spin" /> : <FileDown className="h-4 w-4" />}
        Download template
      </Button>
      {templateError && (
        <p className="basis-full flex items-center gap-1.5 text-xs text-red-700">
          <AlertCircle className="h-3.5 w-3.5 shrink-0" />
          {templateError}
        </p>
      )}
    </div>
  );

  // Strict order (T2.4, DEC-69): course policy -> question paper (extracted, verified) -> marks.
  // A marks-only assessment needs only the course policy verified.
  const marksLockReason: "cp" | "questions" | "qp" | null = hideQp
    ? cpVerified
      ? null
      : "cp"
    : savedQuestions.length === 0
      ? "questions"
      : !qpVerified
        ? "qp"
        : null;
  // Marks already saved stay visible; only a new upload waits
  const marksLocked = marksLockReason !== null && !latestMarksUpload;

  const cpLink = (label: string) => (
    <Link
      href={cpReviewHref}
      className="inline-flex items-center gap-1.5 rounded-lg border border-border/60 bg-white px-3 py-1.5 text-sm font-medium text-foreground hover:bg-secondary-bg"
    >
      <ClipboardCheck className="h-4 w-4" />
      {label}
    </Link>
  );

  const checklist = [
    {
      key: "cp",
      label: "Course policy",
      verified: cpVerified,
      detail: cpDetail,
      action: cpLink(cpVerified ? "Open" : "Review"),
    },
    ...(hideQp
      ? []
      : [
          {
            key: "qp",
            label: "Question paper",
            verified: qpVerified,
            detail: verificationDetails(review?.qp_reviewed_by_name, review?.qp_reviewed_at),
            action: (
              <Button
                variant="outline"
                size="sm"
                className="gap-1.5 bg-white"
                onClick={() => setReviewOpen(true)}
                disabled={!hasQuestionSet}
                title={!hasQuestionSet ? "Extract or enter the questions first" : undefined}
              >
                <ClipboardCheck className="h-4 w-4" />
                {qpVerified ? "Open" : "Review"}
              </Button>
            ),
          },
        ]),
    {
      key: "marks",
      label: "Marks",
      verified: marksVerified,
      detail: verificationDetails(review?.marks_reviewed_by_name, review?.marks_reviewed_at),
      action: (
        <Button
          variant="outline"
          size="sm"
          className="gap-1.5 bg-white"
          onClick={() => setMarksReviewOpen(true)}
          disabled={!latestMarksUpload}
          title={!latestMarksUpload ? "Extract the marks first" : undefined}
        >
          <ClipboardCheck className="h-4 w-4" />
          {marksVerified ? "Open" : "Review"}
        </Button>
      ),
    },
  ];

  const isQpNameMatched =
    typedQpName.trim().toLowerCase() === assessmentName.trim().toLowerCase();

  return (
    <div className="space-y-4 mt-8">
      <div className="flex items-center gap-2 mb-2">
        <FileUp className="h-5 w-5 text-foreground" />
        <h2 className="text-xl font-bold text-foreground font-heading">Upload Files</h2>
      </div>

      <VerificationChecklist items={checklist} />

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
              {hasQuestionSet ? (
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

            {!hasQuestionSet && uploadingQp ? (
              <div className="mt-4">
                <JobProgress
                  icon={<FileText className="h-7 w-7 text-primary absolute" />}
                  title="Extracting Question Paper"
                  job={qpJob.job}
                  fallbackSteps={QP_JOB_STEPS}
                  elapsedSeconds={qpJob.elapsedSeconds}
                />
              </div>
            ) : hasQuestionSet ? (
              <div className="space-y-4 mt-4">
                <div className="rounded-xl border border-border/60 bg-slate-50/80 p-4 space-y-2 text-sm">
                  <div className="flex items-center gap-2 font-medium text-slate-800">
                    <Table className="h-4 w-4 text-primary" />
                    <span>
                      {savedQuestions.length} question{savedQuestions.length === 1 ? "" : "s"} saved
                    </span>
                  </div>
                  <p className="text-xs text-muted-foreground">
                    {savedQuestions.length === 0
                      ? "Entered by hand: add the questions, their marks and COs in Review question paper."
                      : qpManual
                        ? "Entered by hand. You can inspect the questions in the table below."
                        : "Questions and Course Outcome mappings are saved. You can inspect them in the table below."}
                  </p>
                  {!qpVerified && (
                    <div className="pt-1">
                      <VerificationBadge verified={false} />
                    </div>
                  )}
                </div>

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
                    <div className="flex flex-wrap items-center gap-2">
                      <Button variant="outline" size="sm" onClick={() => void handleInitiateReplaceQp()} className="bg-white">
                        <UploadCloud className="h-4 w-4" />
                        Upload again
                      </Button>
                      <Button variant="ghost" size="sm" onClick={() => void dismissFailedQpJob()}>
                        <X className="h-4 w-4" />
                        Dismiss
                      </Button>
                    </div>
                  </div>
                )}

                <div className="pt-2 flex flex-wrap items-center gap-3">
                  {qpVerified ? (
                    // Verified and locked: the badge opens the review read-only; no Replace
                    <button
                      type="button"
                      onClick={() => setReviewOpen(true)}
                      title="Open the verified question paper"
                      className="rounded-full cursor-pointer transition-opacity hover:opacity-80 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
                    >
                      <VerificationBadge
                        verified
                        name={qpReview?.qp_reviewed_by_name}
                        date={qpReview?.qp_reviewed_at}
                      />
                    </button>
                  ) : (
                    <>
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
                        onClick={() => setReviewOpen(true)}
                        disabled={replacingQp}
                        className="gap-2"
                      >
                        <ClipboardCheck className="h-4 w-4" />
                        Review question paper
                      </Button>
                    </>
                  )}
                </div>
              </div>
            ) : !cpVerified ? (
              <div className="space-y-4">
                <div className="flex flex-col items-center justify-center p-8 text-center rounded-lg border-2 border-dashed border-border/60 bg-secondary-bg">
                  <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-white border border-border/40">
                    <Lock className="h-6 w-6 text-gray-500" />
                  </div>
                  <p className="mb-1 text-sm font-medium text-gray-700">Verify the course policy first</p>
                  <p className="mb-4 text-xs text-gray-500">
                    Questions are tagged with the course policy&apos;s COs, so it has to be verified before a question
                    paper is extracted.
                  </p>
                  {cpLink("Review course policy")}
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
                    <div className="space-y-2 min-w-0 flex-1">
                      {qpAiUnavailable && <p className="font-semibold">AI service unavailable</p>}
                      <p>{firstQpError}</p>
                      {qpAiUnavailable ? (
                        <p>Nothing was saved. Fix the above, then press Retry.</p>
                      ) : (
                        !initialQpFile && <p>Nothing was saved. Choose the file again to upload it again, or enter the questions by hand.</p>
                      )}
                      {/* Shown until dismissed, also after a reload or in another browser (T2.5) */}
                      {!qpAiUnavailable && qpTracked !== null && (
                        <div className="flex flex-wrap items-center gap-2 pt-1">
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() => void handleEnterQuestionsManually()}
                            disabled={startingManualQp}
                            className="bg-white"
                          >
                            {startingManualQp ? <Loader2 className="h-4 w-4 animate-spin" /> : <PencilLine className="h-4 w-4" />}
                            Enter questions manually
                          </Button>
                          <Button variant="ghost" size="sm" onClick={() => void dismissFailedQpJob()}>
                            <X className="h-4 w-4" />
                            Dismiss
                          </Button>
                        </div>
                      )}
                    </div>
                  </div>
                )}

                {manualQpError && (
                  <div role="alert" className="flex items-start gap-2 rounded-xl bg-red-50 p-3 text-xs text-red-700 border border-red-200">
                    <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
                    <span>{manualQpError}</span>
                  </div>
                )}

                <div className="flex flex-wrap justify-end gap-2 pt-1">
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={uploadingQp || startingManualQp}
                    onClick={() => void handleEnterQuestionsManually()}
                    className="gap-2"
                  >
                    {startingManualQp ? <Loader2 className="h-4 w-4 animate-spin" /> : <PencilLine className="h-4 w-4" />}
                    Enter questions manually
                  </Button>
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
                Not checked yet
              </span>
            ) : null}
          </div>

          {marksLocked ? (
            <div className="space-y-4">
              <div className="flex flex-col items-center justify-center p-8 text-center rounded-lg border-2 border-dashed border-border/60 bg-white">
                <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-secondary-bg border border-border/40">
                  <Lock className="h-6 w-6 text-gray-500" />
                </div>
                <p className="mb-1 text-sm font-medium text-gray-700">
                  {marksLockReason === "cp"
                    ? "Verify the course policy first"
                    : marksLockReason === "qp"
                      ? "Verify the question paper first"
                      : "Extract questions first"}
                </p>
                <p className="mb-4 text-xs text-gray-500">
                  {marksLockReason === "cp"
                    ? "Marks are checked against the verified course policy."
                    : marksLockReason === "qp"
                      ? "Marks columns are matched to the verified questions."
                      : "Student marks can be added once the questions are saved."}
                </p>
                {marksLockReason === "cp" && cpLink("Review course policy")}
                {marksLockReason === "qp" && (
                  <Button variant="outline" size="sm" className="gap-1.5 bg-white" onClick={() => setReviewOpen(true)}>
                    <ClipboardCheck className="h-4 w-4" />
                    Review question paper
                  </Button>
                )}
              </div>

              <div className="flex justify-end pt-1 opacity-60">
                <Button variant="primary" size="sm" disabled className="gap-2">
                  <SearchCheck className="h-4 w-4" />
                  Check file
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
                      <p>• {marksSummary.skippedRows} row(s) ignored (no SAP ID and no marks).</p>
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

              <div className="pt-2 flex flex-wrap items-center gap-3">
                {marksVerified ? (
                  // Verified and locked: the badge opens the review read-only; no Replace
                  <button
                    type="button"
                    onClick={() => setMarksReviewOpen(true)}
                    title="Open the verified marks"
                    className="rounded-full cursor-pointer transition-opacity hover:opacity-80 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
                  >
                    <VerificationBadge
                      verified
                      name={review?.marks_reviewed_by_name}
                      date={review?.marks_reviewed_at}
                    />
                  </button>
                ) : (
                  <>
                    {/* A disabled button gets no hover, so the tooltip sits on its wrapper */}
                    <span title={marksLockReason === "qp" ? "Verify the question paper first" : marksLockReason === "cp" ? "Verify the course policy first" : undefined}>
                      <Button
                        variant="primary"
                        size="sm"
                        onClick={handleInitiateReplaceMarks}
                        disabled={marksLockReason !== null}
                        className="gap-2"
                      >
                        <UploadCloud className="h-4 w-4" />
                        Replace
                      </Button>
                    </span>
                    <Button variant="outline" size="sm" onClick={() => setMarksReviewOpen(true)} className="gap-2">
                      <ClipboardCheck className="h-4 w-4" />
                      Review marks
                    </Button>
                  </>
                )}
              </div>
            </div>
          ) : (
            <div className="space-y-4">
              {templateDownload}
              <FileUpload
                label=""
                accept=".xlsx"
                file={initialMarksFile}
                onChange={setInitialMarksFile}
                theme="slate"
                title="Click to select or drag & drop the filled-in marks template here."
                description="Only the AttainX template for this assessment (.xlsx)"
                statusLabel="Not checked yet"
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
                  disabled={!initialMarksFile || Boolean(check?.checking)}
                  onClick={() => initialMarksFile && void runMarksCheck(initialMarksFile, false)}
                  className="gap-2"
                >
                  {check?.checking && !check.replace ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" />
                      Checking...
                    </>
                  ) : (
                    <>
                      <SearchCheck className="h-4 w-4" />
                      Check file
                    </>
                  )}
                </Button>
              </div>
            </div>
          )}
        </Card>
      </div>

      {marksReviewOpen && (
        <MarksReviewModal
          assessmentId={assessmentId}
          assessmentName={assessmentName}
          onClose={() => setMarksReviewOpen(false)}
          onChanged={(assessment) => onReviewChanged(assessment)}
        />
      )}

      {reviewOpen && (
        <QuestionPaperReviewModal
          assessmentId={assessmentId}
          assessmentName={assessmentName}
          coursePolicyId={coursePolicyId}
          onClose={() => setReviewOpen(false)}
          onChanged={handleQpReviewChanged}
        />
      )}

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

      {/* ─── Replace Marks: choose the new filled-in template ─── */}
      <Modal
        isOpen={replaceMarksUploadOpen}
        onClose={() => setReplaceMarksUploadOpen(false)}
        title="Replace Student Marks"
        subtitle="The new file is checked first; old marks are deleted only when you save it"
        size="md"
        footer={
          <>
            <Button variant="outline" onClick={() => setReplaceMarksUploadOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" disabled={!newMarksFile} onClick={handleCheckReplacementMarks}>
              <SearchCheck className="h-4 w-4" />
              Check file
            </Button>
          </>
        }
      >
        {templateDownload}
        <FileUpload
          label="New marks file"
          accept=".xlsx"
          file={newMarksFile}
          onChange={setNewMarksFile}
          theme="slate"
          title="Click to select or drag & drop the filled-in marks template here."
          description="Only the AttainX template for this assessment (.xlsx)"
        />
      </Modal>

      <MarksPreviewModal
        isOpen={check !== null}
        fileName={check?.file.name ?? ""}
        preview={check?.preview ?? null}
        checking={Boolean(check?.checking)}
        saving={Boolean(check?.saving)}
        error={check?.error ?? null}
        saveErrors={check?.saveErrors}
        onSave={handleSaveCheckedMarks}
        onClose={() => setCheck(null)}
      />
    </div>
  );
}
