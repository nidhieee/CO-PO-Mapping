"use client";

import { useState, useEffect, useCallback, useRef } from "react";
import {
  FileText,
  AlertCircle,
  Loader2,
  UploadCloud,
  RotateCcw,
  ShieldCheck,
  BadgeCheck,
} from "lucide-react";
import { Card } from "@/components/shared/Card";
import { Button } from "@/components/shared/Button";
import { Modal } from "@/components/shared/Modal";
import { Input } from "@/components/shared/Input";
import { ExtractionFailure, ExtractionProgress } from "@/components/shared/ExtractionStatus";
import FileUpload from "@/components/shared/FileUpload";
import { cn } from "@/lib/utils";
import * as classesApi from "@/services/classes";
import type { CoursePolicyReplaceImpact } from "@/services/classes";
import * as coursePoliciesApi from "@/services/coursePolicies";
import type { CoursePolicySummary } from "@/services/coursePolicies";
import { VerificationBadge } from "@/components/shared/VerificationBadge";
import { ApiError, isAiUnavailable } from "@/services/apiClient";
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
  // The failure was "Ollama is not running / model missing" (HTTP 503), not the document
  const [aiUnavailable, setAiUnavailable] = useState(false);
  // Set once the replace succeeds: the assessment cards created from the new CP
  const [outcome, setOutcome] = useState<CreateFromPolicyOutcome | null>(null);
  const [currentStepIdx, setCurrentStepIdx] = useState(0);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);

  // Mark as verified / Reopen
  const [reviewSaving, setReviewSaving] = useState(false);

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
      setAiUnavailable(isAiUnavailable(err));
      setExtractionError(
        err instanceof ApiError
          ? err.message
          : "Course Policy extraction failed. Nothing was deleted or modified."
      );
    }
  };

  const isVerified = policy?.review_status === "APPROVED";

  const handleToggleVerified = async () => {
    if (!policy) return;
    setReviewSaving(true);
    setError(null);
    try {
      const updated = isVerified
        ? await coursePoliciesApi.reopenCoursePolicy(policy.id)
        : await coursePoliciesApi.approveCoursePolicy(policy.id);
      setPolicy({
        ...policy,
        review_status: updated.review_status,
        reviewed_by: updated.reviewed_by,
        reviewed_by_name: updated.reviewed_by_name,
        reviewed_at: updated.reviewed_at,
      });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not update the verification status.");
    } finally {
      setReviewSaving(false);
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
          className="gap-2 shrink-0 self-start sm:self-auto"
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
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-semibold text-sm text-slate-900">
                  {policy.course_name || "Course Policy"}
                </span>
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-active/10 text-active">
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
                <VerificationBadge
                  verified={isVerified}
                  name={policy.reviewed_by_name}
                  date={policy.reviewed_at}
                />
              </div>
              <p className="text-xs text-slate-600">
                Uploaded {formatDate(policy.created_at)}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <div className="text-xs font-mono text-slate-500">
                Academic Year: {policy.academic_year}
              </div>
              <Button
                variant="outline"
                size="sm"
                onClick={handleToggleVerified}
                disabled={reviewSaving}
                className="gap-2 bg-white"
              >
                {reviewSaving ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : isVerified ? (
                  <RotateCcw className="h-4 w-4" />
                ) : (
                  <BadgeCheck className="h-4 w-4" />
                )}
                {isVerified ? "Reopen" : "Mark as verified"}
              </Button>
            </div>
          </div>
        </div>
      ) : (
        <div className="py-6 text-center text-slate-500 text-sm">
          No Course Policy uploaded for this class.
        </div>
      )}

      {/* ─── Replace: what will be deleted + typed confirmation ─── */}
      <Modal
        isOpen={warningOpen}
        onClose={() => setWarningOpen(false)}
        title="Replace Course Policy"
        subtitle="This cannot be undone"
        size="sm"
        footer={
          <>
            <Button variant="outline" onClick={() => setWarningOpen(false)}>
              Cancel
            </Button>
            <Button
              variant="danger"
              disabled={!isConfirmationMatched || loadingImpact}
              onClick={handleConfirmWarning}
            >
              Replace
            </Button>
          </>
        }
      >
        <p className="text-sm text-gray-600">
          Replacing the course policy permanently deletes all data in this class:
        </p>

        <div className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {loadingImpact ? (
            <span className="flex items-center gap-2 text-gray-500">
              <Loader2 className="h-4 w-4 animate-spin" />
              Checking what will be deleted...
            </span>
          ) : impactCounts ? (
            <ul className="space-y-1 list-disc list-inside">
              <li>
                <span className="font-semibold">{impactCounts.assessments}</span> assessments &amp; questions ({impactCounts.questions})
              </li>
              <li>
                <span className="font-semibold">{impactCounts.marks_uploads}</span> marks uploads &amp; {impactCounts.student_marks} student marks
              </li>
              <li>
                <span className="font-semibold">{impactCounts.students}</span> student records enrolled in class
              </li>
              <li>
                <span className="font-semibold">{impactCounts.calculations}</span> attainment calculations
              </li>
              <li>
                <span className="font-semibold">{impactCounts.reports}</span> generated report files &amp; records
              </li>
            </ul>
          ) : null}
        </div>

        <Input
          id="replace-cp-confirm"
          label={`Type "${resolvedClassName}" to confirm`}
          value={typedConfirmation}
          onChange={(e) => setTypedConfirmation(e.target.value)}
          placeholder={resolvedClassName}
          autoComplete="off"
        />
      </Modal>

      {/* ─── Replace: upload, extraction, result ─── */}
      <Modal
        isOpen={uploadModalOpen}
        onClose={() => setUploadModalOpen(false)}
        title="Replace Course Policy"
        subtitle={
          outcome
            ? "The course policy was replaced"
            : "The new file is extracted first; class data is deleted only if that succeeds"
        }
        size="md"
        disableClose={extracting}
        footer={
          outcome ? (
            <Button variant="primary" onClick={() => setUploadModalOpen(false)}>
              Done
            </Button>
          ) : extracting ? undefined : extractionError ? (
            <>
              <Button
                variant="outline"
                onClick={() => {
                  setFileToUpload(null);
                  setExtractionError(null);
                }}
              >
                Choose Another File
              </Button>
              <Button variant="primary" onClick={handleExtractAndReplace}>
                <RotateCcw className="h-4 w-4" />
                Retry
              </Button>
            </>
          ) : (
            <>
              <Button variant="outline" onClick={() => setUploadModalOpen(false)}>
                Cancel
              </Button>
              <Button variant="danger" disabled={!fileToUpload} onClick={handleExtractAndReplace}>
                <UploadCloud className="h-4 w-4" />
                Extract &amp; Replace
              </Button>
            </>
          )
        }
      >
        {outcome ? (
          <CreatedAssessmentsList created={outcome.created} warning={outcome.warning} />
        ) : extracting ? (
          <ExtractionProgress
            icon={<FileText className="h-7 w-7 text-primary absolute" />}
            title="Extracting Course Policy"
            notice="This can take up to a few minutes. Don't close or leave this tab."
            steps={EXTRACTION_STEPS}
            currentStep={currentStepIdx}
            elapsedSeconds={elapsedSeconds}
          />
        ) : extractionError ? (
          <ExtractionFailure
            title={aiUnavailable ? "AI service unavailable" : "Extraction Failed"}
            message={extractionError}
            note="Your existing class data was not modified or deleted."
          />
        ) : (
          <FileUpload
            accept=".pdf"
            onChange={(f: File | null) => setFileToUpload(f)}
            file={fileToUpload}
            label="New Course Policy PDF"
            description="Upload the updated PDF document (up to 25MB)"
          />
        )}
      </Modal>
    </Card>
  );
}
