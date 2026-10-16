"use client";

import { Check, type LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";

export interface ReviewStep<Id extends string> {
  id: Id;
  label: string;
  icon: LucideIcon;
}

interface ReviewStepsProps<Id extends string> {
  steps: ReviewStep<Id>[];
  current: Id;
  /** Steps the teacher has confirmed ("Looks correct"): shown with a ✓ */
  confirmed: Id[];
  /** Errors and warnings of the checks, per step */
  counts: Record<Id, { errors: number; warnings: number }>;
  /** Verified and locked: no ✓ and no counts, the steps are only for reading */
  readOnly?: boolean;
  onSelect: (id: Id) => void;
}

/**
 * The step indicator of a review (course policy page, question paper modal):
 * number (✓ once confirmed), icon, label and the step's error / warning count.
 * Every step is clickable.
 */
export function ReviewSteps<Id extends string>({
  steps,
  current,
  confirmed,
  counts,
  readOnly = false,
  onSelect,
}: ReviewStepsProps<Id>) {
  return (
    <nav aria-label="Review steps">
      <ol className="flex flex-wrap items-center gap-y-2">
        {steps.map(({ id, label, icon: Icon }, index) => {
          const isCurrent = current === id;
          const done = !readOnly && confirmed.includes(id);
          const { errors, warnings } = counts[id];
          const count = errors + warnings;
          return (
            <li key={id} className="flex items-center">
              {index > 0 && <span aria-hidden className="mx-1 hidden h-px w-4 bg-border/60 sm:block lg:w-8" />}
              <button
                type="button"
                onClick={() => onSelect(id)}
                aria-current={isCurrent ? "step" : undefined}
                className={cn(
                  "inline-flex items-center gap-2 whitespace-nowrap rounded-full border px-3 py-1.5 text-sm font-medium transition-colors cursor-pointer",
                  "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary",
                  isCurrent
                    ? "border-primary bg-primary/5 text-primary"
                    : "border-border/40 bg-white text-muted-foreground hover:text-foreground"
                )}
              >
                <span
                  className={cn(
                    "inline-flex h-5 w-5 items-center justify-center rounded-full text-xs font-semibold",
                    done
                      ? "bg-verified text-white"
                      : isCurrent
                        ? "bg-primary text-white"
                        : "bg-secondary-bg text-slate-600"
                  )}
                >
                  {done ? <Check className="h-3 w-3" strokeWidth={3} /> : index + 1}
                </span>
                <Icon className="h-4 w-4" />
                {label}
                {done && <span className="sr-only">(confirmed)</span>}
                {count > 0 && !readOnly && (
                  <span
                    className={cn(
                      "inline-flex min-w-5 items-center justify-center rounded-full px-1.5 text-xs font-semibold",
                      errors ? "bg-red-100 text-red-700" : "bg-amber-100 text-amber-800"
                    )}
                    aria-label={`${errors} errors, ${warnings} warnings`}
                  >
                    {count}
                  </span>
                )}
              </button>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
