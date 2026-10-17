"use client";

import { forwardRef, useEffect, useImperativeHandle, useState } from "react";
import { AlertCircle, AlertTriangle, Info } from "lucide-react";
import { Input } from "@/components/shared/Input";
import { ApiError } from "@/services/apiClient";
import type { CoursePolicyDetails, CoursePolicyRead } from "@/services/coursePolicies";

type Field = "course_name" | "course_code" | "department" | "program" | "semester" | "credits" | "academic_year";

const FIELDS: { key: Field; label: string; placeholder?: string }[] = [
  { key: "course_name", label: "Course name" },
  { key: "course_code", label: "Course code" },
  { key: "department", label: "Department" },
  { key: "program", label: "Program" },
  { key: "semester", label: "Semester" },
  { key: "credits", label: "Credits", placeholder: "e.g. 4" },
  { key: "academic_year", label: "Academic year", placeholder: "e.g. 2025-26" },
];

function initialValues(policy: CoursePolicyRead): Record<Field, string> {
  return {
    course_name: policy.course_name ?? "",
    course_code: policy.course_code ?? "",
    department: policy.department ?? "",
    program: policy.program ?? "",
    semester: policy.semester ?? "",
    credits: policy.credits !== null && policy.credits !== undefined ? String(policy.credits) : "",
    academic_year: policy.academic_year_from_document ?? policy.academic_year ?? "",
  };
}

export interface CoursePolicyDetailsFormHandle {
  save: () => Promise<boolean>;
  isDirty: () => boolean;
}

interface CoursePolicyDetailsFormProps {
  policy: CoursePolicyRead;
  onSave: (fields: CoursePolicyDetails) => Promise<void>;
  onDirtyChange: (dirty: boolean) => void;
  /** The field a validation message points at (only the course code has one) */
  focusField?: Field | null;
  /** A verified (locked) course policy: fields are shown only */
  readOnly?: boolean;
}

/**
 * The Details tab: the course policy's own fields.
 * No Save buttons: edits stay pending until "Looks correct, next" is clicked.
 */
export const CoursePolicyDetailsForm = forwardRef<CoursePolicyDetailsFormHandle, CoursePolicyDetailsFormProps>(
  function CoursePolicyDetailsForm(
    { policy, onSave, onDirtyChange, focusField, readOnly = false },
    ref
  ) {
    const [values, setValues] = useState(() => initialValues(policy));
    const [saved, setSaved] = useState(() => initialValues(policy));
    const [error, setError] = useState<string | null>(null);
    // A 409 about one field (a course code already used by another course)
    const [fieldError, setFieldError] = useState<{ field: Field; message: string } | null>(null);
    const [takeFresh, setTakeFresh] = useState(false);

    // A reloaded policy (after any save on the page) becomes the new baseline;
    // fields being typed in keep their text
    const [seenPolicy, setSeenPolicy] = useState(policy);
    if (seenPolicy !== policy) {
      setSeenPolicy(policy);
      const fresh = initialValues(policy);
      if (takeFresh) {
        setTakeFresh(false);
        setValues(fresh);
      } else {
        setValues((current) =>
          Object.fromEntries(
            FIELDS.map(({ key }) => [key, current[key] !== saved[key] ? current[key] : fresh[key]])
          ) as Record<Field, string>
        );
      }
      setSaved(fresh);
    }

    const changed = FIELDS.filter(({ key }) => values[key] !== saved[key]).map(({ key }) => key);
    const dirty = changed.length > 0;
    useEffect(() => {
      onDirtyChange(dirty);
    }, [dirty, onDirtyChange]);
    useEffect(() => () => onDirtyChange(false), [onDirtyChange]);

    useEffect(() => {
      if (focusField) document.getElementById(`cp-${focusField}`)?.focus();
    }, [focusField]);

    useImperativeHandle(
      ref,
      () => ({
        save: async () => {
          if (!dirty) return true;
          const credits = values.credits.trim();
          if (changed.includes("credits") && credits !== "" && Number.isNaN(Number(credits))) {
            setError("Credits must be a number.");
            return false;
          }
          const fields: CoursePolicyDetails = {};
          for (const key of changed) {
            const text = values[key].trim();
            if (key === "credits") fields.credits = text === "" ? null : Number(text);
            else (fields as Record<string, unknown>)[key] = text === "" ? null : text;
          }
          setError(null);
          setFieldError(null);
          setTakeFresh(true);
          try {
            await onSave(fields);
            return true;
          } catch (err) {
            setTakeFresh(false);
            const field = err instanceof ApiError ? (err.details as { field?: string } | undefined)?.field : undefined;
            if (err instanceof ApiError && field && FIELDS.some(({ key }) => key === field)) {
              setFieldError({ field: field as Field, message: err.message });
            } else {
              setError(err instanceof ApiError ? err.message : "Could not save the details.");
            }
            return false;
          }
        },
        isDirty: () => dirty,
      }),
      [changed, dirty, onSave, values]
    );

    return (
      <section className="space-y-4">
        {policy.academic_year_updated && (
          <div role="status" className="flex items-start gap-2 rounded-lg border border-primary/20 bg-primary/5 px-3 py-2 text-sm text-primary">
            <Info className="h-4 w-4 shrink-0 mt-0.5" />
            <span>Academic year updated from the course policy: {policy.academic_year_updated}</span>
          </div>
        )}

        {policy.duplicate_code_warning && (
          <div role="status" className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800">
            <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5 text-amber-600" />
            <span>{policy.duplicate_code_warning}</span>
          </div>
        )}

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {FIELDS.map(({ key, label, placeholder }) => (
            <Input
              key={key}
              id={`cp-${key}`}
              label={label}
              value={values[key]}
              placeholder={placeholder}
              inputMode={key === "credits" ? "decimal" : undefined}
              readOnly={readOnly}
              className={readOnly ? "bg-secondary-bg text-slate-700" : undefined}
              error={fieldError?.field === key ? fieldError.message : undefined}
              onChange={(e) => {
                setValues((v) => ({ ...v, [key]: e.target.value }));
                if (fieldError?.field === key) setFieldError(null);
              }}
            />
          ))}
        </div>

        {error && (
          <div role="alert" className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
            <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
        )}

        {!readOnly && (
          <p className="flex items-start gap-2 text-xs text-muted-foreground">
            <Info className="h-3.5 w-3.5 shrink-0 mt-0.5" />
            Saving a new course name or code also renames the course everywhere.
          </p>
        )}
      </section>
    );
  }
);
