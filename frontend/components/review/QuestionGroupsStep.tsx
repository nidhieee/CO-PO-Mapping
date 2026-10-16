"use client";

import { forwardRef, useEffect, useImperativeHandle, useMemo, useState } from "react";
import { AlertCircle, AlertTriangle, Check, CheckCircle2, Lightbulb, Loader2, Pencil, Plus, RotateCcw, Trash2, X } from "lucide-react";
import { Button } from "@/components/shared/Button";
import { Modal } from "@/components/shared/Modal";
import { ApiError } from "@/services/apiClient";
import type {
  QuestionGroupFields,
  QuestionGroupRead,
  QuestionGroupSuggestion,
  QuestionRead,
} from "@/services/questions";
import { cn } from "@/lib/utils";
import {
  formatMarks,
  leafMarks,
  memberText,
  orderQuestions,
  paperTotal,
  rangeText,
  type GroupRule,
} from "./questionPaper";

/** A group's values while it has unsaved changes. */
interface Draft {
  label: string;
  choose_count: string;
  question_ids: string[];
}

export interface QuestionGroupsStepHandle {
  /** Saves every pending group; false if any failed (its error stays on it). */
  savePending: () => Promise<boolean>;
}

interface QuestionGroupsStepProps {
  questions: QuestionRead[];
  groups: QuestionGroupRead[];
  /** Groups the extraction hints at (`GET …/question-groups/suggestions`): top-level questions only */
  suggested: QuestionGroupSuggestion[];
  /** The assessment's max marks (null: not set) */
  totalMarks: number | null;
  readOnly: boolean;
  /** The group a check points at: scrolled to and outlined */
  focusId: string | null;
  onDirtyChange: (dirty: boolean) => void;
  /** `id` null adds a group */
  onSave: (id: string | null, fields: QuestionGroupFields) => Promise<void>;
  onDelete: (id: string) => Promise<void>;
}

const NEW_PREFIX = "new:";

function without<T>(record: Record<string, T>, key: string): Record<string, T> {
  const copy = { ...record };
  delete copy[key];
  return copy;
}

function sameSet(a: string[], b: string[]): boolean {
  return a.length === b.length && a.every((x) => b.includes(x));
}

function draftOf(group: QuestionGroupRead): Draft {
  return { label: group.label, choose_count: String(group.choose_count), question_ids: [...group.question_ids] };
}

function draftProblem(draft: Draft): string | null {
  const n = draft.question_ids.length;
  const k = Number(draft.choose_count);
  if (!draft.label.trim()) return "Give the group a name.";
  if (n < 2) return "Pick at least 2 questions.";
  if (!Number.isInteger(k) || k < 1 || k > n - 1) return `Students answer any 1 to ${n - 1} of these ${n} questions.`;
  return null;
}

/**
 * Step 2 of the question paper review: optional groups ("attempt any k of
 * these questions") and the totals bar — compulsory marks plus the best k of
 * each group, against the assessment's max marks. Questions the extraction
 * marked as one choice are offered as a suggestion until a group exists.
 * Edits stay pending until "Looks correct" (`savePending`); delete saves at once.
 */
export const QuestionGroupsStep = forwardRef<QuestionGroupsStepHandle, QuestionGroupsStepProps>(
  function QuestionGroupsStep(
    { questions, groups, suggested, totalMarks, readOnly, focusId, onDirtyChange, onSave, onDelete },
    ref
  ) {
    const [drafts, setDrafts] = useState<Record<string, Draft>>({});
    const [errors, setErrors] = useState<Record<string, string>>({});
    const [busy, setBusy] = useState<string | null>(null);
    const [confirmDelete, setConfirmDelete] = useState<QuestionGroupRead | null>(null);
    const [newCount, setNewCount] = useState(0);
    // Suggestions: the k typed for each, and the ones dismissed
    const [suggestedK, setSuggestedK] = useState<Record<string, string>>({});
    const [dismissed, setDismissed] = useState<string[]>([]);

    const ordered = useMemo(() => orderQuestions(questions), [questions]);
    // Groups are made of whole (top-level) questions (DEC-68); a member counts its leaf sub-parts
    const topLevel = useMemo(() => ordered.filter((o) => o.depth === 0), [ordered]);
    const scoredMarks = useMemo(() => {
      const childIds = new Map(ordered.map((o) => [o.question.id, o.childIds]));
      const marks = new Map(questions.map((q) => [q.id, Number(q.max_marks)]));
      return new Map(questions.map((q) => [q.id, leafMarks(q.id, childIds, marks)]));
    }, [ordered, questions]);
    const savedById = useMemo(() => new Map(groups.map((g) => [g.id, g])), [groups]);

    const isChanged = (key: string, draft: Draft) => {
      const saved = savedById.get(key);
      if (!saved) return true;
      return (
        draft.label.trim() !== saved.label ||
        Number(draft.choose_count) !== saved.choose_count ||
        !sameSet(draft.question_ids, saved.question_ids)
      );
    };
    const dirty = Object.entries(drafts).some(([key, draft]) => isChanged(key, draft));
    useEffect(() => {
      onDirtyChange(dirty);
    }, [dirty, onDirtyChange]);
    useEffect(() => () => onDirtyChange(false), [onDirtyChange]);

    useEffect(() => {
      if (!focusId) return;
      document.getElementById(`qp-group-${focusId}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
    }, [focusId]);

    // The groups as they will be once saved: pending edits and new groups included
    const effective: GroupRule[] = useMemo(() => {
      const rules: GroupRule[] = groups.map((g) => {
        const d = drafts[g.id];
        return {
          key: g.id,
          label: d ? d.label.trim() || g.label : g.label,
          choose_count: d ? Number(d.choose_count) || 0 : g.choose_count,
          question_ids: d ? d.question_ids : g.question_ids,
        };
      });
      for (const [key, d] of Object.entries(drafts)) {
        if (key.startsWith(NEW_PREFIX)) {
          rules.push({ key, label: d.label.trim() || "New group", choose_count: Number(d.choose_count) || 0, question_ids: d.question_ids });
        }
      }
      return rules;
    }, [groups, drafts]);

    const totals = useMemo(
      () =>
        paperTotal(
          questions.map((q) => ({ ...q, max_marks: Number(q.max_marks) })),
          effective
        ),
      [questions, effective]
    );

    // A suggestion is gone once dismissed, or once one of its questions is in a group (saved or pending)
    const grouped = new Set(effective.flatMap((g) => g.question_ids));
    const suggestions = readOnly
      ? []
      : suggested
          .map((s) => ({ key: s.question_ids.join(","), questionIds: s.question_ids }))
          .filter((s) => !dismissed.includes(s.key) && !s.questionIds.some((id) => grouped.has(id)));

    useImperativeHandle(
      ref,
      () => ({
        savePending: async () => {
          let allOk = true;
          const newErrors: Record<string, string> = {};
          // Edited groups first (they may free questions a new group takes)
          const keys = [
            ...Object.keys(drafts).filter((k) => !k.startsWith(NEW_PREFIX)),
            ...Object.keys(drafts).filter((k) => k.startsWith(NEW_PREFIX)),
          ];
          for (const key of keys) {
            const draft = drafts[key];
            const saved = savedById.get(key);
            if (saved && !isChanged(key, draft)) {
              setDrafts((d) => without(d, key));
              continue;
            }
            const problem = draftProblem(draft);
            if (problem) {
              newErrors[key] = problem;
              allOk = false;
              continue;
            }
            const fields: QuestionGroupFields = {};
            if (!saved || draft.label.trim() !== saved.label) fields.label = draft.label.trim();
            if (!saved || Number(draft.choose_count) !== saved.choose_count) fields.choose_count = Number(draft.choose_count);
            if (!saved || !sameSet(draft.question_ids, saved.question_ids)) fields.question_ids = draft.question_ids;
            try {
              await onSave(saved ? key : null, fields);
              setDrafts((d) => without(d, key));
            } catch (err) {
              newErrors[key] = err instanceof ApiError ? err.message : "Could not save the group.";
              allOk = false;
            }
          }
          setErrors(newErrors);
          return allOk;
        },
      }),
      // eslint-disable-next-line react-hooks/exhaustive-deps
      [drafts, savedById, onSave]
    );

    const addDraft = (draft: Draft) => {
      const key = `${NEW_PREFIX}${newCount}`;
      setNewCount((n) => n + 1);
      setDrafts((d) => ({ ...d, [key]: draft }));
    };

    const discard = (key: string) => {
      setDrafts((d) => without(d, key));
      setErrors((e) => without(e, key));
    };

    const update = (key: string, change: Partial<Draft>) =>
      setDrafts((d) => (d[key] ? { ...d, [key]: { ...d[key], ...change } } : d));

    const remove = async (group: QuestionGroupRead) => {
      setConfirmDelete(null);
      setBusy(group.id);
      setErrors((e) => without(e, group.id));
      try {
        await onDelete(group.id);
        discard(group.id);
      } catch (err) {
        setErrors((e) => ({ ...e, [group.id]: err instanceof ApiError ? err.message : `Could not delete ${group.label}.` }));
      } finally {
        setBusy(null);
      }
    };

    /** Which group (other than `key`) already holds each question. */
    const takenBy = (key: string) => {
      const map = new Map<string, string>();
      for (const rule of effective) {
        if (rule.key === key) continue;
        for (const id of rule.question_ids) map.set(id, rule.label);
      }
      return map;
    };

    const inputClass =
      "rounded-lg border border-border/60 bg-white px-2.5 py-1.5 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-primary/20 focus:border-primary/50";

    const errorBox = (key: string) =>
      errors[key] ? (
        <div role="alert" className="mt-3 flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
          <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
          <span>{errors[key]}</span>
        </div>
      ) : null;

    const editor = (key: string, draft: Draft) => {
      const taken = takenBy(key);
      const n = draft.question_ids.length;
      return (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-3">
            <label className="flex items-center gap-2 text-sm text-slate-600">
              Name
              <input
                value={draft.label}
                onChange={(e) => update(key, { label: e.target.value })}
                className={cn(inputClass, "w-48")}
                placeholder="Q2–Q7"
              />
            </label>
            <label className="flex items-center gap-2 text-sm text-slate-600">
              Students answer any
              <input
                type="number"
                min={1}
                max={Math.max(1, n - 1)}
                value={draft.choose_count}
                onChange={(e) => update(key, { choose_count: e.target.value })}
                className={cn(inputClass, "w-20")}
                aria-label="How many to answer"
              />
              of {n}
            </label>
          </div>
          <div>
            <p className="mb-1.5 text-xs font-medium text-slate-500">
              Questions in this group (whole questions; each counts all its sub-parts)
            </p>
            <div className="flex flex-wrap gap-1.5" role="group" aria-label="Questions in this group">
              {topLevel.map(({ question: q }) => {
                const on = draft.question_ids.includes(q.id);
                const other = taken.get(q.id);
                return (
                  <button
                    key={q.id}
                    type="button"
                    aria-pressed={on}
                    disabled={Boolean(other)}
                    title={other ? `Already in ${other}` : `${formatMarks(scoredMarks.get(q.id))} marks`}
                    onClick={() =>
                      update(key, {
                        question_ids: on ? draft.question_ids.filter((id) => id !== q.id) : [...draft.question_ids, q.id],
                      })
                    }
                    className={cn(
                      "inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs font-semibold font-mono transition-colors cursor-pointer",
                      "focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-primary",
                      "disabled:cursor-not-allowed disabled:opacity-40",
                      on
                        ? "border-primary bg-primary text-white shadow-sm"
                        : "border-border/40 bg-secondary-bg text-slate-400 hover:text-slate-700 hover:border-border"
                    )}
                  >
                    {on && <Check className="h-3 w-3" strokeWidth={3} />}
                    {q.question_no}
                    <span className={cn("font-sans font-normal", on ? "text-white/80" : "text-slate-400")}>
                      {formatMarks(scoredMarks.get(q.id))}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      );
    };

    const matches = totalMarks !== null && Math.abs(totals.total - totalMarks) < 1e-9;

    return (
      <section className="space-y-5">
        {/* ── Totals bar ── */}
        <div
          role="status"
          className={cn(
            "flex flex-wrap items-center gap-x-4 gap-y-2 rounded-xl border px-4 py-3 text-sm",
            totalMarks === null
              ? "border-border/40 bg-white text-slate-600"
              : matches
                ? "border-verified/30 bg-verified-bg text-verified"
                : "border-amber-200 bg-amber-50 text-amber-800"
          )}
        >
          {totalMarks === null ? (
            <AlertTriangle className="h-4 w-4 shrink-0" />
          ) : matches ? (
            <CheckCircle2 className="h-4 w-4 shrink-0" />
          ) : (
            <AlertTriangle className="h-4 w-4 shrink-0" />
          )}
          <span>
            Compulsory <strong>{formatMarks(totals.compulsory)}</strong>
            {totals.groups.map((g) => (
              <span key={g.key}>
                {" + "}best {g.chooseCount} of {memberText(g.questionIds, ordered)} <strong>{formatMarks(g.best)}</strong>
              </span>
            ))}
            {" = "}
            <strong>{formatMarks(totals.total)}</strong> marks
          </span>
          <span className="sm:ml-auto">
            {totalMarks === null
              ? "This assessment has no max marks set."
              : matches
                ? `Matches the assessment's max marks (${formatMarks(totalMarks)}).`
                : `The assessment is out of ${formatMarks(totalMarks)}.`}
          </span>
        </div>

        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h3 className="text-base font-semibold text-foreground">Optional groups</h3>
            <p className="text-sm text-muted-foreground">
              Questions where students answer only some of them (&quot;attempt any 2 of Q2–Q5&quot;). Every
              other question is compulsory.
            </p>
          </div>
          {!readOnly && (
            <Button
              variant="outline"
              size="sm"
              className="bg-white"
              onClick={() => addDraft({ label: "", choose_count: "1", question_ids: [] })}
            >
              <Plus className="h-4 w-4" />
              Add group
            </Button>
          )}
        </div>

        {suggestions.map((s) => {
          const n = s.questionIds.length;
          const k = suggestedK[s.key] ?? "";
          const kValid = Number.isInteger(Number(k)) && Number(k) >= 1 && Number(k) <= n - 1;
          const range = rangeText(s.questionIds, topLevel);
          return (
            <div
              key={s.key}
              className="flex flex-wrap items-center gap-3 rounded-xl border border-dashed border-accent-blue/40 bg-accent-blue/5 px-4 py-3 text-sm text-slate-700"
            >
              <Lightbulb className="h-4 w-4 shrink-0 text-accent-blue" />
              <span>
                Suggested from the paper: <strong className="font-mono">{range}</strong> · any
              </span>
              <input
                type="number"
                min={1}
                max={n - 1}
                value={k}
                placeholder="?"
                onChange={(e) => setSuggestedK((m) => ({ ...m, [s.key]: e.target.value }))}
                className={cn(inputClass, "w-16")}
                aria-label={`How many of ${range} students answer`}
              />
              <span>of {n}</span>
              <div className="flex gap-2 sm:ml-auto">
                <Button
                  variant="primary"
                  size="sm"
                  disabled={!kValid}
                  title={kValid ? undefined : `Enter a number from 1 to ${n - 1}`}
                  onClick={() => addDraft({ label: range, choose_count: k, question_ids: s.questionIds })}
                >
                  <Plus className="h-4 w-4" />
                  Make it a group
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => setDismissed((list) => [...list, s.key])}
                  aria-label="Dismiss suggestion"
                >
                  <X className="h-4 w-4" />
                </Button>
              </div>
            </div>
          );
        })}

        {effective.length === 0 && suggestions.length === 0 && (
          <p className="rounded-xl border border-border/40 bg-white px-4 py-6 text-center text-sm text-slate-500">
            No optional groups: every question is compulsory.
          </p>
        )}

        <ul className="space-y-3">
          {groups.map((group) => {
            const draft = readOnly ? undefined : drafts[group.id];
            return (
              <li
                key={group.id}
                id={`qp-group-${group.id}`}
                className={cn(
                  "rounded-xl border border-border/40 bg-white p-4",
                  focusId === group.id && "outline-2 -outline-offset-2 outline-amber-400 bg-amber-50"
                )}
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  {draft ? (
                    <div className="flex-1 min-w-0">{editor(group.id, draft)}</div>
                  ) : (
                    <div className="min-w-0 space-y-2">
                      <p className="font-semibold text-foreground">
                        {group.label}
                        <span className="ml-2 font-normal text-slate-500">
                          any {group.choose_count} of {group.question_ids.length}
                        </span>
                      </p>
                      <div className="flex flex-wrap gap-1.5">
                        {group.question_nos.map((no) => (
                          <span
                            key={no}
                            className="rounded-full border border-border/50 bg-secondary-bg px-2.5 py-0.5 text-xs font-semibold font-mono text-slate-700"
                          >
                            {no}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}
                  {!readOnly && (
                    <div className="flex gap-1">
                      {draft ? (
                        <Button variant="ghost" size="sm" onClick={() => discard(group.id)} title="Undo changes" aria-label={`Undo changes to ${group.label}`}>
                          <RotateCcw className="h-4 w-4" />
                        </Button>
                      ) : (
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => setDrafts((d) => ({ ...d, [group.id]: draftOf(group) }))}
                          title="Edit"
                          aria-label={`Edit ${group.label}`}
                        >
                          <Pencil className="h-4 w-4" />
                        </Button>
                      )}
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => setConfirmDelete(group)}
                        disabled={busy === group.id}
                        title="Delete"
                        aria-label={`Delete ${group.label}`}
                        className="text-primary hover:text-red-700"
                      >
                        {busy === group.id ? <Loader2 className="h-4 w-4 animate-spin" /> : <Trash2 className="h-4 w-4" />}
                      </Button>
                    </div>
                  )}
                </div>
                {errorBox(group.id)}
              </li>
            );
          })}
          {!readOnly &&
            Object.entries(drafts)
              .filter(([key]) => key.startsWith(NEW_PREFIX))
              .map(([key, draft]) => (
                <li key={key} className="rounded-xl border border-primary/30 bg-primary/5 p-4">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="flex-1 min-w-0">{editor(key, draft)}</div>
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => discard(key)}
                      aria-label="Remove new group"
                      className="text-slate-500 hover:text-primary"
                    >
                      <Trash2 className="h-4 w-4" />
                    </Button>
                  </div>
                  {errorBox(key)}
                </li>
              ))}
        </ul>

        <Modal
          isOpen={confirmDelete !== null}
          onClose={() => setConfirmDelete(null)}
          title={`Delete ${confirmDelete?.label ?? "group"}?`}
          size="sm"
          footer={
            <>
              <Button variant="outline" onClick={() => setConfirmDelete(null)}>
                Cancel
              </Button>
              <Button variant="danger" onClick={() => confirmDelete && void remove(confirmDelete)}>
                <Trash2 className="h-4 w-4" />
                Delete
              </Button>
            </>
          }
        >
          <p className="text-sm text-gray-600">Its questions stay in the paper and become compulsory.</p>
        </Modal>
      </section>
    );
  }
);
