"use client";

import { useState } from "react";
import { AlertCircle, AlertTriangle, CheckCircle2, ChevronDown, Loader2 } from "lucide-react";
import type { ValidationIssue, ValidationReport } from "@/services/coursePolicies";
import { cn } from "@/lib/utils";

interface ValidationPanelProps {
  report: ValidationReport | null;
  loading: boolean;
  /** Opens the tab (and row) the issue is about */
  onSelect: (issue: ValidationIssue) => void;
}

/**
 * The checks run before "Mark as verified": errors (red) block verifying,
 * warnings (amber) do not. Collapsible; each line opens its tab.
 */
export function ValidationPanel({ report, loading, onSelect }: ValidationPanelProps) {
  const [open, setOpen] = useState(true);
  const errors = report?.errors ?? [];
  const warnings = report?.warnings ?? [];

  const summary = loading && !report
    ? "Checking…"
    : errors.length === 0 && warnings.length === 0
      ? "No problems found"
      : [
          errors.length ? `${errors.length} error${errors.length === 1 ? "" : "s"}` : null,
          warnings.length ? `${warnings.length} warning${warnings.length === 1 ? "" : "s"}` : null,
        ].filter(Boolean).join(" · ");

  const item = (issue: ValidationIssue, kind: "error" | "warning", index: number) => (
    // The index keeps the key unique: several issues can share code and ref (NEW-14)
    <li key={`${kind}-${issue.code}-${issue.ref?.id ?? "none"}-${index}`}>
      <button
        type="button"
        onClick={() => onSelect(issue)}
        className={cn(
          "flex w-full items-start gap-2 rounded-lg px-3 py-2 text-left text-sm cursor-pointer transition-colors",
          "focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-primary",
          kind === "error" ? "text-red-700 hover:bg-red-50" : "text-amber-800 hover:bg-amber-50"
        )}
      >
        {kind === "error" ? (
          <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
        ) : (
          <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
        )}
        <span>{issue.message}</span>
      </button>
    </li>
  );

  return (
    <section
      aria-label="Checks before verifying"
      className={cn(
        "rounded-xl border bg-white",
        errors.length ? "border-red-200" : warnings.length ? "border-amber-200" : "border-border/40"
      )}
    >
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary rounded-xl"
      >
        <span className="flex items-center gap-2 text-sm font-semibold text-foreground">
          {loading ? (
            <Loader2 className="h-4 w-4 animate-spin text-slate-400" />
          ) : errors.length ? (
            <AlertCircle className="h-4 w-4 text-red-600" />
          ) : warnings.length ? (
            <AlertTriangle className="h-4 w-4 text-amber-600" />
          ) : (
            <CheckCircle2 className="h-4 w-4 text-verified" />
          )}
          Checks before verifying
          <span className="font-normal text-muted-foreground">— {summary}</span>
        </span>
        <ChevronDown className={cn("h-4 w-4 text-slate-500 transition-transform", open && "rotate-180")} />
      </button>
      {open && (errors.length > 0 || warnings.length > 0) && (
        <div className="border-t border-border/20 px-1 py-2">
          {errors.length > 0 && <ul>{errors.map((e, i) => item(e, "error", i))}</ul>}
          {warnings.length > 0 && (
            <>
              {errors.length > 0 && (
                <p className="px-3 pt-2 pb-1 text-xs text-muted-foreground">Warnings do not stop verifying:</p>
              )}
              <ul>{warnings.map((w, i) => item(w, "warning", i))}</ul>
            </>
          )}
        </div>
      )}
    </section>
  );
}
