"use client";

import { useState, useCallback, useEffect } from "react";
import { X, Plus, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";
import { Button } from "@/components/shared/Button";
import FileUpload from "@/components/FileUpload";
import type { ClassEntry } from "@/types/classes";

interface AddClassModalProps {
  isOpen: boolean;
  onClose: () => void;
  onAdd: (newClass: ClassEntry) => void;
  courseSlug: string;
  initialData?: ClassEntry | null;
}

const SEMESTER_OPTIONS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10];

const ACADEMIC_YEAR_OPTIONS = [
  "2024-25",
  "2023-24",
  "2025-26",
];

const STREAM_OPTIONS = [
  "BTech CE",
  "BTech AIDS",
  "MBA Tech",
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
  const [className, setClassName] = useState("");
  const [strength, setStrength] = useState("");
  const [academicYear, setAcademicYear] = useState(ACADEMIC_YEAR_OPTIONS[0]);
  const [semester, setSemester] = useState<number>(5);
  const [stream, setStream] = useState(STREAM_OPTIONS[0]);
  const [policyFile, setPolicyFile] = useState<File | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});

  const resetForm = useCallback(() => {
    setClassName("");
    setStrength("");
    setAcademicYear(ACADEMIC_YEAR_OPTIONS[0]);
    setSemester(5);
    setStream(STREAM_OPTIONS[0]);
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
      setSemester(initialData.semester);
      setStream(STREAM_OPTIONS.includes(initialData.branch) ? initialData.branch : STREAM_OPTIONS[0]);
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
    if (!stream) newErrors.stream = "Select a stream.";
    if (!policyFile) newErrors.policyFile = "Course Policy is required.";
    setErrors(newErrors);
    return Object.keys(newErrors).length === 0;
  };

  const isFormValid = className.trim() && academicYear && stream && policyFile;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!validate()) return;

    setSubmitting(true);

    // Simulate network delay
    await new Promise((r) => setTimeout(r, 600));

    const newClass: ClassEntry = {
      ...initialData,
      class_name: className.trim(),
      class_slug: initialData ? initialData.class_slug : generateSlug(className.trim(), academicYear),
      division: className.trim().split("-").pop()?.toUpperCase() || "A",
      branch: stream,
      semester,
      student_strength: Number(strength),
      academic_year: academicYear,
      last_updated: new Date().toISOString().split("T")[0],
    } as ClassEntry;

    onAdd(newClass);
    handleClose();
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
            <button
              onClick={handleClose}
              className="flex h-8 w-8 items-center justify-center rounded-full text-border transition-colors hover:bg-secondary-bg hover:text-foreground focus-visible:outline-2 focus-visible:outline-primary cursor-pointer"
              aria-label="Close dialog"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          {/* Form */}
          <form onSubmit={handleSubmit} className="space-y-4">
            {/* Class Name */}
            <div>
              <label
                htmlFor="add-class-name"
                className="mb-1.5 block text-sm font-medium text-foreground"
              >
                Class Name
              </label>
              <input
                id="add-class-name"
                type="text"
                value={className}
                onChange={(e) => {
                  setClassName(e.target.value);
                  if (!e.target.value.trim()) setErrors((p) => ({ ...p, className: "Class name is required." }));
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

            {/* Class Strength */}
            <div>
              <label
                htmlFor="add-class-strength"
                className="mb-1.5 block text-sm font-medium text-foreground"
              >
                Class Strength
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
                  "focus:outline-none focus:ring-2 focus:ring-primary/20 focus:border-primary/50",
                  errors.strength
                    ? "border-red-400 focus:ring-red-200"
                    : "border-border/60"
                )}
              />
              {errors.strength && (
                <p className="mt-1 text-xs text-red-500">{errors.strength}</p>
              )}
            </div>

            {/* Academic Year, Stream + Semester row */}
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              {/* Academic Year */}
              <div>
                <label
                  htmlFor="add-class-year"
                  className="mb-1.5 block text-sm font-medium text-foreground"
                >
                  Academic Year
                </label>
                <select
                  id="add-class-year"
                  value={academicYear}
                  onChange={(e) => {
                    setAcademicYear(e.target.value);
                    if (errors.academicYear) setErrors((p) => ({ ...p, academicYear: "" }));
                  }}
                  className={cn(
                    "w-full rounded-lg border bg-white px-3.5 py-2.5 text-sm text-foreground",
                    "transition-all duration-200 min-h-[44px] cursor-pointer appearance-none",
                    "focus:outline-none focus:ring-2 focus:ring-primary/20 focus:border-primary/50",
                    "bg-[url('data:image/svg+xml;charset=US-ASCII,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20width%3D%2216%22%20height%3D%2216%22%20viewBox%3D%220%200%2024%2024%22%20fill%3D%22none%22%20stroke%3D%22%23b1abab%22%20stroke-width%3D%222%22%3E%3Cpath%20d%3D%22m6%209%206%206%206-6%22%2F%3E%3C%2Fsvg%3E')] bg-[length:16px] bg-[right_12px_center] bg-no-repeat pr-10",
                    errors.academicYear
                      ? "border-red-400"
                      : "border-border/60"
                  )}
                >
                  {ACADEMIC_YEAR_OPTIONS.map((yr) => (
                    <option key={yr} value={yr}>
                      {yr}
                    </option>
                  ))}
                </select>
                {errors.academicYear && (
                  <p className="mt-1 text-xs text-red-500">
                    {errors.academicYear}
                  </p>
                )}
              </div>

              {/* Semester */}
              <div>
                <label
                  htmlFor="add-class-semester"
                  className="mb-1.5 block text-sm font-medium text-foreground"
                >
                  Semester
                </label>
                <select
                  id="add-class-semester"
                  value={semester}
                  onChange={(e) => setSemester(Number(e.target.value))}
                  className={cn(
                    "w-full rounded-lg border border-border/60 bg-white px-3.5 py-2.5 text-sm text-foreground",
                    "transition-all duration-200 min-h-[44px] cursor-pointer appearance-none",
                    "focus:outline-none focus:ring-2 focus:ring-primary/20 focus:border-primary/50",
                    "bg-[url('data:image/svg+xml;charset=US-ASCII,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20width%3D%2216%22%20height%3D%2216%22%20viewBox%3D%220%200%2024%2024%22%20fill%3D%22none%22%20stroke%3D%22%23b1abab%22%20stroke-width%3D%222%22%3E%3Cpath%20d%3D%22m6%209%206%206%206-6%22%2F%3E%3C%2Fsvg%3E')] bg-[length:16px] bg-[right_12px_center] bg-no-repeat pr-10"
                  )}
                >
                  {SEMESTER_OPTIONS.map((s) => (
                    <option key={s} value={s}>
                      Semester {s}
                    </option>
                  ))}
                </select>
              </div>

              {/* Stream */}
              <div>
                <label
                  htmlFor="add-class-stream"
                  className="mb-1.5 block text-sm font-medium text-foreground"
                >
                  Stream
                </label>
                <select
                  id="add-class-stream"
                  value={stream}
                  onChange={(e) => {
                    setStream(e.target.value);
                    if (errors.stream) setErrors((p) => ({ ...p, stream: "" }));
                  }}
                  className={cn(
                    "w-full rounded-lg border bg-white px-3.5 py-2.5 text-sm text-foreground",
                    "transition-all duration-200 min-h-[44px] cursor-pointer appearance-none",
                    "focus:outline-none focus:ring-2 focus:ring-primary/20 focus:border-primary/50",
                    "bg-[url('data:image/svg+xml;charset=US-ASCII,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20width%3D%2216%22%20height%3D%2216%22%20viewBox%3D%220%200%2024%2024%22%20fill%3D%22none%22%20stroke%3D%22%23b1abab%22%20stroke-width%3D%222%22%3E%3Cpath%20d%3D%22m6%209%206%206%206-6%22%2F%3E%3C%2Fsvg%3E')] bg-[length:16px] bg-[right_12px_center] bg-no-repeat pr-10",
                    errors.stream ? "border-red-400" : "border-border/60"
                  )}
                >
                  {STREAM_OPTIONS.map((s) => (
                    <option key={s} value={s}>
                      {s}
                    </option>
                  ))}
                </select>
                {errors.stream && (
                  <p className="mt-1 text-xs text-red-500">
                    {errors.stream}
                  </p>
                )}
              </div>
            </div>

            {/* Course Policy Upload */}
            <div>
              <FileUpload
                label="Course Policy *"
                accept=".pdf"
                file={policyFile}
                error={errors.policyFile}
                onChange={(file) => {
                  setPolicyFile(file);
                  if (!file) setErrors((p) => ({ ...p, policyFile: "Course Policy is required." }));
                  else if (errors.policyFile) setErrors((p) => ({ ...p, policyFile: "" }));
                }}
              />
              {errors.policyFile && (
                <p className="mt-1 text-xs text-red-500">{errors.policyFile}</p>
              )}
            </div>

            {/* Actions */}
            <div className="flex items-center justify-end gap-2 pt-3 border-t border-border/15 mt-2">
              <Button
                type="button"
                variant="ghost"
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
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Adding...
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
