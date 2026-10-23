"use client";

import { forwardRef, useEffect, useImperativeHandle, useState } from "react";
import { AlertCircle, Loader2, Minus, Plus } from "lucide-react";
import type { COPOMappingRead, OutcomeRead } from "@/services/coursePolicies";
import { ApiError } from "@/services/apiClient";
import { byOutcomeCode, cn } from "@/lib/utils";

export interface MappingGridHandle {
  savePending: () => Promise<boolean>;
  isDirty: () => boolean;
}

interface MappingGridProps {
  cos: OutcomeRead[];
  pos: OutcomeRead[];
  psos: OutcomeRead[];
  mappings: COPOMappingRead[];
  /** Saves one cell (strength 1–3, or null to clear) */
  onSet: (coId: string, target: { po_id?: string; pso_id?: string }, strength: number | null) => Promise<void>;
  /** A mapping cell id, CO id, PO id or PSO id a validation message points at */
  focusId?: string | null;
  /** A verified (locked) course policy: values shown only */
  readOnly?: boolean;
  onDirtyChange?: (dirty: boolean) => void;
}

/** + : empty → 1 → 2 → 3;  − : 3 → 2 → 1 → empty */
function stepped(strength: number | null, direction: 1 | -1): number | null {
  if (direction === 1) return strength === null ? 1 : Math.min(3, strength + 1);
  return strength === null || strength <= 1 ? null : strength - 1;
}

const STRENGTH_LABEL: Record<number, string> = { 1: "Low", 2: "Medium", 3: "High" };

const counterButton = cn(
  "inline-flex h-7 w-6 items-center justify-center rounded cursor-pointer transition-colors",
  "focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-primary",
  "disabled:cursor-not-allowed disabled:opacity-50"
);

const STRENGTH_CLASS: Record<number, string> = {
  1: "bg-strength-1 text-primary",
  2: "bg-strength-2 text-foreground",
  3: "bg-strength-3 text-white",
};

/**
 * The CO × (PO, PSO) grid. Each cell is a − n + counter (an empty cell
 * shows only +): + goes up to 3, − at 1 clears the cell.
 * Edits stay pending locally until saved when "Looks correct, next" is clicked.
 */
export const MappingGrid = forwardRef<MappingGridHandle, MappingGridProps>(
  function MappingGrid(
    { cos, pos, psos, mappings, onSet, focusId, readOnly = false, onDirtyChange },
    ref
  ) {
    // Cells modified locally: their pending value until saved
    const [drafts, setDrafts] = useState<Record<string, number | null>>({});
    const [saving, setSaving] = useState(false);
    const [error, setError] = useState<string | null>(null);

    // PO1, PO2 … PO10, then the PSOs, by number (NEW-17)
    const targets = [
      ...[...pos].sort(byOutcomeCode).map((o) => ({ ...o, field: "po_id" as const })),
      ...[...psos].sort(byOutcomeCode).map((o) => ({ ...o, field: "pso_id" as const })),
    ];
    const saved = new Map<string, COPOMappingRead>();
    for (const m of mappings) saved.set(`${m.co_id}:${m.po_id ?? m.pso_id}`, m);

    const dirty = Object.entries(drafts).some(([key, val]) => {
      const currentSaved = saved.get(key)?.strength ?? null;
      return val !== currentSaved;
    });

    useEffect(() => {
      onDirtyChange?.(dirty);
    }, [dirty, onDirtyChange]);
    useEffect(() => () => onDirtyChange?.(false), [onDirtyChange]);

    useEffect(() => {
      if (!focusId) return;
      document.getElementById(`review-cell-${focusId}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
    }, [focusId]);

    useImperativeHandle(
      ref,
      () => ({
        savePending: async () => {
          const keysToSave = Object.entries(drafts).filter(([key, val]) => {
            const currentSaved = saved.get(key)?.strength ?? null;
            return val !== currentSaved;
          });
          if (keysToSave.length === 0) return true;
          setSaving(true);
          setError(null);
          try {
            for (const [key, val] of keysToSave) {
              const [coId, targetId] = key.split(":");
              const target = targets.find((t) => t.id === targetId);
              if (!target) continue;
              await onSet(coId, { [target.field]: target.id }, val);
            }
            setDrafts({});
            return true;
          } catch (err) {
            setError(err instanceof ApiError ? err.message : "Could not save the mapping.");
            return false;
          } finally {
            setSaving(false);
          }
        },
        isDirty: () => dirty,
      }),
      // eslint-disable-next-line react-hooks/exhaustive-deps
      [drafts, dirty, onSet, mappings, pos, psos]
    );

    const change = (coId: string, target: (typeof targets)[number], direction: 1 | -1) => {
      const key = `${coId}:${target.id}`;
      const current = key in drafts ? drafts[key] : saved.get(key)?.strength ?? null;
      const value = stepped(current, direction);
      if (value === current) return;
      setError(null);
      setDrafts((d) => ({ ...d, [key]: value }));
    };

    if (cos.length === 0 || targets.length === 0) {
      return (
        <p className="rounded-xl border border-border/40 bg-white px-4 py-6 text-center text-sm text-slate-500">
          Add COs and POs / PSOs first; the grid then maps each CO to them.
        </p>
      );
    }

    return (
      <section className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-sm text-muted-foreground">
            {readOnly
              ? "The strength of each CO's link to each PO and PSO."
              : "Click + or − to change the strength. 1 Low · 2 Medium · 3 High."}
          </p>
          <div className="flex items-center gap-3 text-xs text-slate-600" aria-label="Legend">
            {[1, 2, 3].map((s) => (
              <span key={s} className="inline-flex items-center gap-1.5">
                <span className={cn("inline-flex h-5 w-5 items-center justify-center rounded font-semibold", STRENGTH_CLASS[s])}>
                  {s}
                </span>
                {STRENGTH_LABEL[s]}
              </span>
            ))}
          </div>
        </div>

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
                  CO
                </th>
                {targets.map((t) => (
                  <th
                    key={t.id}
                    id={`review-cell-${t.id}`}
                    title={t.description}
                    className={cn(
                      "px-1 py-2.5 text-center text-xs font-semibold font-mono text-slate-600 min-w-12",
                      t.field === "pso_id" && pos.length > 0 && t.id === psos[0]?.id && "border-l-2 border-border/40",
                      focusId === t.id && "bg-amber-100"
                    )}
                  >
                    {t.code}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {cos.map((co) => (
                <tr key={co.id} className="border-t border-border/20">
                  <th
                    scope="row"
                    id={`review-cell-${co.id}`}
                    title={co.description}
                    className={cn(
                      "sticky left-0 z-10 bg-white px-3 py-1.5 text-left font-mono text-xs font-semibold text-slate-700",
                      focusId === co.id && "bg-amber-100"
                    )}
                  >
                    {co.code}
                  </th>
                  {targets.map((t) => {
                    const key = `${co.id}:${t.id}`;
                    const cell = saved.get(key);
                    const isDraft = key in drafts;
                    const strength = isDraft ? drafts[key] : cell?.strength ?? null;
                    return (
                      <td
                        key={t.id}
                        className={cn(
                          "p-1 text-center",
                          t.field === "pso_id" && pos.length > 0 && t.id === psos[0]?.id && "border-l-2 border-border/40"
                        )}
                      >
                        <div
                          id={cell ? `review-cell-${cell.id}` : undefined}
                          role="group"
                          aria-label={`${co.code} → ${t.code}: ${strength ? `${strength} (${STRENGTH_LABEL[strength]})` : "not mapped"}`}
                          className={cn(
                            "relative inline-flex h-9 items-center justify-center gap-0.5 rounded-md border px-0.5 text-sm font-semibold",
                            strength ? cn(STRENGTH_CLASS[strength], "border-transparent") : "bg-white text-border border-border/40",
                            !readOnly && strength !== null ? "min-w-[5.25rem]" : "min-w-10",
                            cell && focusId === cell.id && "outline-2 outline-amber-400"
                          )}
                        >
                          {!readOnly && strength !== null && (
                            <button
                              type="button"
                              onClick={() => change(co.id, t, -1)}
                              disabled={saving}
                              aria-label={strength === 1 ? `Clear ${co.code} → ${t.code}` : `Lower ${co.code} → ${t.code} to ${strength - 1}`}
                              className={cn(counterButton, "hover:bg-black/10")}
                            >
                              <Minus className="h-3.5 w-3.5" />
                            </button>
                          )}
                          {(strength !== null || readOnly) && (
                            <span className="min-w-4 text-center tabular-nums">{strength ?? "–"}</span>
                          )}
                          {!readOnly && (
                            <button
                              type="button"
                              onClick={() => change(co.id, t, 1)}
                              disabled={saving || strength === 3}
                              aria-label={
                                strength === null
                                  ? `Map ${co.code} → ${t.code} at 1`
                                  : `Raise ${co.code} → ${t.code} to ${strength + 1}`
                              }
                              className={cn(
                                counterButton,
                                strength === null ? "text-slate-500 hover:bg-secondary-bg hover:text-primary" : "hover:bg-black/10",
                                strength === 3 && "invisible"
                              )}
                            >
                              <Plus className="h-3.5 w-3.5" />
                            </button>
                          )}
                          {saving && (
                            <Loader2 className="absolute -right-1 -top-1 h-3 w-3 animate-spin text-slate-500" />
                          )}
                        </div>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    );
  }
);
