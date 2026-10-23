"use client";

import { useState } from "react";
import { ChevronDown, ChevronRight, FileText, Info, Loader2, Trash2 } from "lucide-react";
import { Button } from "@/components/shared/Button";
import { Modal } from "@/components/shared/Modal";
import { ApiError } from "@/services/apiClient";
import type { QuestionSetCell, QuestionSetsRead } from "@/services/questions";
import type { OutcomeRead } from "@/services/coursePolicies";
import { byOutcomeCode, cn } from "@/lib/utils";
import { formatMarks } from "./questionPaper";

interface QuestionSetsPanelProps {
  data: QuestionSetsRead;
  /** The class's course policy COs: the only COs a set may tag */
  cos?: OutcomeRead[];
  /** Verified: no removing, no CO edits */
  readOnly?: boolean;
  onRemove: (label: string) => Promise<void>;
  /** Saves one question's COs in a non-primary set (M2.5b) */
  onSetTags?: (label: string, questionNo: string, codes: string[]) => Promise<void>;
}

type MergedRow = {
  question_no: string;
  cells: Record<string, QuestionSetCell | null>;
  structure: Set<string>;
  co: Set<string>;
};

/**
 * Set A / B (M2.5): the sets of this question paper as chips (the primary is
 * the paper you edit below; others can be removed while it is not verified)
 * and a read-only comparison, one row per question number: marks and COs per
 * set; a structure difference is red (it blocks verifying), a CO difference
 * amber — information only: each student is scored with their own set's COs
 * (M2.5b), so another set's COs are clickable chips while not verified.
 */
export function QuestionSetsPanel({ data, cos = [], readOnly = false, onRemove, onSetTags }: QuestionSetsPanelProps) {
  const [open, setOpen] = useState(() => data.comparisons.some((c) => c.errors.length > 0 || c.notes.length > 0));
  const [savingTag, setSavingTag] = useState<string | null>(null);
  const [confirm, setConfirm] = useState<string | null>(null);
  const [removing, setRemoving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (data.sets.length < 2) return null;
  const labels = data.sets.map((s) => s.label);
  const primary = data.sets.find((s) => s.primary)?.label ?? labels[0];

  const merged = new Map<string, MergedRow>();
  for (const comparison of data.comparisons) {
    for (const row of comparison.rows) {
      const entry = merged.get(row.question_no) ?? { question_no: row.question_no, cells: {}, structure: new Set(), co: new Set() };
      Object.assign(entry.cells, row.cells);
      if (row.structure_mismatch) entry.structure.add(comparison.label);
      if (row.co_mismatch) entry.co.add(comparison.label);
      merged.set(row.question_no, entry);
    }
  }
  const rows = [...merged.values()];
  const errorCount = data.comparisons.reduce((n, c) => n + c.errors.length, 0);
  const noteCount = data.comparisons.reduce((n, c) => n + c.notes.length, 0);
  const notes = data.comparisons.flatMap((c) => c.notes);
  const codes = [...cos].sort(byOutcomeCode).map((co) => co.code);

  const toggleTag = async (label: string, questionNo: string, current: string[], code: string) => {
    if (!onSetTags) return;
    const next = current.includes(code) ? current.filter((c) => c !== code) : [...current, code];
    setSavingTag(`${label}:${questionNo}`);
    setError(null);
    try {
      await onSetTags(label, questionNo, next);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not save the set's COs.");
    } finally {
      setSavingTag(null);
    }
  };

  const remove = async (label: string) => {
    setRemoving(true);
    setError(null);
    try {
      await onRemove(label);
      setConfirm(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not remove the set.");
    } finally {
      setRemoving(false);
    }
  };

  return (
    <section aria-label="Question paper sets" className="mb-4 rounded-xl border border-border/40 bg-white">
      <div className="flex flex-wrap items-center gap-2 px-4 py-3">
        <span className="text-sm font-semibold text-foreground mr-1">Sets</span>
        {data.sets.map((s) => (
          <span
            key={s.label}
            className={cn(
              "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs",
              s.primary ? "border-primary/30 bg-primary/5 text-primary" : "border-border/60 bg-secondary-bg text-slate-700"
            )}
            title={s.filename ?? undefined}
          >
            <FileText className="h-3.5 w-3.5" />
            <span className="font-semibold">Set {s.label}</span>
            {s.filename && <span className="max-w-40 truncate text-slate-500">{s.filename}</span>}
            {s.primary ? (
              <span className="text-[11px] text-primary/80">· used for marks</span>
            ) : (
              !readOnly && (
                <button
                  type="button"
                  onClick={() => setConfirm(s.label)}
                  aria-label={`Remove Set ${s.label}`}
                  className="ml-0.5 rounded p-0.5 text-slate-500 hover:bg-red-50 hover:text-red-700 cursor-pointer"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              )
            )}
          </span>
        ))}
        <button
          type="button"
          onClick={() => setOpen((o) => !o)}
          className="ml-auto inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline cursor-pointer"
          aria-expanded={open}
        >
          {open ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
          Compare sets
          {errorCount > 0 && <span className="text-red-700">· {errorCount} difference{errorCount === 1 ? "" : "s"}</span>}
          {noteCount > 0 && <span className="text-amber-700">· {noteCount} CO difference{noteCount === 1 ? "" : "s"}</span>}
        </button>
      </div>

      {error && <p role="alert" className="px-4 pb-2 text-xs text-red-700">{error}</p>}

      {open && (
        <div className="border-t border-border/30 px-4 py-3 space-y-2">
          <p className="text-xs text-muted-foreground">
            Set {primary} is the paper you edit below. The other sets must have the same questions, marks and optional
            questions; their COs may differ — each student is scored with their own set&apos;s COs
            {!readOnly && onSetTags ? ", so check them here (click a CO to tag or untag it)" : ""}.
          </p>
          {notes.length > 0 && (
            <ul className="space-y-0.5 text-xs text-slate-600" aria-label="CO differences">
              {notes.map((note) => (
                <li key={note} className="flex items-start gap-1.5">
                  <Info className="h-3.5 w-3.5 shrink-0 mt-0.5 text-primary" />
                  {note}
                </li>
              ))}
            </ul>
          )}
          <div className="overflow-x-auto rounded-lg border border-border/40">
            <table className="text-sm border-collapse w-full">
              <thead>
                <tr className="bg-secondary-bg text-xs text-slate-500">
                  <th rowSpan={2} className="px-3 py-2 text-left font-semibold">Question</th>
                  {labels.map((label) => (
                    <th key={label} colSpan={2} className="px-3 pt-2 text-center font-semibold text-slate-700 border-l border-border/30">
                      Set {label}
                    </th>
                  ))}
                </tr>
                <tr className="bg-secondary-bg text-[11px] text-slate-500">
                  {labels.map((label) => [
                    <th key={`${label}-m`} className="px-2 pb-2 text-right font-medium border-l border-border/30">Marks</th>,
                    <th key={`${label}-c`} className="px-2 pb-2 text-left font-medium">COs</th>,
                  ])}
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.question_no} className="border-t border-border/20">
                    <td className="px-3 py-1.5 font-mono text-xs">{row.question_no}</td>
                    {labels.map((label) => {
                      const cell = row.cells[label];
                      const structural = row.structure.size > 0 && (label !== primary ? row.structure.has(label) : cell === null);
                      const coDiff = label !== primary && row.co.has(label);
                      return [
                        <td
                          key={`${label}-m`}
                          className={cn(
                            "px-2 py-1.5 text-right tabular-nums border-l border-border/30",
                            structural && "bg-red-50 text-red-700 font-semibold"
                          )}
                        >
                          {cell ? formatMarks(Number(cell.marks)) : "—"}
                        </td>,
                        <td
                          key={`${label}-c`}
                          className={cn(
                            "px-2 py-1.5 text-xs",
                            structural ? "bg-red-50 text-red-700" : coDiff ? "bg-amber-50 text-amber-800 font-semibold" : "text-slate-600"
                          )}
                        >
                          {!cell ? (
                            "not in this set"
                          ) : label !== primary && !readOnly && onSetTags && codes.length > 0 ? (
                            <span className="flex flex-wrap gap-1">
                              {codes.map((code) => {
                                const on = cell.co_codes.includes(code);
                                return (
                                  <button
                                    key={code}
                                    type="button"
                                    aria-pressed={on}
                                    disabled={savingTag !== null}
                                    onClick={() => void toggleTag(label, row.question_no, cell.co_codes, code)}
                                    className={cn(
                                      "rounded-full border px-1.5 py-0.5 font-mono text-[11px] transition-colors cursor-pointer disabled:cursor-wait",
                                      on ? "border-primary bg-primary text-white" : "border-border/60 bg-white text-slate-500 hover:border-primary"
                                    )}
                                  >
                                    {code}
                                  </button>
                                );
                              })}
                            </span>
                          ) : (
                            cell.co_codes.join(", ") || "—"
                          )}
                        </td>,
                      ];
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <Modal
        isOpen={confirm !== null}
        onClose={() => !removing && setConfirm(null)}
        title={`Remove Set ${confirm ?? ""}?`}
        size="sm"
        footer={
          <>
            <Button variant="outline" onClick={() => setConfirm(null)} disabled={removing}>
              Cancel
            </Button>
            <Button variant="danger" onClick={() => confirm && void remove(confirm)} disabled={removing} className="gap-2">
              {removing ? <Loader2 className="h-4 w-4 animate-spin motion-reduce:animate-none" /> : <Trash2 className="h-4 w-4" />}
              Remove
            </Button>
          </>
        }
      >
        <p className="text-sm text-muted-foreground">
          Set {confirm} is only kept for comparison; the question paper (Set {primary}) and its marks are not changed.
        </p>
      </Modal>
    </section>
  );
}
