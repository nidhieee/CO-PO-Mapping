"use client";

import { forwardRef, useEffect, useImperativeHandle, useState } from "react";
import { AlertCircle, Check, Info } from "lucide-react";
import type { AssessmentCardView, AssessmentCoMapEntry, OutcomeRead } from "@/services/coursePolicies";
import { ApiError } from "@/services/apiClient";
import { byOutcomeCode, cn } from "@/lib/utils";

export interface AssessmentCoGridHandle {
  savePending: () => Promise<boolean>;
  isDirty: () => boolean;
}

interface AssessmentCoGridProps {
  cards: AssessmentCardView[];
  cos: OutcomeRead[];
  /** The course policy's CO × assessment table; null when none was found */
  map: AssessmentCoMapEntry[] | null;
  /** Saves the whole table */
  onSave: (entries: AssessmentCoMapEntry[]) => Promise<void>;
  /** A verified (locked) course policy: values shown only */
  readOnly?: boolean;
  onDirtyChange?: (dirty: boolean) => void;
}

const sameSet = (a: string[], b: string[]) => a.length === b.length && a.every((x) => b.includes(x));

/**
 * "COs tested by each assessment" (M2.4): one row per card the scheme makes,
 * one column per CO, ticked where the course policy's "Assessments and
 * Mapping to Course Outcomes" table ticks it. No table: every CO starts
 * ticked. Edits stay pending until "Looks correct" saves the step.
 */
export const AssessmentCoGrid = forwardRef<AssessmentCoGridHandle, AssessmentCoGridProps>(
  function AssessmentCoGrid({ cards, cos, map, onSave, readOnly = false, onDirtyChange }, ref) {
    const [drafts, setDrafts] = useState<Record<string, string[]>>({});
    const [saving, setSaving] = useState(false);
    const [error, setError] = useState<string | null>(null);

    const sortedCos = [...cos].sort(byOutcomeCode);
    const allCodes = sortedCos.map((co) => co.code);
    const entryOf = (card: AssessmentCardView) => (map ?? []).find((e) => e.card === card.name) ?? null;
    const savedCodes = (card: AssessmentCardView) => {
      const entry = entryOf(card);
      return entry && entry.co_codes.length ? entry.co_codes : allCodes;
    };
    const codesOf = (card: AssessmentCardView) => drafts[card.name] ?? savedCodes(card);

    const dirty = cards.some((card) => card.name in drafts && !sameSet(drafts[card.name], savedCodes(card)));

    useEffect(() => {
      onDirtyChange?.(dirty);
    }, [dirty, onDirtyChange]);
    useEffect(() => () => onDirtyChange?.(false), [onDirtyChange]);

    useImperativeHandle(
      ref,
      () => ({
        savePending: async () => {
          if (!dirty) return true;
          const empty = cards.find((card) => codesOf(card).length === 0);
          if (empty) {
            setError(`Tick at least one CO for ${empty.name}.`);
            return false;
          }
          // The whole table: rows that are no card (the TEE, unmatched) stay as they are
          const cardNames = new Set(cards.map((c) => c.name));
          const kept = (map ?? []).filter((e) => !e.card || !cardNames.has(e.card));
          const rows = cards.map((card) => ({
            component: entryOf(card)?.component ?? card.name,
            scheme_index: card.scheme_index,
            card: card.name,
            co_codes: sortedCos.map((co) => co.code).filter((code) => codesOf(card).includes(code)),
          }));
          setSaving(true);
          setError(null);
          try {
            await onSave([...rows, ...kept]);
            setDrafts({});
            return true;
          } catch (err) {
            setError(err instanceof ApiError ? err.message : "Could not save the COs tested by each assessment.");
            return false;
          } finally {
            setSaving(false);
          }
        },
        isDirty: () => dirty,
      }),
      // eslint-disable-next-line react-hooks/exhaustive-deps
      [drafts, dirty, map, cards, cos, onSave]
    );

    const toggle = (card: AssessmentCardView, code: string) => {
      const current = codesOf(card);
      const next = current.includes(code) ? current.filter((c) => c !== code) : [...current, code];
      setError(null);
      setDrafts((d) => ({ ...d, [card.name]: next }));
    };

    if (cards.length === 0 || cos.length === 0) return null;

    const pages = [...new Set((map ?? []).map((e) => e.provenance?.page).filter((p) => p !== null && p !== undefined))];

    return (
      <section className="mt-6 space-y-3" aria-label="COs tested by each assessment">
        <div>
          <h3 className="font-heading text-base font-semibold text-foreground">COs tested by each assessment</h3>
          <p className="text-sm text-muted-foreground">
            {map
              ? `From the course policy's "Assessments and Mapping to Course Outcomes" table${pages.length ? ` (page ${pages.join(", ")})` : ""}. Assessments without a question paper test these COs.`
              : "Assessments without a question paper test these COs."}
          </p>
        </div>

        {!map && (
          <div className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800">
            <Info className="h-4 w-4 shrink-0 mt-0.5" />
            <span>Not found in the course policy; all COs assumed. Untick what each assessment does not test.</span>
          </div>
        )}

        {error && (
          <div role="alert" className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
            <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
        )}

        <div className="overflow-x-auto rounded-xl border border-border/40 bg-white">
          <table className="text-sm border-collapse">
            <thead>
              <tr className="bg-secondary-bg">
                <th className="sticky left-0 z-10 bg-secondary-bg px-3 py-2.5 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">
                  Assessment
                </th>
                {sortedCos.map((co) => (
                  <th
                    key={co.id}
                    title={co.description}
                    className="px-1 py-2.5 text-center text-xs font-semibold font-mono text-slate-600 min-w-12"
                  >
                    {co.code}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {cards.map((card) => {
                const codes = codesOf(card);
                return (
                  <tr key={card.name} className="border-t border-border/20">
                    <th scope="row" className="sticky left-0 z-10 bg-white px-3 py-1.5 text-left text-sm font-medium text-slate-700">
                      {card.name}
                    </th>
                    {sortedCos.map((co) => {
                      const on = codes.includes(co.code);
                      return (
                        <td key={co.id} className="p-1 text-center">
                          <button
                            type="button"
                            role="checkbox"
                            aria-checked={on}
                            aria-label={`${card.name} tests ${co.code}`}
                            disabled={readOnly || saving}
                            onClick={() => toggle(card, co.code)}
                            className={cn(
                              "inline-flex h-7 w-7 items-center justify-center rounded-md border transition-colors",
                              "focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-primary",
                              on ? "bg-primary border-transparent text-white" : "bg-white border-border/60 text-transparent",
                              readOnly ? "cursor-default" : "cursor-pointer hover:border-primary disabled:cursor-not-allowed"
                            )}
                          >
                            <Check className="h-4 w-4" />
                          </button>
                        </td>
                      );
                    })}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
    );
  }
);
