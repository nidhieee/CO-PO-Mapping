"use client";

import { useState, useEffect, useMemo } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  PencilLine,
  X,
  FileText,
  AlertCircle,
  Loader2,
  UploadCloud,
  RotateCcw,
  ShieldCheck,
  ClipboardCheck,
} from "lucide-react";
import { Card } from "@/components/shared/Card";
import { Button } from "@/components/shared/Button";
import { Modal } from "@/components/shared/Modal";
import { Input } from "@/components/shared/Input";
import { ExtractionFailure, JobProgress } from "@/components/shared/ExtractionStatus";
import FileUpload from "@/components/shared/FileUpload";
import { cn } from "@/lib/utils";
import * as classesApi from "@/services/classes";
import type { CoursePolicyReplaceImpact } from "@/services/classes";
import type { CoursePolicySummary } from "@/services/coursePolicies";
import { coursePolicyReviewPath } from "@/lib/routes";
import { VerificationBadge } from "@/components/shared/VerificationBadge";
import { ApiError, isAiUnavailable } from "@/services/apiClient";
import { outcomeFromCpResult, useData } from "@/components/providers/DataProvider";
import { useClassPolicyJob } from "@/hooks/useClassPolicyJob";
import { CP_JOB_STEPS, cpJobResult } from "@/services/jobs";
import { CreatedAssessmentsList } from "./CreatedAssessmentsList";

interface CoursePolicyPanelProps {
  classId: string;
  className?: string;
  /** For the link to the review page */
  courseSlug: string;
  classSlug: string;
}

export function CoursePolicyPanel({
  classId,
  className: propClassName,
  courseSlug,
  classSlug,
}: CoursePolicyPanelProps) {
  const { classes } = useData();
  const router = useRouter();
  // "Enter manually" (T2.5): creating the empty course policy
  const [startingManual, setStartingManual] = useState(false);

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
  // The upload request itself (quick: it only queues the extraction)
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  // The upload was refused because Ollama is not running / the model is missing (HTTP 503)
  const [aiUnavailable, setAiUnavailable] = useState(false);

  // The background extraction job of this class. Also picks up a job that
  // was already running when the page was opened.
  const cpJob = useClassPolicyJob(classId || null);
  const jobFailed = cpJob.job?.status === "failed";
  // Set once the replace succeeds: the assessment cards created from the new CP
  const outcome = useMemo(() => {
    const result = cpJobResult(cpJob.job);
    return result ? outcomeFromCpResult(result) : null;
  }, [cpJob.job]);
  const extracting =
    uploading || (cpJob.jobId !== null && !outcome && !jobFailed && !cpJob.error);
  const extractionError = extracting
    ? null
    : uploadError ??
      (jobFailed
        ? cpJob.job?.error || "Course Policy extraction failed."
        : cpJob.error);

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

  // The job replaced the course policy (possibly while this page was not
  // even open on it): show the new one
  const replacedPolicyId = cpJobResult(cpJob.job)?.course_policy_id;
  useEffect(() => {
    if (!replacedPolicyId) return;
    let ignore = false;
    classesApi
      .listCoursePoliciesForClass(classId)
      .then((data) => {
        if (!ignore) {
          setError(null);
          setPolicy(data.length > 0 ? data[0] : null);
        }
      })
      .catch((err) => {
        if (!ignore) {
          setError(err instanceof ApiError ? err.message : "Failed to load course policy.");
        }
      });
    return () => {
      ignore = true;
    };
  }, [replacedPolicyId, classId]);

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
    setUploadError(null);
    setAiUnavailable(false);
    // A replace that already finished is history; one still running is shown
    if (!extracting) cpJob.forget();
    setUploadModalOpen(true);
  };

  // Step 3: Queue Extraction & Replace
  const handleExtractAndReplace = async () => {
    if (!fileToUpload) return;
    setUploading(true);
    setUploadError(null);
    setAiUnavailable(false);

    try {
      // The job is then followed by `cpJob`; when it succeeds the DataProvider
      // replaces the class's assessments with the cards created from the new CP
      await cpJob.start(fileToUpload);
    } catch (err) {
      setAiUnavailable(isAiUnavailable(err));
      setUploadError(
        err instanceof ApiError ? err.message : "Could not upload the Course Policy."
      );
    } finally {
      setUploading(false);
    }
  };

  const handleChooseAnotherFile = () => {
    setFileToUpload(null);
    setUploadError(null);
    setAiUnavailable(false);
    cpJob.forget();
  };

  const handleCloseUploadModal = () => {
    setUploadModalOpen(false);
    // Keep following a running job; a finished one has been seen
    if (!extracting) cpJob.forget();
  };

  const isVerified = policy?.review_status === "APPROVED";

  /** No policy yet: straight to choosing a file. With one, the replace warning comes first. */
  const handleUpload = () => {
    if (policy) {
      void handleInitiateReplace();
      return;
    }
    setFileToUpload(null);
    setUploadError(null);
    setAiUnavailable(false);
    if (!extracting) cpJob.forget();
    setUploadModalOpen(true);
  };

  /** "Enter manually" (T2.5, DEC-73): an empty course policy, filled in on the review page. */
  const handleEnterManually = async () => {
    setStartingManual(true);
    setError(null);
    try {
      await classesApi.createManualCoursePolicy(classId);
      cpJob.forget();
      router.push(coursePolicyReviewPath(courseSlug, classSlug));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not start the course policy.");
    } finally {
      setStartingManual(false);
    }
  };

  const manualButton = (
    <Button variant="outline" size="sm" onClick={() => void handleEnterManually()} disabled={startingManual} className="bg-white">
      {startingManual ? <Loader2 className="h-4 w-4 animate-spin" /> : <PencilLine className="h-4 w-4" />}
      Enter manually
    </Button>
  );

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

        {/* A verified course policy is locked: no replace until an admin unlocks it (DEC-52) */}
        {!isVerified && (
          <Button
            variant="primary"
            size="sm"
            onClick={handleUpload}
            disabled={extracting}
            className="gap-2 shrink-0 self-start sm:self-auto"
          >
            <UploadCloud className="h-4 w-4" />
            {policy ? "Replace course policy" : "Upload course policy"}
          </Button>
        )}
      </div>

      {/* A replace is running in the background (also after coming back to this page) */}
      {extracting && !uploadModalOpen && (
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-primary/20 bg-primary/5 p-3 text-sm text-foreground">
          <div className="flex items-center gap-2 min-w-0">
            <Loader2 className="h-4 w-4 shrink-0 animate-spin motion-reduce:animate-none text-primary" />
            <span className="truncate">
              Extracting the new course policy
              {cpJob.job?.status === "running" && cpJob.job.step ? ` — ${cpJob.job.step}` : "…"}
            </span>
          </div>
          <Button variant="outline" size="sm" onClick={() => setUploadModalOpen(true)} className="bg-white">
            View progress
          </Button>
        </div>
      )}

      {/* It failed while nobody was watching the dialog */}
      {extractionError && !uploadModalOpen && cpJob.jobId !== null && (
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          <div className="flex items-start gap-2 min-w-0">
            <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
            <span>
              {policy
                ? `Replacing the course policy failed: ${extractionError} Your existing class data was not modified or deleted.`
                : `Extracting the course policy failed: ${extractionError} Nothing was saved.`}
            </span>
          </div>
          {/* Shown until dismissed, also after a reload or in another browser (T2.5) */}
          <div className="flex flex-wrap items-center gap-2">
            {!isVerified && (
              <Button variant="outline" size="sm" onClick={handleUpload} className="bg-white">
                <UploadCloud className="h-4 w-4" />
                Upload again
              </Button>
            )}
            {!policy && manualButton}
            <Button variant="ghost" size="sm" onClick={() => void cpJob.dismiss()}>
              <X className="h-4 w-4" />
              Dismiss
            </Button>
          </div>
        </div>
      )}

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
                {!isVerified && <VerificationBadge verified={false} />}
              </div>
              <p className="text-xs text-slate-600">
                Uploaded {formatDate(policy.created_at)}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <div className="text-xs font-mono text-slate-500">
                Academic Year: {policy.academic_year}
              </div>
              {/* Verifying happens at the end of the review page (DEC-49); once
                  verified, the badge opens it read-only (DEC-52) */}
              {isVerified ? (
                <Link
                  href={coursePolicyReviewPath(courseSlug, classSlug)}
                  title="Open the verified course policy (read-only)"
                  className="rounded-full transition-opacity hover:opacity-80 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
                >
                  <VerificationBadge verified name={policy.reviewed_by_name} date={policy.reviewed_at} />
                </Link>
              ) : (
                <Link
                  href={coursePolicyReviewPath(courseSlug, classSlug)}
                  className={cn(
                    "inline-flex items-center justify-center gap-2 rounded-lg px-3 py-1.5 text-sm font-medium min-h-[36px]",
                    "border border-border/60 bg-white text-foreground hover:bg-secondary-bg hover:border-border",
                    "transition-colors duration-200 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
                  )}
                >
                  <ClipboardCheck className="h-4 w-4" />
                  Review course policy
                </Link>
              )}
            </div>
          </div>
        </div>
      ) : (
        <div className="py-6 text-center text-slate-500 text-sm space-y-3">
          <p>No Course Policy for this class yet. Upload its PDF, or enter it by hand on the review page.</p>
          <div className="flex flex-wrap items-center justify-center gap-2">
            <Button variant="primary" size="sm" onClick={handleUpload} disabled={extracting}>
              <UploadCloud className="h-4 w-4" />
              Upload course policy
            </Button>
            {manualButton}
          </div>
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
        onClose={handleCloseUploadModal}
        title="Replace Course Policy"
        subtitle={
          outcome
            ? "The course policy was replaced"
            : "The new file is extracted first; class data is deleted only if that succeeds"
        }
        size="md"
        footer={
          outcome ? (
            <Button variant="primary" onClick={handleCloseUploadModal}>
              Done
            </Button>
          ) : extracting ? (
            <Button variant="outline" onClick={handleCloseUploadModal}>
              Close
            </Button>
          ) : extractionError ? (
            <>
              <Button variant="outline" onClick={handleChooseAnotherFile}>
                Choose Another File
              </Button>
              {/* After a reload the browser no longer has the file: it must be chosen again */}
              {fileToUpload && (
                <Button variant="primary" onClick={handleExtractAndReplace}>
                  <RotateCcw className="h-4 w-4" />
                  Retry
                </Button>
              )}
            </>
          ) : (
            <>
              <Button variant="outline" onClick={handleCloseUploadModal}>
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
          <JobProgress
            icon={<FileText className="h-7 w-7 text-primary absolute" />}
            title="Extracting Course Policy"
            job={cpJob.job}
            fallbackSteps={CP_JOB_STEPS}
            elapsedSeconds={cpJob.elapsedSeconds}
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
