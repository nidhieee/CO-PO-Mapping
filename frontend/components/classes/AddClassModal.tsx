"use client";

import { useState, useCallback, useEffect, useRef } from "react";
import { useRouter } from "next/navigation";
import {
  FileText,
  Clock,
  CheckCircle2,
  AlertCircle,
  Loader2,
  UploadCloud,
  ArrowRight,
  RotateCcw,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { Button } from "@/components/shared/Button";
import { ModalCloseButton } from "@/components/shared/ModalCloseButton";
import { CustomSelect } from "@/components/shared/CustomSelect";
import FileUpload from "@/components/shared/FileUpload";
import type { ClassEntry } from "@/types/classes";
import { useData } from "@/components/providers/DataProvider";
import { ApiError } from "@/services/apiClient";
import { classPath } from "@/lib/routes";
import { DisplayNameChoice } from "@/components/shared/DisplayNameChoice";
import { ABBREVIATION_MAX_LENGTH, type DisplayNameChoice as DisplayChoice } from "@/lib/displayName";
import { CreatedAssessmentsList } from "@/components/class-dashboard/CreatedAssessmentsList";
import type { CreateFromPolicyOutcome } from "@/components/class-dashboard/AssessmentGrid";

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

const EXTRACTION_STEPS = [
  "Reading PDF",
  "Course details",
  "Course outcomes",
  "Program outcomes",
  "CO-PO mapping",
  "Assessment scheme",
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
  const { classes, createDraftClass, uploadClassPolicy, updateClass, deleteClass } = useData();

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

  // Step 2: Extraction state
  const [policyFile, setPolicyFile] = useState<File | null>(null);
  const [extracting, setExtracting] = useState(false);
  const [extractionError, setExtractionError] = useState<string | null>(null);
  // Set once extraction succeeds: the assessment cards created from the CP
  const [outcome, setOutcome] = useState<CreateFromPolicyOutcome | null>(null);
  const [currentStepIdx, setCurrentStepIdx] = useState(0);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const timerRef = useRef<NodeJS.Timeout | null>(null);
  const stepIntervalRef = useRef<NodeJS.Timeout | null>(null);

  // Lock page scrolling while modal is open, restore on close
  useEffect(() => {
    if (!isOpen) return;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = prevOverflow;
    };
  }, [isOpen]);

  // Navigation / close guard while extracting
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
    if (extracting) {
      setElapsedSeconds(0);
      setCurrentStepIdx(0);

      timerRef.current = setInterval(() => {
        setElapsedSeconds((s) => s + 1);
      }, 1000);

      // Sequence through steps without fake percentages
      stepIntervalRef.current = setInterval(() => {
        setCurrentStepIdx((idx) => {
          if (idx < EXTRACTION_STEPS.length - 1) {
            return idx + 1;
          }
          return idx;
        });
      }, 12000);
    } else {
      if (timerRef.current) clearInterval(timerRef.current);
      if (stepIntervalRef.current) clearInterval(stepIntervalRef.current);
    }

    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
      if (stepIntervalRef.current) clearInterval(stepIntervalRef.current);
    };
  }, [extracting]);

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
    setExtracting(false);
    setExtractionError(null);
    setOutcome(null);
    setElapsedSeconds(0);
  }, []);

  const handleClose = useCallback(() => {
    if (extracting) return; // Block closing while extracting
    resetForm();
    onClose();
  }, [extracting, onClose, resetForm]);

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

    setExtracting(true);
    setExtractionError(null);

    try {
      const result = await uploadClassPolicy(draftClass.id, file);
      // Success: backend sets setup_status='active' and creates the CP's assessment cards
      setExtracting(false);
      setOutcome(result);
    } catch (err) {
      setExtracting(false);
      setExtractionError(
        err instanceof ApiError ? err.message : "Course Policy extraction failed. Please try again."
      );
    }
  };

  const handleOpenClass = () => {
    const classSlug = draftClass?.class_slug;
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

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-[1000] flex items-center justify-center p-3 sm:p-4">
      {/* Backdrop */}
      <div
        className="fixed inset-0 bg-black/60 backdrop-blur-md animate-fade-in motion-reduce:animate-none"
        onClick={!extracting ? handleClose : undefined}
        aria-hidden="true"
      />

      {/* Dialog */}
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Add new class wizard"
        className="relative z-10 flex flex-col w-[min(95vw,640px)] max-h-[90vh] md:min-h-[600px] rounded-2xl border border-border/40 bg-white shadow-2xl animate-modal-in motion-reduce:animate-none overflow-hidden"
      >
        {/* Fixed Header */}
        <div className="shrink-0 px-6 py-5 border-b border-border/20 bg-white flex items-center justify-between">
          <div className="min-w-0 pr-4">
            <h2 className="text-lg sm:text-xl font-semibold text-foreground leading-snug break-words">
              {initialData && initialData.setup_status !== "draft"
                ? "Edit Class"
                : step === 1
                ? "Add New Class · Step 1 of 2"
                : "Course Policy · Step 2 of 2"}
            </h2>
            <p className="text-xs text-muted-foreground mt-0.5 line-clamp-1 sm:line-clamp-none">
              {step === 1
                ? "Enter the academic offering details"
                : outcome
                ? "The class is active and ready for assessments"
                : "Upload Course Policy PDF to extract CO-PO mapping and activate class"}
            </p>
          </div>
          <ModalCloseButton onClick={handleClose} disabled={extracting} />
        </div>

        {/* STEP 1: CLASS DETAILS */}
        {step === 1 && (
          <form onSubmit={handleStep1Next} className="flex flex-col flex-1 min-h-0">
            {/* Scrollable Body */}
            <div className="flex-1 overflow-y-auto overflow-x-hidden p-6 custom-scrollbar space-y-4">
              {errors.submit && (
                <div className="flex items-center gap-2 rounded-lg bg-red-50 p-3 text-sm text-red-700 border border-red-200">
                  <AlertCircle className="h-4 w-4 shrink-0" />
                  <span>{errors.submit}</span>
                </div>
              )}

              <div>
                <label htmlFor="add-class-name" className="mb-1 block text-sm font-medium text-foreground">
                  Full name <span className="text-red-500">*</span>
                </label>
                <input
                  id="add-class-name"
                  type="text"
                  placeholder="e.g. B.Tech CE Division A"
                  value={className}
                  onChange={(e) => {
                    setClassName(e.target.value);
                    if (errors.className) setErrors((prev) => ({ ...prev, className: "" }));
                  }}
                  className={cn(
                    "w-full rounded-xl border border-border/40 bg-background px-3.5 py-2.5 text-sm outline-none transition focus:border-primary/50 focus:ring-2 focus:ring-primary/20",
                    errors.className && "border-red-400 focus:border-red-500 focus:ring-red-200"
                  )}
                />
                {errors.className && <p className="mt-1 text-xs text-red-500">{errors.className}</p>}
              </div>

              <div>
                <label htmlFor="add-class-abbreviation" className="mb-1 block text-sm font-medium text-foreground">
                  Abbreviation <span className="text-red-500">*</span>
                </label>
                <input
                  id="add-class-abbreviation"
                  type="text"
                  placeholder="e.g. A-S3"
                  maxLength={ABBREVIATION_MAX_LENGTH}
                  value={abbreviation}
                  onChange={(e) => {
                    setAbbreviation(e.target.value);
                    if (errors.abbreviation) setErrors((prev) => ({ ...prev, abbreviation: "" }));
                  }}
                  className={cn(
                    "w-full rounded-xl border border-border/40 bg-background px-3.5 py-2.5 text-sm outline-none transition focus:border-primary/50 focus:ring-2 focus:ring-primary/20",
                    errors.abbreviation && "border-red-400 focus:border-red-500 focus:ring-red-200"
                  )}
                />
                {errors.abbreviation && <p className="mt-1 text-xs text-red-500">{errors.abbreviation}</p>}
              </div>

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

              <div>
                <label htmlFor="add-class-strength" className="mb-1 block text-sm font-medium text-foreground">
                  Student Strength <span className="text-muted-foreground text-xs">(optional)</span>
                </label>
                <input
                  id="add-class-strength"
                  type="number"
                  min="1"
                  placeholder="e.g. 60"
                  value={strength}
                  onChange={(e) => {
                    setStrength(e.target.value);
                    if (errors.strength) setErrors((prev) => ({ ...prev, strength: "" }));
                  }}
                  className={cn(
                    "w-full rounded-xl border border-border/40 bg-background px-3.5 py-2.5 text-sm outline-none transition focus:border-primary/50 focus:ring-2 focus:ring-primary/20",
                    errors.strength && "border-red-400 focus:border-red-500 focus:ring-red-200"
                  )}
                />
                {errors.strength && <p className="mt-1 text-xs text-red-500">{errors.strength}</p>}
              </div>
            </div>

            {/* Fixed Footer */}
            <div className="shrink-0 px-6 py-4 border-t border-border/20 bg-white flex justify-end gap-3">
              {initialData && initialData.setup_status !== "draft" ? (
                <Button type="button" variant="outline" onClick={handleClose}>
                  Cancel
                </Button>
              ) : (
                <Button
                  type="button"
                  variant="outline"
                  onClick={handleSaveDraft}
                  disabled={step1Submitting}
                >
                  Save draft
                </Button>
              )}
              <Button
                type="submit"
                variant="primary"
                disabled={step1Submitting}
                className="group gap-2 bg-[#890000] hover:bg-[#890000]/90 text-white min-w-[120px]"
              >
                {step1Submitting ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    <span>Saving...</span>
                  </>
                ) : initialData && initialData.setup_status !== "draft" ? (
                  <span>Save Changes</span>
                ) : (
                  <>
                    <span>Next: Course Policy</span>
                    <ArrowRight className="h-4 w-4 transition-transform duration-200 ease-out group-hover:translate-x-1.5 motion-reduce:transform-none motion-reduce:transition-none" />
                  </>
                )}
              </Button>
            </div>
          </form>
        )}

        {/* STEP 2: COURSE POLICY UPLOAD & EXTRACTION */}
        {step === 2 && (
          <div className="flex flex-col flex-1 min-h-0">
            {/* Scrollable Body */}
            <div className="flex-1 overflow-y-auto overflow-x-hidden p-6 custom-scrollbar">
              {outcome ? (
                /* Success: assessment cards created from the CP */
                <CreatedAssessmentsList created={outcome.created} warning={outcome.warning} />
              ) : extracting ? (
                /* Extracting Animation & Progress Screen */
                <div className="py-6 px-4 flex flex-col items-center text-center space-y-6">
                  <div className="relative flex items-center justify-center">
                    <div className="h-20 w-20 rounded-full border-4 border-primary/20 border-t-primary animate-spin motion-reduce:animate-none" />
                    <FileText className="h-8 w-8 text-primary absolute" />
                  </div>

                  <div className="space-y-2">
                    <h3 className="text-lg font-semibold text-foreground">
                      Extracting Course Policy
                    </h3>
                    <p className="text-sm font-medium text-amber-600 bg-amber-50 px-4 py-2 rounded-lg border border-amber-200 inline-block">
                      ⚠️ This can take up to a few minutes. Don&apos;t close or leave this tab.
                    </p>
                  </div>

                  {/* Sequential Steps List */}
                  <div className="w-full max-w-md bg-slate-50 border border-slate-200 rounded-xl p-4 text-left space-y-2.5">
                    {EXTRACTION_STEPS.map((stepName, idx) => {
                      const isDone = idx < currentStepIdx;
                      const isCurrent = idx === currentStepIdx;
                      return (
                        <div
                          key={stepName}
                          className={cn(
                            "flex items-center gap-3 text-sm py-1 px-2 rounded-lg transition-colors",
                            isCurrent && "bg-primary/10 text-primary font-medium",
                            isDone && "text-emerald-700",
                            !isDone && !isCurrent && "text-slate-400"
                          )}
                        >
                          {isDone ? (
                            <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
                          ) : isCurrent ? (
                            <Loader2 className="h-4 w-4 text-primary animate-spin motion-reduce:animate-none shrink-0" />
                          ) : (
                            <Clock className="h-4 w-4 text-slate-300 shrink-0" />
                          )}
                          <span>{stepName}</span>
                        </div>
                      );
                    })}
                  </div>

                  {/* Elapsed Timer */}
                  <div className="flex items-center gap-2 text-xs font-mono text-muted-foreground bg-slate-100 px-3 py-1.5 rounded-full">
                    <Clock className="h-3.5 w-3.5" />
                    <span>
                      Elapsed: {Math.floor(elapsedSeconds / 60)}:
                      {(elapsedSeconds % 60).toString().padStart(2, "0")}
                    </span>
                  </div>
                </div>
              ) : extractionError ? (
                /* Failure State */
                <div className="py-2 space-y-5">
                  <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-red-800 space-y-2">
                    <div className="flex items-center gap-2 font-semibold">
                      <AlertCircle className="h-5 w-5 text-red-600 shrink-0" />
                      <span>Extraction Failed</span>
                    </div>
                    <p className="text-sm text-red-700">{extractionError}</p>
                  </div>

                  <p className="text-xs text-muted-foreground">
                    Class &ldquo;{draftClass?.class_name}&rdquo; remains in draft state until a valid Course Policy is extracted.
                  </p>
                </div>
              ) : (
                /* Step 2 File Selection */
                <div className="space-y-5">
                  <div className="bg-slate-50 border border-slate-200 rounded-xl p-4 text-xs text-slate-600 space-y-1">
                    <p className="font-semibold text-slate-800">
                      Draft Class: {draftClass?.class_name} ({draftClass?.academic_year})
                    </p>
                    <p>
                      Upload the Course Policy PDF for this class. Once extracted successfully, the class becomes active and ready for assessments.
                    </p>
                  </div>

                  <FileUpload
                    accept=".pdf"
                    onChange={(file: File | null) => setPolicyFile(file)}
                    file={policyFile}
                    label="Upload Course Policy PDF"
                    description="Upload the official Course Policy syllabus PDF (up to 25MB)"
                  />
                </div>
              )}
            </div>

            {/* Step 2 Fixed Footer */}
            {!extracting && (
              <div className="shrink-0 px-6 py-4 border-t border-border/20 bg-white">
                {outcome ? (
                  <div className="flex justify-end">
                    <Button
                      type="button"
                      variant="primary"
                      onClick={handleOpenClass}
                      className="group gap-2 bg-[#890000] hover:bg-[#890000]/90 text-white"
                    >
                      <span>Open class</span>
                      <ArrowRight className="h-4 w-4 transition-transform duration-200 ease-out group-hover:translate-x-1.5 motion-reduce:transform-none motion-reduce:transition-none" />
                    </Button>
                  </div>
                ) : extractionError ? (
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="flex items-center gap-2">
                      <Button
                        type="button"
                        variant="outline"
                        onClick={() => setStep(1)}
                        className="gap-1.5"
                      >
                        Back
                      </Button>
                      <Button
                        type="button"
                        variant="outline"
                        onClick={handleCancelDraft}
                        className="text-red-600 hover:bg-red-50"
                      >
                        Cancel & Discard
                      </Button>
                    </div>
                    <div className="flex items-center gap-2">
                      <Button
                        type="button"
                        variant="outline"
                        onClick={() => {
                          setPolicyFile(null);
                          setExtractionError(null);
                        }}
                      >
                        Choose Another File
                      </Button>
                      <Button
                        type="button"
                        variant="primary"
                        onClick={() => handleExtractAndFinish()}
                        className="gap-2 bg-[#890000] hover:bg-[#890000]/90 text-white"
                      >
                        <RotateCcw className="h-4 w-4" />
                        <span>Retry Extraction</span>
                      </Button>
                    </div>
                  </div>
                ) : (
                  <div className="flex items-center justify-between gap-3">
                    <div className="flex items-center gap-2">
                      <Button
                        type="button"
                        variant="outline"
                        onClick={() => setStep(1)}
                        disabled={extracting}
                        className="gap-1.5"
                      >
                        Back
                      </Button>
                      <Button
                        type="button"
                        variant="ghost"
                        onClick={handleCancelDraft}
                        disabled={extracting}
                        className="text-slate-500 hover:text-red-600"
                      >
                        Discard Draft
                      </Button>
                    </div>
                    <Button
                      type="button"
                      variant="primary"
                      disabled={!policyFile || extracting}
                      onClick={() => handleExtractAndFinish()}
                      className="gap-2 bg-[#890000] hover:bg-[#890000]/90 text-white"
                    >
                      <UploadCloud className="h-4 w-4" />
                      <span>Extract & Activate Class</span>
                    </Button>
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
