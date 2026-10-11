"use client";

import { useEffect, useState } from "react";
import { Card } from "@/components/shared/Card";
import FileUpload from "@/components/shared/FileUpload";
import { Button } from "@/components/shared/Button";
import { Modal } from "@/components/shared/Modal";
import {
  FileUp,
  FileText,
  CheckCircle2,
  AlertTriangle,
  AlertCircle,
  Loader2,
  Clock,
  UploadCloud,
  Users,
  Table,
  Lock,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { ApiError } from "@/services/apiClient";
import * as questionsApi from "@/services/questions";
import * as marksUploadsApi from "@/services/marksUploads";
import type { QuestionRead, QuestionReplaceImpact } from "@/services/questions";
import type { MarksUploadRead, MarksUploadResult, MarksReplaceImpact } from "@/services/marksUploads";

const QP_EXTRACTION_STEPS = [
  "Parsing question paper document...",
  "Extracting question numbers and text...",
  "Mapping questions to Course Outcomes...",
  "Validating marks distribution...",
  "Finalizing question set...",
];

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
  const [uploadingQp, setUploadingQp] = useState(false);
  const [uploadingMarks, setUploadingMarks] = useState(false);
  const [initialQpError, setInitialQpError] = useState<string | null>(null);
  const [initialMarksError, setInitialMarksError] = useState<string | null>(null);

  // ─── Replace QP Modal State ───
  const [replaceQpWarningOpen, setReplaceQpWarningOpen] = useState(false);
  const [replaceQpUploadOpen, setReplaceQpUploadOpen] = useState(false);
  const [loadingQpImpact, setLoadingQpImpact] = useState(false);
  const [qpImpact, setQpImpact] = useState<QuestionReplaceImpact | null>(null);
  const [typedQpName, setTypedQpName] = useState("");
  const [newQpFile, setNewQpFile] = useState<File | null>(null);
  const [replacingQp, setReplacingQp] = useState(false);
  const [replaceQpError, setReplaceQpError] = useState<string | null>(null);
  const [qpStepIdx, setQpStepIdx] = useState(0);
  const [qpElapsedSeconds, setQpElapsedSeconds] = useState(0);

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

  // Timers for progress states
  useEffect(() => {
    let interval: NodeJS.Timeout | null = null;
    if (replacingQp) {
      interval = setInterval(() => {
        setQpElapsedSeconds((s) => s + 1);
        setQpStepIdx((prev) => (prev < QP_EXTRACTION_STEPS.length - 1 ? prev + 1 : prev));
      }, 3000);
    }
    return () => {
      if (interval) clearInterval(interval);
    };
  }, [replacingQp]);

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
    setUploadingQp(true);
    setInitialQpError(null);
    try {
      const res = await questionsApi.uploadQuestions(assessmentId, coursePolicyId, initialQpFile, false);
      setInitialQpFile(null);
      setUploadingQp(false);
      onQpUploaded(res.questions, res.validation);
    } catch (err) {
      setUploadingQp(false);
      setInitialQpError(err instanceof ApiError ? err.message : "Failed to extract Question Paper.");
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
    setReplaceQpUploadOpen(true);
  };

  // Run QP Replace
  const handleExtractAndReplaceQp = async () => {
    if (!newQpFile || !coursePolicyId) return;
    setReplacingQp(true);
    setReplaceQpError(null);
    setQpStepIdx(0);
    setQpElapsedSeconds(0);
    try {
      const res = await questionsApi.uploadQuestions(assessmentId, coursePolicyId, newQpFile, true);
      setReplacingQp(false);
      setReplaceQpUploadOpen(false);
      setNewQpFile(null);
      onQpReplaced(res.questions, res.validation);
    } catch (err) {
      setReplacingQp(false);
      const msg = err instanceof ApiError ? err.message : "Extraction failed.";
      setReplaceQpError(`${msg} Nothing was deleted.`);
    }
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
              ) : initialQpFile ? (
                <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-amber-100 text-amber-800 shrink-0">
                  <Clock className="h-3.5 w-3.5 text-amber-700" />
                  Not extracted yet
                </span>
              ) : null}
            </div>

            {savedQuestions.length > 0 ? (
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
                </div>

                <div className="pt-2">
                  <Button
                    variant="primary"
                    size="sm"
                    onClick={handleInitiateReplaceQp}
                    className="gap-2 bg-[#890000] hover:bg-[#890000]/90 text-white"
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
                  accept=".pdf"
                  file={initialQpFile}
                  onChange={setInitialQpFile}
                  theme="slate"
                  title="Click to select or drag & drop the Question Paper here."
                  description="Accepted format: PDF (.pdf) only"
                  statusLabel="Not extracted yet"
                  replaceLabel="Change file"
                />

                {initialQpError && (
                  <div className="flex items-center gap-2 rounded-xl bg-red-50 p-3 text-xs text-red-700 border border-red-200">
                    <AlertCircle className="h-4 w-4 shrink-0" />
                    <span>{initialQpError}</span>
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
                  className="gap-2 bg-[#890000] hover:bg-[#890000]/90 text-white"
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
                accept=".xls,.xlsx"
                file={initialMarksFile}
                onChange={setInitialMarksFile}
                theme="slate"
                title="Click to select or drag & drop Student Marks here."
                description="Accepted formats: Excel (.xls, .xlsx) only"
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

      {/* ─── Replace Question Paper: Warning Modal ─── */}
      <Modal isOpen={replaceQpWarningOpen} onClose={() => setReplaceQpWarningOpen(false)}>
        <div className="p-4 sm:p-6 space-y-5">
          <div className="flex flex-col items-center text-center">
            <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-red-100 text-[#890000]">
              <AlertTriangle className="h-6 w-6" />
            </div>
            <h3 className="text-lg font-bold font-heading text-foreground">
              Replace Question Paper
            </h3>
            <p className="mt-1 text-sm text-muted-foreground">
              Replacing the question paper deletes all questions and downstream data for this assessment:
            </p>
          </div>

          {loadingQpImpact ? (
            <div className="flex items-center justify-center py-6 text-slate-500 gap-2">
              <Loader2 className="h-4 w-4 animate-spin" />
              <span className="text-xs">Calculating impact...</span>
            </div>
          ) : qpImpact ? (
            <div className="rounded-xl border border-red-200 bg-red-50/60 p-4 space-y-2 text-xs text-slate-700">
              <ul className="space-y-1.5 list-disc list-inside">
                <li>
                  <span className="font-semibold text-slate-900">{qpImpact.questions}</span> questions &amp; question-CO mappings
                </li>
                <li>
                  <span className="font-semibold text-slate-900">{qpImpact.marks_uploads}</span> marks uploads &amp; {qpImpact.student_marks} student marks
                </li>
                <li>
                  <span className="font-semibold text-slate-900">{qpImpact.calculations}</span> attainment calculations
                </li>
                <li>
                  <span className="font-semibold text-slate-900">{qpImpact.reports}</span> generated report files &amp; records
                </li>
              </ul>
            </div>
          ) : null}

          <div className="space-y-2">
            <label className="block text-xs font-medium text-slate-700">
              Type <span className="font-semibold text-slate-900">&quot;{assessmentName}&quot;</span> to enable replacement:
            </label>
            <input
              type="text"
              value={typedQpName}
              onChange={(e) => setTypedQpName(e.target.value)}
              placeholder={assessmentName}
              className="w-full rounded-xl border border-border/60 bg-white px-3.5 py-2 text-sm text-foreground placeholder:text-muted-foreground/60 outline-none focus:border-primary focus:ring-1 focus:ring-primary min-h-[44px]"
            />
          </div>

          <div className="flex justify-end gap-2 pt-2 border-t border-border/20">
            <Button variant="outline" onClick={() => setReplaceQpWarningOpen(false)}>
              Cancel
            </Button>
            <Button
              variant="primary"
              disabled={!isQpNameMatched || loadingQpImpact}
              onClick={handleConfirmQpWarning}
              className="bg-[#890000] hover:bg-[#890000]/90 text-white"
            >
              Continue to Replace
            </Button>
          </div>
        </div>
      </Modal>

      {/* ─── Replace Question Paper: Upload & Extract Modal ─── */}
      <Modal
        isOpen={replaceQpUploadOpen}
        onClose={() => !replacingQp && setReplaceQpUploadOpen(false)}
      >
        <div className="p-4 sm:p-6 space-y-5">
          <div className="flex items-center justify-between border-b border-border/20 pb-3">
            <h3 className="text-lg font-semibold text-foreground">Select New Question Paper</h3>
          </div>

          {replacingQp ? (
            <div className="py-6 px-2 flex flex-col items-center text-center space-y-6">
              <div className="relative flex items-center justify-center">
                <div className="h-16 w-16 rounded-full border-4 border-primary/20 border-t-primary animate-spin" />
                <FileText className="h-7 w-7 text-primary absolute" />
              </div>

              <div className="space-y-2">
                <h4 className="text-base font-semibold text-foreground">
                  Extracting New Question Paper
                </h4>
                <p className="text-xs font-medium text-amber-600 bg-amber-50 px-3 py-1.5 rounded-lg border border-amber-200">
                  ⚠️ This can take a moment. The old questions will only be replaced on success.
                </p>
              </div>

              <div className="w-full bg-slate-50 border border-slate-200 rounded-xl p-3.5 text-left space-y-2 text-xs">
                {QP_EXTRACTION_STEPS.map((stepName, idx) => {
                  const isDone = idx < qpStepIdx;
                  const isCurrent = idx === qpStepIdx;
                  return (
                    <div
                      key={stepName}
                      className={cn(
                        "flex items-center gap-2.5 py-1 px-2 rounded-lg transition-colors",
                        isCurrent && "bg-primary/10 text-primary font-medium",
                        isDone && "text-emerald-700",
                        !isDone && !isCurrent && "text-slate-400"
                      )}
                    >
                      {isDone ? (
                        <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600 shrink-0" />
                      ) : isCurrent ? (
                        <Loader2 className="h-3.5 w-3.5 text-primary animate-spin shrink-0" />
                      ) : (
                        <Clock className="h-3.5 w-3.5 text-slate-300 shrink-0" />
                      )}
                      <span>{stepName}</span>
                    </div>
                  );
                })}
              </div>

              <div className="flex items-center gap-2 text-xs font-mono text-muted-foreground bg-slate-100 px-3 py-1 rounded-full">
                <Clock className="h-3.5 w-3.5" />
                <span>
                  Elapsed: {Math.floor(qpElapsedSeconds / 60)}:
                  {(qpElapsedSeconds % 60).toString().padStart(2, "0")}
                </span>
              </div>
            </div>
          ) : replaceQpError ? (
            <div className="space-y-4 py-2">
              <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-red-800 space-y-2 text-sm">
                <div className="flex items-center gap-2 font-semibold">
                  <AlertCircle className="h-4 w-4 text-red-600 shrink-0" />
                  <span>Extraction Failed</span>
                </div>
                <p className="text-xs text-red-700">{replaceQpError}</p>
                <p className="text-xs text-emerald-800 font-medium bg-emerald-50 p-2 rounded-lg border border-emerald-200">
                  ✓ Confirmed: Your existing questions and marks were not modified or deleted.
                </p>
              </div>

              <div className="flex justify-end gap-2">
                <Button variant="outline" onClick={() => setReplaceQpUploadOpen(false)}>
                  Close
                </Button>
                <Button
                  variant="primary"
                  onClick={() => {
                    setReplaceQpError(null);
                    setNewQpFile(null);
                  }}
                >
                  Try Another File
                </Button>
              </div>
            </div>
          ) : (
            <div className="space-y-4">
              <p className="text-xs text-muted-foreground">
                Upload the replacement Question Paper PDF. The new file will be extracted and validated FIRST; old questions, marks, and calculations will only be deleted once extraction succeeds.
              </p>

              <FileUpload
                label=""
                accept=".pdf"
                file={newQpFile}
                onChange={setNewQpFile}
                theme="slate"
                title="Click to select or drag & drop the new Question Paper here."
                description="Accepted format: PDF (.pdf) only"
              />

              <div className="flex justify-end gap-2 pt-2 border-t border-border/20">
                <Button variant="outline" onClick={() => setReplaceQpUploadOpen(false)}>
                  Cancel
                </Button>
                <Button
                  variant="primary"
                  disabled={!newQpFile}
                  onClick={handleExtractAndReplaceQp}
                  className="bg-[#890000] hover:bg-[#890000]/90 text-white"
                >
                  Extract &amp; Replace
                </Button>
              </div>
            </div>
          )}
        </div>
      </Modal>

      {/* ─── Replace Marks: Warning Modal ─── */}
      <Modal isOpen={replaceMarksWarningOpen} onClose={() => setReplaceMarksWarningOpen(false)}>
        <div className="p-4 sm:p-6 space-y-5">
          <div className="flex flex-col items-center text-center">
            <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-red-100 text-[#890000]">
              <AlertTriangle className="h-6 w-6" />
            </div>
            <h3 className="text-lg font-bold font-heading text-foreground">
              Replace Student Marks
            </h3>
            <p className="mt-1 text-sm text-muted-foreground">
              Replacing the marks sheet deletes previous marks uploads, student marks, and calculations for this assessment:
            </p>
          </div>

          {loadingMarksImpact ? (
            <div className="flex items-center justify-center py-6 text-slate-500 gap-2">
              <Loader2 className="h-4 w-4 animate-spin" />
              <span className="text-xs">Calculating impact...</span>
            </div>
          ) : marksImpact ? (
            <div className="rounded-xl border border-red-200 bg-red-50/60 p-4 space-y-2 text-xs text-slate-700">
              <ul className="space-y-1.5 list-disc list-inside">
                <li>
                  <span className="font-semibold text-slate-900">{marksImpact.marks_uploads}</span> marks uploads &amp; {marksImpact.student_marks} student marks
                </li>
                <li>
                  <span className="font-semibold text-slate-900">{marksImpact.calculations}</span> attainment calculations
                </li>
                <li>
                  <span className="font-semibold text-slate-900">{marksImpact.reports}</span> generated report files &amp; records
                </li>
              </ul>
              <div className="mt-2 pt-2 border-t border-red-200/60 text-emerald-800 font-medium">
                ✓ Student records enrolled in the class are NOT deleted.
              </div>
            </div>
          ) : null}

          <div className="flex justify-end gap-2 pt-2 border-t border-border/20">
            <Button variant="outline" onClick={() => setReplaceMarksWarningOpen(false)}>
              Cancel
            </Button>
            <Button
              variant="primary"
              disabled={loadingMarksImpact}
              onClick={handleConfirmMarksWarning}
              className="bg-[#890000] hover:bg-[#890000]/90 text-white"
            >
              Continue to Replace
            </Button>
          </div>
        </div>
      </Modal>

      {/* ─── Replace Marks: Upload & Validate Modal ─── */}
      <Modal
        isOpen={replaceMarksUploadOpen}
        onClose={() => !replacingMarks && setReplaceMarksUploadOpen(false)}
      >
        <div className="p-4 sm:p-6 space-y-5">
          <div className="flex items-center justify-between border-b border-border/20 pb-3">
            <h3 className="text-lg font-semibold text-foreground">Select New Student Marks Sheet</h3>
          </div>

          {replacingMarks ? (
            <div className="py-6 px-2 flex flex-col items-center text-center space-y-6">
              <div className="relative flex items-center justify-center">
                <div className="h-16 w-16 rounded-full border-4 border-primary/20 border-t-primary animate-spin" />
                <Users className="h-7 w-7 text-primary absolute" />
              </div>

              <div className="space-y-2">
                <h4 className="text-base font-semibold text-foreground">
                  Validating New Marks Sheet
                </h4>
                <p className="text-xs font-medium text-amber-600 bg-amber-50 px-3 py-1.5 rounded-lg border border-amber-200">
                  ⚠️ Validating student IDs and question columns. Old marks will only be replaced on success.
                </p>
              </div>

              <div className="w-full bg-slate-50 border border-slate-200 rounded-xl p-3.5 text-left space-y-2 text-xs">
                {MARKS_VALIDATION_STEPS.map((stepName, idx) => {
                  const isDone = idx < marksStepIdx;
                  const isCurrent = idx === marksStepIdx;
                  return (
                    <div
                      key={stepName}
                      className={cn(
                        "flex items-center gap-2.5 py-1 px-2 rounded-lg transition-colors",
                        isCurrent && "bg-primary/10 text-primary font-medium",
                        isDone && "text-emerald-700",
                        !isDone && !isCurrent && "text-slate-400"
                      )}
                    >
                      {isDone ? (
                        <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600 shrink-0" />
                      ) : isCurrent ? (
                        <Loader2 className="h-3.5 w-3.5 text-primary animate-spin shrink-0" />
                      ) : (
                        <Clock className="h-3.5 w-3.5 text-slate-300 shrink-0" />
                      )}
                      <span>{stepName}</span>
                    </div>
                  );
                })}
              </div>

              <div className="flex items-center gap-2 text-xs font-mono text-muted-foreground bg-slate-100 px-3 py-1 rounded-full">
                <Clock className="h-3.5 w-3.5" />
                <span>
                  Elapsed: {Math.floor(marksElapsedSeconds / 60)}:
                  {(marksElapsedSeconds % 60).toString().padStart(2, "0")}
                </span>
              </div>
            </div>
          ) : replaceMarksError ? (
            <div className="space-y-4 py-2">
              <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-red-800 space-y-2 text-sm">
                <div className="flex items-center gap-2 font-semibold">
                  <AlertCircle className="h-4 w-4 text-red-600 shrink-0" />
                  <span>Validation Failed</span>
                </div>
                <p className="text-xs text-red-700">{replaceMarksError}</p>
                <p className="text-xs text-emerald-800 font-medium bg-emerald-50 p-2 rounded-lg border border-emerald-200">
                  ✓ Confirmed: Your existing marks and calculations were not modified or deleted.
                </p>
              </div>

              <div className="flex justify-end gap-2">
                <Button variant="outline" onClick={() => setReplaceMarksUploadOpen(false)}>
                  Close
                </Button>
                <Button
                  variant="primary"
                  onClick={() => {
                    setReplaceMarksError(null);
                    setNewMarksFile(null);
                  }}
                >
                  Try Another File
                </Button>
              </div>
            </div>
          ) : (
            <div className="space-y-4">
              <p className="text-xs text-muted-foreground">
                Upload the replacement Student Marks Excel sheet (.xls, .xlsx). The sheet is validated FIRST; existing marks and attainment calculations will only be deleted once validation succeeds.
              </p>

              <FileUpload
                label=""
                accept=".xls,.xlsx"
                file={newMarksFile}
                onChange={setNewMarksFile}
                theme="slate"
                title="Click to select or drag & drop the new Marks sheet here."
                description="Accepted formats: Excel (.xls, .xlsx) only"
              />

              <div className="flex justify-end gap-2 pt-2 border-t border-border/20">
                <Button variant="outline" onClick={() => setReplaceMarksUploadOpen(false)}>
                  Cancel
                </Button>
                <Button
                  variant="primary"
                  disabled={!newMarksFile}
                  onClick={handleValidateAndReplaceMarks}
                  className="bg-[#890000] hover:bg-[#890000]/90 text-white"
                >
                  Validate &amp; Replace
                </Button>
              </div>
            </div>
          )}
        </div>
      </Modal>
    </div>
  );
}
