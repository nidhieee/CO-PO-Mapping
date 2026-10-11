"use client";

import { useState, useEffect, useCallback, useRef } from "react";
import {
  FileText,
  Clock,
  CheckCircle2,
  AlertCircle,
  Loader2,
  UploadCloud,
  RotateCcw,
  ShieldCheck,
  AlertTriangle,
} from "lucide-react";
import { Card } from "@/components/shared/Card";
import { Button } from "@/components/shared/Button";
import { Modal } from "@/components/shared/Modal";
import FileUpload from "@/components/shared/FileUpload";
import { cn } from "@/lib/utils";
import * as classesApi from "@/services/classes";
import type { CoursePolicyReplaceImpact } from "@/services/classes";
import type { CoursePolicySummary } from "@/services/coursePolicies";
import { ApiError } from "@/services/apiClient";
import { useData } from "@/components/providers/DataProvider";
import { CreatedAssessmentsList } from "./CreatedAssessmentsList";
import type { CreateFromPolicyOutcome } from "./AssessmentGrid";

interface CoursePolicyPanelProps {
  classId: string;
  className?: string;
}

const EXTRACTION_STEPS = [
  "Reading PDF",
  "Course details",
  "Course outcomes",
  "Program outcomes",
  "CO-PO mapping",
  "Assessment scheme",
];

export function CoursePolicyPanel({ classId, className: propClassName }: CoursePolicyPanelProps) {
  const { uploadClassPolicy, classes } = useData();

  const [policy, setPolicy] = useState<CoursePolicySummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Derive class name if not passed as prop
  const resolvedClassName = (() => {
    if (propClassName) return propClassName;
    for (const courseData of Object.values(classes)) {
      const found = courseData.classes.find((c) => c.id === classId);
      if (found) {
        return found.class_name?.trim() || `Division ${found.division || "—"} · Semester ${found.semester || "—"}`;
      }
    }
    return "Class";
  })();

  // Warning Modal State
  const [warningOpen, setWarningOpen] = useState(false);
  const [loadingImpact, setLoadingImpact] = useState(false);
  const [impactCounts, setImpactCounts] = useState<CoursePolicyReplaceImpact | null>(null);
  const [typedConfirmation, setTypedConfirmation] = useState("");

  // Upload & Extraction Modal State
  const [uploadModalOpen, setUploadModalOpen] = useState(false);
  const [fileToUpload, setFileToUpload] = useState<File | null>(null);
  const [extracting, setExtracting] = useState(false);
  const [extractionError, setExtractionError] = useState<string | null>(null);
  // Set once the replace succeeds: the assessment cards created from the new CP
  const [outcome, setOutcome] = useState<CreateFromPolicyOutcome | null>(null);
  const [currentStepIdx, setCurrentStepIdx] = useState(0);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);

  const timerRef = useRef<NodeJS.Timeout | null>(null);
  const stepIntervalRef = useRef<NodeJS.Timeout | null>(null);

  const loadPolicy = useCallback(async () => {
    try {
      setError(null);
      const data = await classesApi.listCoursePoliciesForClass(classId);
      setPolicy(data.length > 0 ? data[0] : null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load course policy.");
    } finally {
      setLoading(false);
    }
  }, [classId]);

  useEffect(() => {
    let ignore = false;
    classesApi
      .listCoursePoliciesForClass(classId)
      .then((data) => {
        if (!ignore) {
          setPolicy(data.length > 0 ? data[0] : null);
          setLoading(false);
        }
      })
      .catch((err) => {
        if (!ignore) {
          setError(err instanceof ApiError ? err.message : "Failed to load course policy.");
          setLoading(false);
        }
      });
    return () => {
      ignore = true;
    };
  }, [classId]);

  // Beforeunload guard while extracting
  useEffect(() => {
    if (!extracting) return;
    const handleBeforeUnload = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = "";
    };
    window.addEventListener("beforeunload", handleBeforeUnload);
    return () => {
      window.removeEventListener("beforeunload", handleBeforeUnload);
    };
  }, [extracting]);

  // Elapsed timer & step progression animation while extracting
  useEffect(() => {
    if (!extracting) return;

    timerRef.current = setInterval(() => {
      setElapsedSeconds((s) => s + 1);
    }, 1000);

    stepIntervalRef.current = setInterval(() => {
      setCurrentStepIdx((idx) => {
        if (idx < EXTRACTION_STEPS.length - 1) {
          return idx + 1;
        }
        return idx;
      });
    }, 12000);

    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
      if (stepIntervalRef.current) clearInterval(stepIntervalRef.current);
    };
  }, [extracting]);

  // Step 1: Open Warning Modal and Fetch Impact
  const handleInitiateReplace = async () => {
    setWarningOpen(true);
    setTypedConfirmation("");
    setLoadingImpact(true);
    try {
      const impact = await classesApi.getCoursePolicyReplaceImpact(classId);
      setImpactCounts(impact);
    } catch (err) {
      console.error("Failed to fetch replace impact:", err);
      // Default to empty counts on error
      setImpactCounts({
        assessments: 0,
        questions: 0,
        marks_uploads: 0,
        student_marks: 0,
        students: 0,
        calculations: 0,
        reports: 0,
      });
    } finally {
      setLoadingImpact(false);
    }
  };

  // Step 2: Confirm Warning -> Open File Selection
  const handleConfirmWarning = () => {
    setWarningOpen(false);
    setFileToUpload(null);
    setExtractionError(null);
    setOutcome(null);
    setUploadModalOpen(true);
  };

  // Step 3: Run Extraction & Replace
  const handleExtractAndReplace = async () => {
    if (!fileToUpload) return;
    setElapsedSeconds(0);
    setCurrentStepIdx(0);
    setExtracting(true);
    setExtractionError(null);

    try {
      // Replaces the class's assessments in state with the cards created from the new CP
      const result = await uploadClassPolicy(classId, fileToUpload);
      setExtracting(false);
      setFileToUpload(null);
      setOutcome(result);
      await loadPolicy();
    } catch (err) {
      setExtracting(false);
      setExtractionError(
        err instanceof ApiError
          ? err.message
          : "Course Policy extraction failed. Nothing was deleted or modified."
      );
    }
  };

  const formatDate = (isoString: string) => {
    if (!isoString) return "—";
    try {
      return new Date(isoString).toLocaleDateString("en-US", {
        year: "numeric",
        month: "short",
        day: "numeric",
      });
    } catch {
      return isoString.slice(0, 10);
    }
  };

  const isConfirmationMatched = typedConfirmation.trim().toLowerCase() === resolvedClassName.trim().toLowerCase();

  if (loading) {
    return (
      <Card className="p-6">
        <div className="flex items-center gap-3 text-slate-500">
          <Loader2 className="h-5 w-5 animate-spin" />
          <span className="text-sm">Loading course policy...</span>
        </div>
      </Card>
    );
  }

  return (
    <Card className="p-6 overflow-hidden">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-4 border-b border-border/20">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-primary/10 text-primary">
            <FileText className="h-5 w-5" />
          </div>
          <div>
            <h3 className="text-base font-semibold text-foreground">Course Policy</h3>
            <p className="text-xs text-muted-foreground">
              Syllabus, outcomes, and assessment scheme for this class
            </p>
          </div>
        </div>

        <Button
          variant="primary"
          size="sm"
          onClick={handleInitiateReplace}
          className="gap-2 shrink-0 self-start sm:self-auto bg-[#890000] hover:bg-[#890000]/90 text-white"
        >
          <UploadCloud className="h-4 w-4" />
          Replace course policy
        </Button>
      </div>

      {error && (
        <div className="mt-4 flex items-center gap-2 rounded-xl bg-red-50 p-3 text-sm text-red-700 border border-red-200">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Course Policy Display */}
      {policy ? (
        <div className="mt-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl bg-slate-50 border border-slate-200/80 p-4">
            <div className="space-y-1">
              <div className="flex items-center gap-2">
                <span className="font-semibold text-sm text-slate-900">
                  {policy.course_name || "Course Policy"}
                </span>
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-emerald-100 text-emerald-800">
                  <ShieldCheck className="h-3 w-3" />
                  Active
                </span>
                <span
                  className={cn(
                    "px-2 py-0.5 rounded-full text-xs font-medium",
                    policy.status === "VALID"
                      ? "bg-blue-100 text-blue-800"
                      : "bg-amber-100 text-amber-800"
                  )}
                >
                  {policy.status}
                </span>
              </div>
              <p className="text-xs text-slate-600">
                Uploaded {formatDate(policy.created_at)}
              </p>
            </div>
            <div className="text-xs font-mono text-slate-500">
              Academic Year: {policy.academic_year}
            </div>
          </div>
        </div>
      ) : (
        <div className="py-6 text-center text-slate-500 text-sm">
          No Course Policy uploaded for this class.
        </div>
      )}

      {/* ─── Warning Modal: Permanent Deletion Confirmation ─── */}
      <Modal isOpen={warningOpen} onClose={() => setWarningOpen(false)}>
        <div className="p-4 sm:p-6 space-y-5">
          <div className="flex flex-col items-center text-center">
            <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-red-100 text-[#890000]">
              <AlertTriangle className="h-6 w-6" />
            </div>
            <h3 className="text-lg font-bold font-heading text-foreground">
              Replace Course Policy
            </h3>
            <p className="mt-1 text-sm text-muted-foreground">
              Replacing the course policy permanently deletes all data in this class:
            </p>
          </div>

          {/* Counts from replace-impact */}
          {loadingImpact ? (
            <div className="flex items-center justify-center py-6 text-slate-500 gap-2">
              <Loader2 className="h-4 w-4 animate-spin" />
              <span className="text-xs">Calculating impact...</span>
            </div>
          ) : impactCounts ? (
            <div className="rounded-xl border border-red-200 bg-red-50/60 p-4 space-y-2 text-xs text-slate-700">
              <ul className="space-y-1.5 list-disc list-inside">
                <li>
                  <span className="font-semibold text-slate-900">{impactCounts.assessments}</span> assessments &amp; questions ({impactCounts.questions})
                </li>
                <li>
                  <span className="font-semibold text-slate-900">{impactCounts.marks_uploads}</span> marks uploads &amp; {impactCounts.student_marks} student marks
                </li>
                <li>
                  <span className="font-semibold text-slate-900">{impactCounts.students}</span> student records enrolled in class
                </li>
                <li>
                  <span className="font-semibold text-slate-900">{impactCounts.calculations}</span> attainment calculations
                </li>
                <li>
                  <span className="font-semibold text-slate-900">{impactCounts.reports}</span> generated report files &amp; records
                </li>
              </ul>
            </div>
          ) : null}

          {/* Confirmation Input */}
          <div className="space-y-2">
            <label className="block text-xs font-medium text-slate-700">
              Type <span className="font-semibold text-slate-900">&quot;{resolvedClassName}&quot;</span> to enable replacement:
            </label>
            <input
              type="text"
              value={typedConfirmation}
              onChange={(e) => setTypedConfirmation(e.target.value)}
              placeholder={resolvedClassName}
              className="w-full rounded-xl border border-border/60 bg-white px-3.5 py-2 text-sm text-foreground placeholder:text-muted-foreground/60 outline-none focus:border-primary focus:ring-1 focus:ring-primary min-h-[44px]"
            />
          </div>

          {/* Modal Actions */}
          <div className="flex justify-end gap-2 pt-2 border-t border-border/20">
            <Button
              variant="outline"
              onClick={() => setWarningOpen(false)}
            >
              Cancel
            </Button>
            <Button
              variant="primary"
              disabled={!isConfirmationMatched || loadingImpact}
              onClick={handleConfirmWarning}
              className="bg-[#890000] hover:bg-[#890000]/90 text-white"
            >
              Replace
            </Button>
          </div>
        </div>
      </Modal>

      {/* ─── Upload & Extraction Modal ─── */}
      <Modal isOpen={uploadModalOpen} onClose={() => !extracting && setUploadModalOpen(false)}>
        <div className="p-4 sm:p-6 space-y-5">
          <div className="flex items-center justify-between border-b border-border/20 pb-3">
            <h3 className="text-lg font-semibold text-foreground">Replace Course Policy</h3>
          </div>

          {outcome ? (
            <div className="space-y-4">
              <CreatedAssessmentsList created={outcome.created} warning={outcome.warning} />
              <div className="flex justify-end pt-3 border-t border-border/20">
                <Button
                  variant="primary"
                  onClick={() => setUploadModalOpen(false)}
                  className="bg-[#890000] hover:bg-[#890000]/90 text-white"
                >
                  Done
                </Button>
              </div>
            </div>
          ) : extracting ? (
            <div className="py-6 px-2 flex flex-col items-center text-center space-y-6">
              <div className="relative flex items-center justify-center">
                <div className="h-16 w-16 rounded-full border-4 border-primary/20 border-t-primary animate-spin" />
                <FileText className="h-7 w-7 text-primary absolute" />
              </div>

              <div className="space-y-2">
                <h4 className="text-base font-semibold text-foreground">
                  Extracting Course Policy
                </h4>
                <p className="text-xs font-medium text-amber-600 bg-amber-50 px-3 py-1.5 rounded-lg border border-amber-200">
                  ⚠️ This can take up to a few minutes. Don&apos;t close or leave this tab.
                </p>
              </div>

              {/* Sequential Steps List */}
              <div className="w-full bg-slate-50 border border-slate-200 rounded-xl p-3.5 text-left space-y-2 text-xs">
                {EXTRACTION_STEPS.map((stepName, idx) => {
                  const isDone = idx < currentStepIdx;
                  const isCurrent = idx === currentStepIdx;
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

              {/* Elapsed Timer */}
              <div className="flex items-center gap-2 text-xs font-mono text-muted-foreground bg-slate-100 px-3 py-1 rounded-full">
                <Clock className="h-3.5 w-3.5" />
                <span>
                  Elapsed: {Math.floor(elapsedSeconds / 60)}:
                  {(elapsedSeconds % 60).toString().padStart(2, "0")}
                </span>
              </div>
            </div>
          ) : extractionError ? (
            <div className="space-y-4 py-2">
              <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-red-800 space-y-2 text-sm">
                <div className="flex items-center gap-2 font-semibold">
                  <AlertCircle className="h-4 w-4 text-red-600 shrink-0" />
                  <span>Extraction Failed</span>
                </div>
                <p className="text-xs text-red-700">{extractionError}</p>
                <p className="text-xs text-emerald-800 font-medium bg-emerald-50 p-2 rounded-lg border border-emerald-200">
                  ✓ Confirmed: Your existing class data was not modified or deleted.
                </p>
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <Button
                  variant="outline"
                  onClick={() => {
                    setFileToUpload(null);
                    setExtractionError(null);
                  }}
                >
                  Choose Another File
                </Button>
                <Button
                  variant="primary"
                  onClick={handleExtractAndReplace}
                  className="gap-1.5 bg-[#890000] hover:bg-[#890000]/90 text-white"
                >
                  <RotateCcw className="h-4 w-4" />
                  Retry
                </Button>
              </div>
            </div>
          ) : (
            <div className="space-y-4">
              <p className="text-xs text-slate-600">
                Upload the replacement Course Policy PDF. The system will extract it first; existing class data will only be deleted once extraction succeeds.
              </p>

              <FileUpload
                accept=".pdf"
                onChange={(f: File | null) => setFileToUpload(f)}
                file={fileToUpload}
                label="Select New Course Policy PDF"
                description="Upload the updated PDF document (up to 25MB)"
              />

              <div className="flex justify-end gap-2 pt-3 border-t border-border/20">
                <Button variant="outline" onClick={() => setUploadModalOpen(false)}>
                  Cancel
                </Button>
                <Button
                  variant="primary"
                  disabled={!fileToUpload}
                  onClick={handleExtractAndReplace}
                  className="gap-2 bg-[#890000] hover:bg-[#890000]/90 text-white"
                >
                  <UploadCloud className="h-4 w-4" />
                  Extract &amp; Replace
                </Button>
              </div>
            </div>
          )}
        </div>
      </Modal>
    </Card>
  );
}
