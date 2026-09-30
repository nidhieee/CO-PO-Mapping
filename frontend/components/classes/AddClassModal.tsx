"use client";

import { useState, useCallback, useEffect } from "react";
import { X, Plus, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";
import { Button } from "@/components/shared/Button";
import { ModalCloseButton } from "@/components/shared/ModalCloseButton";
import { CustomSelect } from "@/components/shared/CustomSelect";
import FileUpload from "@/components/shared/FileUpload";
import type { ClassEntry } from "@/types/classes";
import { useData } from "@/components/providers/DataProvider";
import { ApiError } from "@/services/apiClient";

interface AddClassModalProps {
  isOpen: boolean;
  onClose: () => void;
  onAdd: (newClass: ClassEntry, policyFile?: File | null) => Promise<void>;
  courseSlug: string;
  initialData?: ClassEntry | null;
}

const SEMESTER_OPTIONS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((s) => ({
  value: String(s),
  label: `Semester ${s}`,
}));

const ACADEMIC_YEAR_OPTIONS = [
  { value: "2024-25", label: "2024-25" },
  { value: "2023-24", label: "2023-24" },
  { value: "2025-26", label: "2025-26" },
];

const DIVISION_OPTIONS = ["A", "B", "C", "D"].map((d) => ({ value: d, label: d }));

const STREAM_OPTIONS = [
  { value: "BTech CE", label: "BTech CE" },
  { value: "BTech AIDS", label: "BTech AIDS" },
  { value: "MBA Tech", label: "MBA Tech" },
];

function generateSlug(name: string, year: string): string {
  return `${name.toLowerCase().replace(/\s+/g, "-")}-${year}`;
}

export function AddClassModal({
  isOpen,
  onClose,
  onAdd,
  courseSlug,
  initialData,
}: AddClassModalProps) {
  const { classes } = useData();
  const [className, setClassName] = useState("");
  const [strength, setStrength] = useState("");
  const [academicYear, setAcademicYear] = useState(ACADEMIC_YEAR_OPTIONS[0].value);
  const [semester, setSemester] = useState<string>("5");
  const [division, setDivision] = useState(DIVISION_OPTIONS[0].value);
  const [stream, setStream] = useState(STREAM_OPTIONS[0].value);
  const [policyFile, setPolicyFile] = useState<File | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});

  const resetForm = useCallback(() => {
    setClassName("");
    setStrength("");
    setAcademicYear(ACADEMIC_YEAR_OPTIONS[0].value);
    setSemester("5");
    setDivision(DIVISION_OPTIONS[0].value);
    setStream(STREAM_OPTIONS[0].value);
    setPolicyFile(null);
    setErrors({});
    setSubmitting(false);
  }, []);

  const handleClose = useCallback(() => {
    resetForm();
    onClose();
  }, [onClose, resetForm]);

  useEffect(() => {
    if (initialData && isOpen) {
      setClassName(initialData.class_name);
      setStrength(initialData.student_strength.toString());
      setAcademicYear(initialData.academic_year);
      setSemester(String(initialData.semester));
      setDivision(initialData.division || DIVISION_OPTIONS[0].value);
      setStream(
        STREAM_OPTIONS.map((s) => s.value).includes(initialData.branch)
          ? initialData.branch
          : STREAM_OPTIONS[0].value
      );
    } else if (!isOpen) {
      resetForm();
    }
  }, [initialData, isOpen, resetForm]);

  const validate = (): boolean => {
    const newErrors: Record<string, string> = {};
    if (!className.trim()) newErrors.className = "Class name is required.";
    if (strength && Number(strength) <= 0)
      newErrors.strength = "Enter a valid strength.";
    if (!academicYear) newErrors.academicYear = "Select an academic year.";
    if (!division) newErrors.division = "Select a division.";
    if (!stream) newErrors.stream = "Select a stream.";
    if (!initialData && !policyFile) newErrors.policyFile = "Course Policy is required.";
    setErrors(newErrors);
    return Object.keys(newErrors).length === 0;
  };

  const isFormValid =
    className.trim() && academicYear && division && stream && (initialData || policyFile);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!validate()) return;

    const courseData = classes[courseSlug];
    if (courseData) {
      const isDuplicate = courseData.classes.some(
        (c) =>
          c.class_name.trim().toLowerCase() === className.trim().toLowerCase() &&
          c.class_slug !== initialData?.class_slug
      );
      if (isDuplicate) {
        setErrors((prev) => ({
          ...prev,
          className: "A class with this name already exists in this course.",
        }));
        return;
      }
    }

    setSubmitting(true);
<<<<<<< HEAD
    await new Promise((r) => setTimeout(r, 600));
=======
>>>>>>> 29967e6e4e5292c56e7a9b8a526b455e81f04c5d

    const newClass: ClassEntry = {
      id: initialData?.id ?? "",
      course_id: initialData?.course_id ?? courseSlug,
      class_name: className.trim(),
      class_slug: initialData
        ? initialData.class_slug
        : generateSlug(className.trim(), academicYear),
      division,
      branch: stream,
      semester: Number(semester),
      student_strength: Number(strength),
      academic_year: academicYear,
      last_updated: new Date().toISOString().split("T")[0],
    };

    try {
      await onAdd(newClass, policyFile);
      handleClose();
    } catch (err) {
      setSubmitting(false);
      setErrors((prev) => ({
        ...prev,
        submit: err instanceof ApiError ? err.message : "Something went wrong. Please try again.",
      }));
    }
  };

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-[100] flex items-center justify-center">
      {/* Backdrop */}
      <div
        className="absolute inset-0 bg-black/40 backdrop-blur-sm animate-fade-in"
        onClick={handleClose}
        aria-hidden="true"
      />

      {/* Dialog */}
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Add new class"
        className="relative z-10 w-[min(95vw,600px)] rounded-2xl border border-border/40 bg-white shadow-xl animate-modal-in"
      >
        <div className="p-6">
          {/* Header */}
          <div className="mb-5 flex items-center justify-between">
            <h2 className="text-lg font-semibold text-foreground">
              {initialData ? "Edit Class" : "Add New Class"}
            </h2>
            <ModalCloseButton onClick={handleClose} />
          </div>

          {/* Form */}
          <form onSubmit={handleSubmit} className="space-y-4">
            {/* Class Name */}
            <div>
              <label
                htmlFor="add-class-name"
                className="mb-1.5 block text-sm font-medium text-foreground"
              >
                Class Name <span className="text-[#890000] ml-1 text-[13px] align-top">*</span>
              </label>
              <input
                id="add-class-name"
                type="text"
                value={className}
                onChange={(e) => {
                  setClassName(e.target.value);
                  if (!e.target.value.trim())
                    setErrors((p) => ({ ...p, className: "Class name is required." }));
                  else if (errors.className) setErrors((p) => ({ ...p, className: "" }));
                }}
                placeholder="e.g. TE-COMP-C"
                className={cn(
                  "w-full rounded-lg border bg-white px-3.5 py-2.5 text-sm text-foreground placeholder:text-border/70",
                  "transition-all duration-200 min-h-[44px]",
                  "focus:outline-none focus:ring-2 focus:ring-primary/20 focus:border-primary/50",
                  errors.className
                    ? "border-red-400 focus:ring-red-200"
                    : "border-border/60"
                )}
              />
              {errors.className && (
                <p className="mt-1 text-xs text-red-500">{errors.className}</p>
              )}
            </div>

            {/* Class Strength — plain number input, no slider */}
            <div>
              <label
                htmlFor="add-class-strength"
                className="mb-1.5 block text-sm font-medium text-foreground"
              >
                Class Strength <span className="text-[#890000] ml-1 text-[13px] align-top">*</span>
              </label>
              <input
                id="add-class-strength"
                type="number"
                min={1}
                value={strength}
                onChange={(e) => {
                  setStrength(e.target.value);
                  if (errors.strength) setErrors((p) => ({ ...p, strength: "" }));
                }}
                placeholder="e.g. 65"
                className={cn(
                  "w-full rounded-lg border bg-white px-3.5 py-2.5 text-sm text-foreground placeholder:text-border/70",
                  "transition-all duration-200 min-h-[44px]",
                  "[appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none",
                  "focus:outline-none focus:ring-2 focus:ring-primary/20 focus:border-primary/50",
                  errors.strength ? "border-red-400 focus:ring-red-200" : "border-border/60"
                )}
              />
              {errors.strength && (
                <p className="mt-1 text-xs text-red-500">{errors.strength}</p>
              )}
            </div>

            {/* Row 1: Academic Year and Stream */}
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              {/* Academic Year */}
              <CustomSelect
                id="add-class-year"
                label="Academic Year"
                required
                value={academicYear}
                onChange={(val) => {
                  setAcademicYear(val);
                  if (errors.academicYear) setErrors((p) => ({ ...p, academicYear: "" }));
                }}
                options={ACADEMIC_YEAR_OPTIONS}
                error={errors.academicYear}
              />

              {/* Stream */}
              <CustomSelect
                id="add-class-stream"
                label="Stream"
                required
                value={stream}
                onChange={(val) => {
                  setStream(val);
                  if (errors.stream) setErrors((p) => ({ ...p, stream: "" }));
                }}
                options={STREAM_OPTIONS}
                error={errors.stream}
              />
            </div>

            {/* Row 2: Semester and Division */}
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              {/* Semester */}
              <CustomSelect
                id="add-class-semester"
                label="Semester"
                required
                value={semester}
                onChange={(val) => setSemester(val)}
                options={SEMESTER_OPTIONS}
              />

              {/* Division */}
              <CustomSelect
                id="add-class-division"
                label="Division"
                required
                value={division}
                onChange={(val) => {
                  setDivision(val);
                  if (errors.division) setErrors((p) => ({ ...p, division: "" }));
                }}
                options={DIVISION_OPTIONS}
                error={errors.division}
              />
            </div>

            {/* Course Policy Upload (Only for New Classes) */}
            {!initialData && (
              <div>
                <FileUpload
                  label="Course Policy"
                  required
                  accept=".pdf"
                  file={policyFile}
                  error={errors.policyFile}
                  onChange={(file) => {
                    setPolicyFile(file);
                    if (!file)
                      setErrors((p) => ({ ...p, policyFile: "Course Policy is required." }));
                    else if (errors.policyFile) setErrors((p) => ({ ...p, policyFile: "" }));
                  }}
                />
                {errors.policyFile && (
                  <p className="mt-1 text-xs text-red-500">{errors.policyFile}</p>
                )}
              </div>
            )}

            {errors.submit && (
              <p className="text-xs text-red-500 font-medium">{errors.submit}</p>
            )}

            {/* Actions */}
            <div className="flex items-center justify-end gap-2 pt-3 border-t border-border/15 mt-2">
              <Button
                type="button"
                variant="cancel"
                size="sm"
                onClick={handleClose}
                disabled={submitting}
              >
                Cancel
              </Button>
              <Button
                type="submit"
                variant="primary"
                size="sm"
                disabled={submitting || !isFormValid}
              >
                {submitting ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin mr-2" />
                    {initialData ? "Saving Changes..." : "Adding..."}
                  </>
                ) : (
                  <>
                    {initialData ? (
                      "Save Changes"
                    ) : (
                      <>
                        <Plus className="h-4 w-4" />
                        Add Class
                      </>
                    )}
                  </>
                )}
              </Button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}
