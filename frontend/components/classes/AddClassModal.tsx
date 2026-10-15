"use client";

import { useState, useCallback, useEffect, useMemo } from "react";
import { useRouter } from "next/navigation";
import {
  FileText,
  Loader2,
  UploadCloud,
  ArrowRight,
  RotateCcw,
  PencilLine,
  X,
} from "lucide-react";
import { Button } from "@/components/shared/Button";
import { Modal, ModalError } from "@/components/shared/Modal";
import { Input } from "@/components/shared/Input";
import { ExtractionFailure, JobProgress } from "@/components/shared/ExtractionStatus";
import { CustomSelect } from "@/components/shared/CustomSelect";
import FileUpload from "@/components/shared/FileUpload";
import type { ClassEntry } from "@/types/classes";
import { outcomeFromCpResult, useData } from "@/components/providers/DataProvider";
import { useClassPolicyJob } from "@/hooks/useClassPolicyJob";
import { CP_JOB_STEPS, cpJobResult } from "@/services/jobs";
import { ApiError, isAiUnavailable } from "@/services/apiClient";
import { classPath, coursePolicyReviewPath } from "@/lib/routes";
import { createManualCoursePolicy } from "@/services/classes";
import { DisplayNameChoice } from "@/components/shared/DisplayNameChoice";
import { ABBREVIATION_MAX_LENGTH, type DisplayNameChoice as DisplayChoice } from "@/lib/displayName";
import { CreatedAssessmentsList } from "@/components/class-dashboard/CreatedAssessmentsList";

interface AddClassModalProps {
  isOpen: boolean;
  onClose: () => void;
  /** Course UUID, for API calls and client state. */
  courseId: string;
  /** The course's URL slug, for navigation only. */
  courseSlug: string;
  initialData?: ClassEntry | null;
  initialStep?: 1 | 2;
  onAdd?: (newClass: ClassEntry, policyFile?: File | null) => Promise<void>;
}

const SEMESTER_OPTIONS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((s) => ({
  value: String(s),
  label: `Semester ${s}`,
}));

const ACADEMIC_YEAR_OPTIONS = [
  { value: "2024-25", label: "2024-25" },
  { value: "2025-26", label: "2025-26" },
  { value: "2026-27", label: "2026-27" },
];

const DIVISION_OPTIONS = ["A", "B", "C", "D"].map((d) => ({ value: d, label: d }));

const STREAM_OPTIONS = [
  { value: "BTech CE", label: "BTech CE" },
  { value: "BTech AIDS", label: "BTech AIDS" },
  { value: "MBA Tech", label: "MBA Tech" },
];

export function AddClassModal({
  isOpen,
  onClose,
  courseId,
  courseSlug,
  initialData,
  initialStep = 1,
}: AddClassModalProps) {
  const router = useRouter();
  const { classes, createDraftClass, updateClass, deleteClass, refreshCourse } = useData();

  // Wizard state: 1 = Class details, 2 = Course policy
  const [step, setStep] = useState<1 | 2>(initialStep);
  const [draftClass, setDraftClass] = useState<ClassEntry | null>(null);

  // Step 1: Form state - all start EMPTY
  const [className, setClassName] = useState("");
  const [abbreviation, setAbbreviation] = useState("");
  const [displayName, setDisplayName] = useState<DisplayChoice>("full");
  const [strength, setStrength] = useState("");
  const [academicYear, setAcademicYear] = useState("");
  const [semester, setSemester] = useState("");
  const [division, setDivision] = useState("");
  const [stream, setStream] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [step1Submitting, setStep1Submitting] = useState(false);

  // Step 2: the upload request itself (quick: it only queues the extraction)
  const [policyFile, setPolicyFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  // The upload was refused because Ollama is not running / the model is missing (HTTP 503)
  const [aiUnavailable, setAiUnavailable] = useState(false);
  // "Enter manually" (T2.5): creating the empty course policy
  const [startingManual, setStartingManual] = useState(false);

  // Step 2: the background extraction job of this draft class. Also picks up
  // a job that was already running when the dialog was opened again.
  const cpJob = useClassPolicyJob(isOpen && step === 2 ? draftClass?.id ?? null : null);
  const jobFailed = cpJob.job?.status === "failed";
  // Set once extraction succeeds: the assessment cards created from the CP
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
        ? cpJob.job?.error || "Course Policy extraction failed. Please try again."
        : cpJob.error);

  const resetForm = useCallback(() => {
    setClassName("");
    setAbbreviation("");
    setDisplayName("full");
    setStrength("");
    setAcademicYear("");
    setSemester("");
    setDivision("");
    setStream("");
    setPolicyFile(null);
    setErrors({});
    setStep(1);
    setDraftClass(null);
    setUploading(false);
    setUploadError(null);
    setAiUnavailable(false);
  }, []);

  // Closing is always allowed: a running extraction continues in the background
  const handleClose = useCallback(() => {
    resetForm();
    onClose();
  }, [onClose, resetForm]);

  useEffect(() => {
    if (isOpen) {
      if (initialData) {
        setClassName(initialData.class_name || "");
        setAbbreviation(initialData.abbreviation || "");
        setDisplayName(initialData.display_name || "full");
        setStrength(initialData.student_strength ? String(initialData.student_strength) : "");
        setAcademicYear(initialData.academic_year || "");
        setSemester(initialData.semester ? String(initialData.semester) : "");
        setDivision(initialData.division || "");
        setStream(initialData.branch || "");

        if (initialData.setup_status === "draft" || initialStep === 2) {
          setDraftClass(initialData);
          setStep(initialStep === 1 ? 1 : 2);
        } else {
          setDraftClass(null);
          setStep(1);
        }
      } else {
        resetForm();
      }
    }
  }, [initialData, initialStep, isOpen, resetForm]);

  const validateStep1 = (): boolean => {
    const newErrors: Record<string, string> = {};
    if (!className.trim()) newErrors.className = "Full name is required.";
    if (!abbreviation.trim()) newErrors.abbreviation = "Abbreviation is required.";
    if (!academicYear) newErrors.academicYear = "Select an academic year.";
    if (!division) newErrors.division = "Select a division.";
    if (!stream) newErrors.stream = "Select a stream.";
    if (!semester) newErrors.semester = "Select a semester.";
    if (strength && (isNaN(Number(strength)) || Number(strength) <= 0)) {
      newErrors.strength = "Enter a valid positive student strength.";
    }
    setErrors(newErrors);
    return Object.keys(newErrors).length === 0;
  };

  const handleStep1Next = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!validateStep1()) return;

    // Check duplicate name within course
    const courseData = classes[courseId];
    if (courseData) {
      const isDuplicate = courseData.classes.some(
        (c) =>
          c.class_name.trim().toLowerCase() === className.trim().toLowerCase() &&
          c.id !== initialData?.id &&
          c.id !== draftClass?.id
      );
      if (isDuplicate) {
        setErrors((prev) => ({
          ...prev,
          className: "A class with this name already exists in this course.",
        }));
        return;
      }
    }

    // If editing an existing active class
    if (initialData && initialData.setup_status !== "draft") {
      setStep1Submitting(true);
      try {
        const updatedEntry: ClassEntry = {
          ...initialData,
          class_name: className.trim(),
          abbreviation: abbreviation.trim(),
          display_name: displayName,
          division,
          branch: stream,
          semester: Number(semester),
          student_strength: strength ? Number(strength) : 0,
          academic_year: academicYear,
        };
        await updateClass(courseId, updatedEntry);
        handleClose();
      } catch (err) {
        setErrors((prev) => ({
          ...prev,
          submit: err instanceof ApiError ? err.message : "Failed to update class.",
        }));
      } finally {
        setStep1Submitting(false);
      }
      return;
    }

    // If draftClass already exists (e.g. user went back to Step 1 from Step 2 to edit)
    if (draftClass) {
      setStep1Submitting(true);
      try {
        const updatedEntry: ClassEntry = {
          ...draftClass,
          class_name: className.trim(),
          abbreviation: abbreviation.trim(),
          display_name: displayName,
          division,
          branch: stream,
          semester: Number(semester),
          student_strength: strength ? Number(strength) : 0,
          academic_year: academicYear,
        };
        // The saved class carries the slug, which follows the abbreviation
        setDraftClass(await updateClass(courseId, updatedEntry));
        setStep(2);
      } catch (err) {
        setErrors((prev) => ({
          ...prev,
          submit: err instanceof ApiError ? err.message : "Failed to update draft class.",
        }));
      } finally {
        setStep1Submitting(false);
      }
      return;
    }

    // Creating new class: Step 1 creates class with setup_status='draft'
    setStep1Submitting(true);
    try {
      const draft = await createDraftClass(courseId, {
        class_name: className.trim(),
        abbreviation: abbreviation.trim(),
        display_name: displayName,
        division,
        branch: stream,
        semester: Number(semester),
        student_strength: strength ? Number(strength) : 0,
        academic_year: academicYear,
      });
      setDraftClass(draft);
      setStep(2);
    } catch (err) {
      setErrors((prev) => ({
        ...prev,
        submit: err instanceof ApiError ? err.message : "Failed to create class details.",
      }));
    } finally {
      setStep1Submitting(false);
    }
  };

  const handleSaveDraft = async () => {
    // If nothing is filled yet, simply close without saving
    const hasAnyInput = Boolean(
      className.trim() ||
      abbreviation.trim() ||
      strength.trim() ||
      academicYear.trim() ||
      semester.trim() ||
      division.trim() ||
      stream.trim()
    );
    if (!hasAnyInput) {
      handleClose();
      return;
    }

    // Require at least a class name to save a draft
    if (!className.trim()) {
      setErrors((prev) => ({
        ...prev,
        className: "Class name is required to save a draft.",
      }));
      return;
    }

    // A draft can be saved before an abbreviation is chosen
    const draftAbbreviation =
      abbreviation.trim() || className.trim().slice(0, ABBREVIATION_MAX_LENGTH);

    setStep1Submitting(true);
    try {
      if (draftClass) {
        await updateClass(courseId, {
          ...draftClass,
          class_name: className.trim(),
          abbreviation: draftAbbreviation,
          display_name: displayName,
          division: division || "",
          branch: stream || "",
          semester: semester ? Number(semester) : 1,
          student_strength: strength ? Number(strength) : 0,
          academic_year: academicYear || "",
        });
      } else {
        await createDraftClass(courseId, {
          class_name: className.trim(),
          abbreviation: draftAbbreviation,
          display_name: displayName,
          division: division || "",
          branch: stream || "",
          semester: semester ? Number(semester) : 1,
          student_strength: strength ? Number(strength) : 0,
          academic_year: academicYear || "",
        });
      }
      handleClose();
    } catch (err) {
      setErrors((prev) => ({
        ...prev,
        submit: err instanceof ApiError ? err.message : "Failed to save draft.",
      }));
    } finally {
      setStep1Submitting(false);
    }
  };

  const handleExtractAndFinish = async (fileToUpload?: File) => {
    const file = fileToUpload || policyFile;
    if (!file || !draftClass) return;

    setUploading(true);
    setUploadError(null);
    setAiUnavailable(false);

    try {
      // Queues the extraction; the job is then followed by `cpJob`. On success
      // the backend sets setup_status='active' and creates the CP's assessment cards.
      await cpJob.start(file);
    } catch (err) {
      setAiUnavailable(isAiUnavailable(err));
      setUploadError(
        err instanceof ApiError ? err.message : "Could not upload the Course Policy. Please try again."
      );
    } finally {
      setUploading(false);
    }
  };

  const handleChooseAnotherFile = () => {
    setPolicyFile(null);
    setUploadError(null);
    setAiUnavailable(false);
    cpJob.forget();
  };

  /** "Upload again": back to choosing a file (the failure stays on record until dismissed). */
  const handleUploadAgain = handleChooseAnotherFile;

  /** "Dismiss": the failure is not shown again, here or after a reload (T2.5). */
  const handleDismissFailure = async () => {
    setPolicyFile(null);
    setUploadError(null);
    setAiUnavailable(false);
    await cpJob.dismiss();
  };

  /** "Enter manually" (T2.5, DEC-73): an empty course policy, filled in on the review page; the class becomes active. */
  const handleEnterManually = async () => {
    if (!draftClass) return;
    setStartingManual(true);
    setUploadError(null);
    try {
      await createManualCoursePolicy(draftClass.id);
      const classSlug = draftClass.class_slug;
      cpJob.forget();
      await refreshCourse(courseId, draftClass.id).catch(() => {
        // The page reads the class again when it opens
      });
      resetForm();
      onClose();
      if (classSlug) router.push(coursePolicyReviewPath(courseSlug, classSlug));
    } catch (err) {
      setUploadError(err instanceof ApiError ? err.message : "Could not start the course policy.");
    } finally {
      setStartingManual(false);
    }
  };

  const handleOpenClass = () => {
    const classSlug = draftClass?.class_slug;
    cpJob.forget();
    resetForm();
    onClose();
    if (classSlug) router.push(classPath(courseSlug, classSlug));
  };

  const handleCancelDraft = async () => {
    if (draftClass) {
      try {
        await deleteClass(courseId, draftClass.id);
      } catch {
        // Discard failed or already removed
      }
    }
    handleClose();
  };

  const isEdit = Boolean(initialData && initialData.setup_status !== "draft");

  const title = isEdit ? "Edit Class" : "Add Class";
  const subtitle = isEdit
    ? "Update the class details"
    : step === 1
    ? "Step 1 of 2 · Enter the class details"
    : outcome
    ? "Step 2 of 2 · The class is active and ready for assessments"
    : "Step 2 of 2 · Upload the course policy to activate the class";

  const footer =
    step === 1 ? (
      <>
        {isEdit ? (
          <Button type="button" variant="outline" onClick={handleClose} disabled={step1Submitting}>
            Cancel
          </Button>
        ) : (
          <Button type="button" variant="outline" onClick={handleSaveDraft} disabled={step1Submitting}>
            Save draft
          </Button>
        )}
        <Button type="submit" variant="primary" disabled={step1Submitting} className="group">
          {step1Submitting ? (
            <>
              <Loader2 className="h-4 w-4 animate-spin" />
              Saving...
            </>
          ) : isEdit ? (
            "Save Changes"
          ) : (
            <>
              Next: Course Policy
              <ArrowRight className="h-4 w-4 transition-transform duration-200 ease-out group-hover:translate-x-1 motion-reduce:transform-none motion-reduce:transition-none" />
            </>
          )}
        </Button>
      </>
    ) : extracting ? (
      <Button type="button" variant="outline" onClick={handleClose}>
        Close
      </Button>
    ) : outcome ? (
      <Button type="button" variant="primary" onClick={handleOpenClass} className="group">
        Open class
        <ArrowRight className="h-4 w-4 transition-transform duration-200 ease-out group-hover:translate-x-1 motion-reduce:transform-none motion-reduce:transition-none" />
      </Button>
    ) : (
      <>
        <div className="mr-auto flex items-center gap-3">
          <Button type="button" variant="outline" onClick={() => setStep(1)}>
            Back
          </Button>
          <Button type="button" variant="ghost" onClick={handleCancelDraft} className="text-primary">
            Discard draft
          </Button>
        </div>
        {extractionError ? (
          <>
            {jobFailed && (
              <Button type="button" variant="ghost" onClick={() => void handleDismissFailure()}>
                <X className="h-4 w-4" />
                Dismiss
              </Button>
            )}
            <Button type="button" variant="outline" onClick={() => void handleEnterManually()} disabled={startingManual}>
              {startingManual ? <Loader2 className="h-4 w-4 animate-spin" /> : <PencilLine className="h-4 w-4" />}
              Enter manually
            </Button>
            <Button type="button" variant="outline" onClick={handleUploadAgain}>
              <UploadCloud className="h-4 w-4" />
              Upload again
            </Button>
            {/* After a reload the browser no longer has the file: it must be chosen again */}
            {policyFile && (
              <Button type="button" variant="primary" onClick={() => handleExtractAndFinish()}>
                <RotateCcw className="h-4 w-4" />
                Retry
              </Button>
            )}
          </>
        ) : (
          <>
          <Button type="button" variant="outline" onClick={() => void handleEnterManually()} disabled={startingManual}>
            {startingManual ? <Loader2 className="h-4 w-4 animate-spin" /> : <PencilLine className="h-4 w-4" />}
            Enter manually
          </Button>
          <Button
            type="button"
            variant="primary"
            disabled={!policyFile}
            onClick={() => handleExtractAndFinish()}
          >
            <UploadCloud className="h-4 w-4" />
            Extract &amp; Activate Class
          </Button>
          </>
        )}
      </>
    );

  return (
    <Modal
      isOpen={isOpen}
      onClose={handleClose}
      title={title}
      subtitle={subtitle}
      size="md"
      onSubmit={step === 1 ? handleStep1Next : undefined}
      footer={footer}
    >
      {/* STEP 1: CLASS DETAILS */}
      {step === 1 && (
        <>
          {errors.submit && <ModalError>{errors.submit}</ModalError>}

          <Input
            id="add-class-name"
            label="Full name"
            required
            placeholder="e.g. B.Tech CE Division A"
            value={className}
            onChange={(e) => {
              setClassName(e.target.value);
              if (errors.className) setErrors((prev) => ({ ...prev, className: "" }));
            }}
            error={errors.className || undefined}
          />

          <Input
            id="add-class-abbreviation"
            label="Abbreviation"
            required
            placeholder="e.g. A-S3"
            maxLength={ABBREVIATION_MAX_LENGTH}
            value={abbreviation}
            onChange={(e) => {
              setAbbreviation(e.target.value);
              if (errors.abbreviation) setErrors((prev) => ({ ...prev, abbreviation: "" }));
            }}
            error={errors.abbreviation || undefined}
          />

          <DisplayNameChoice name="class-display-name" value={displayName} onChange={setDisplayName} />

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <CustomSelect
                options={ACADEMIC_YEAR_OPTIONS}
                value={academicYear}
                onChange={(val) => {
                  setAcademicYear(val);
                  if (errors.academicYear) setErrors((prev) => ({ ...prev, academicYear: "" }));
                }}
                label="Academic Year"
                required
                placeholder="Select academic year"
                error={errors.academicYear}
              />
            </div>

            <div>
              <CustomSelect
                options={DIVISION_OPTIONS}
                value={division}
                onChange={(val) => {
                  setDivision(val);
                  if (errors.division) setErrors((prev) => ({ ...prev, division: "" }));
                }}
                label="Division"
                required
                placeholder="Select division"
                error={errors.division}
              />
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <CustomSelect
                options={STREAM_OPTIONS}
                value={stream}
                onChange={(val) => {
                  setStream(val);
                  if (errors.stream) setErrors((prev) => ({ ...prev, stream: "" }));
                }}
                label="Branch / Stream"
                required
                placeholder="Select branch / stream"
                error={errors.stream}
              />
            </div>

            <div>
              <CustomSelect
                options={SEMESTER_OPTIONS}
                value={semester}
                onChange={(val) => {
                  setSemester(val);
                  if (errors.semester) setErrors((prev) => ({ ...prev, semester: "" }));
                }}
                label="Semester"
                required
                placeholder="Select semester"
                error={errors.semester}
              />
            </div>
          </div>

          <Input
            id="add-class-strength"
            label="Student Strength (optional)"
            type="number"
            min="1"
            placeholder="e.g. 60"
            value={strength}
            onChange={(e) => {
              setStrength(e.target.value);
              if (errors.strength) setErrors((prev) => ({ ...prev, strength: "" }));
            }}
            error={errors.strength || undefined}
          />
        </>
      )}

      {/* STEP 2: COURSE POLICY UPLOAD & EXTRACTION */}
      {step === 2 &&
        (outcome ? (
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
          <>
            <ExtractionFailure
              title={aiUnavailable ? "AI service unavailable" : "Extraction Failed"}
              message={extractionError}
              note={
                aiUnavailable
                  ? "Your file is fine and nothing was saved. Fix the above, then press Retry."
                  : "Nothing was saved."
              }
            />
            <p className="text-xs text-gray-500">
              Class &ldquo;{draftClass?.class_name}&rdquo; remains in draft state until a Course Policy is
              extracted or entered manually. This failure stays listed until you dismiss it.
            </p>
          </>
        ) : (
          <>
            <div className="bg-slate-50 border border-slate-200 rounded-xl p-4 text-xs text-slate-600 space-y-1">
              <p className="font-semibold text-slate-800">
                Draft Class: {draftClass?.class_name} ({draftClass?.academic_year})
              </p>
              <p>
                Upload the Course Policy PDF for this class. Once extracted successfully, the class
                becomes active and ready for assessments. No PDF, or it cannot be read? Choose
                &ldquo;Enter manually&rdquo; and type it in on the review page.
              </p>
            </div>

            <FileUpload
              accept=".pdf"
              onChange={(file: File | null) => setPolicyFile(file)}
              file={policyFile}
              label="Upload Course Policy PDF"
              description="Upload the official Course Policy syllabus PDF (up to 25MB)"
            />
          </>
        ))}
    </Modal>
  );
}
