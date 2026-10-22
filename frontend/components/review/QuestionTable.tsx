"use client";

import { forwardRef, Fragment, useEffect, useImperativeHandle, useMemo, useRef, useState } from "react";
import {
  AlertCircle,
  ArrowDown,
  ArrowUp,
  Check,
  ChevronDown,
  CornerDownRight,
  Loader2,
  Pencil,
  Plus,
  RotateCcw,
  Trash2,
} from "lucide-react";
import { Button } from "@/components/shared/Button";
import { Modal } from "@/components/shared/Modal";
import { ApiError } from "@/services/apiClient";
import type { OutcomeRead } from "@/services/coursePolicies";
import type { QuestionFields, QuestionRead } from "@/services/questions";
import { cn } from "@/lib/utils";
import { formatMarks, leafMarks, orderQuestions } from "./questionPaper";

/** A row's values while it has unsaved changes (inputs are strings). */
interface Draft {
  question_no: string;
  question_text: string;
  max_marks: string;
  section: string;
  /** Bloom's levels as typed: "1, 3" (M3.3) */
  bloom: string;
  /** "" = top-level question */
  parent: string;
  co_ids: string[];
  /** Text fields shown as inputs (CO chips are always clickable) */
  editing: boolean;
}

export interface QuestionTableHandle {
  /** Saves every pending row; false if any row failed (its error stays under it). */
  savePending: () => Promise<boolean>;
}

interface QuestionTableProps {
  questions: QuestionRead[];
  /** The class's course policy COs: the only COs a question may have */
  cos: OutcomeRead[];
  readOnly: boolean;
  /** The row a check points at: scrolled to and outlined */
  focusId: string | null;
  onDirtyChange: (dirty: boolean) => void;
  /** Saves one row: `id` null adds a question; `coIds` null leaves the COs alone */
  onSaveRow: (id: string | null, fields: QuestionFields, coIds: string[] | null) => Promise<void>;
  /** Saves a saved question's CO tags at once (a chip click) and reloads the paper */
  onSaveCoTags: (id: string, coIds: string[]) => Promise<void>;
  onDelete: (id: string) => Promise<void>;
  /** Swaps the question's number with its previous / next sibling's (NEW-19) */
  onMove: (id: string, direction: "up" | "down") => Promise<void>;
}

const NEW_ROW = "__new__";
const LONG_TEXT = 140;

function draftOf(q: QuestionRead): Draft {
  return {
    question_no: q.question_no,
    question_text: q.question_text ?? "",
    max_marks: formatMarks(Number(q.max_marks)),
    section: q.section ?? "",
    bloom: (q.bloom_levels ?? []).join(", "),
    parent: q.parent_question_id ?? "",
    co_ids: [...q.co_ids],
    editing: false,
  };
}

/** "1, 3" -> [1, 3]; null when an entry is not a level from 1 to 6. */
function parseBloom(text: string): number[] | null {
  const parts = text.split(/[,\s]+/).filter(Boolean);
  const levels = parts.map(Number);
  if (levels.some((n) => !Number.isInteger(n) || n < 1 || n > 6)) return null;
  return [...new Set(levels)].sort((a, b) => a - b);
}

function sameSet(a: string[], b: string[]): boolean {
  return a.length === b.length && a.every((x) => b.includes(x));
}

function without<T>(record: Record<string, T>, key: string): Record<string, T> {
  const copy = { ...record };
  delete copy[key];
  return copy;
}

/** The fields of `draft` that differ from the saved question (all of them for a new row). */
function changedFields(draft: Draft, saved: QuestionRead | undefined): QuestionFields {
  const fields: QuestionFields = {};
  const text = draft.question_text.trim() || null;
  const section = draft.section.trim() || null;
  const parent = draft.parent || null;
  if (!saved || draft.question_no.trim() !== saved.question_no) fields.question_no = draft.question_no.trim();
  if (!saved || text !== (saved.question_text ?? null)) fields.question_text = text;
  if (!saved || Number(draft.max_marks) !== Number(saved.max_marks)) fields.max_marks = Number(draft.max_marks);
  if (!saved || section !== (saved.section ?? null)) fields.section = section;
  if (!saved || parent !== (saved.parent_question_id ?? null)) fields.parent_question_id = parent;
  const bloom = parseBloom(draft.bloom) ?? [];
  const savedBloom = saved?.bloom_levels ?? [];
  if (bloom.length !== savedBloom.length || bloom.some((n, i) => n !== savedBloom[i])) {
    if (saved || bloom.length) fields.bloom_levels = bloom.length ? bloom : null;
  }
  return fields;
}

function draftProblem(draft: Draft): string | null {
  if (!draft.question_no.trim()) return "Give the question a number.";
  const marks = Number(draft.max_marks);
  if (draft.max_marks.trim() === "" || !Number.isFinite(marks) || marks <= 0) return "Marks must be a number above 0.";
  if (parseBloom(draft.bloom) === null) return "Bloom's levels are numbers from 1 to 6, separated by commas.";
  return null;
}

/**
 * Step 1 of the question paper review: every question with its number, text
 * (expand / collapse), marks, section and COs; sub-parts indented under their
 * parent. Edits stay pending until "Looks correct, next" (`savePending`);
 * delete (after a confirm) and move up / down save at once.
 */
export const QuestionTable = forwardRef<QuestionTableHandle, QuestionTableProps>(function QuestionTable(
  { questions, cos, readOnly, focusId, onDirtyChange, onSaveRow, onSaveCoTags, onDelete, onMove },
  ref
) {
  const [drafts, setDrafts] = useState<Record<string, Draft>>({});
  // CO chips save at once: the tags shown while a save runs, and its state per row
  const [coShown, setCoShown] = useState<Record<string, string[]>>({});
  const [coState, setCoState] = useState<Record<string, "saving" | "saved">>({});
  const coRequest = useRef<Record<string, number>>({});
  const coTimers = useRef<Record<string, ReturnType<typeof setTimeout>>>({});
  useEffect(() => {
    const timers = coTimers.current;
    return () => Object.values(timers).forEach(clearTimeout);
  }, []);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const [busy, setBusy] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState<QuestionRead | null>(null);

  const byId = useMemo(() => new Map(questions.map((q) => [q.id, q])), [questions]);
  const ordered = useMemo(() => orderQuestions(questions), [questions]);
  // A question with sub-parts is scored through them (DEC-67): its marks are its leaves' sum
  const scoredMarks = useMemo(() => {
    const childIds = new Map(ordered.map((o) => [o.question.id, o.childIds]));
    const marks = new Map(questions.map((q) => [q.id, Number(q.max_marks)]));
    return new Map(questions.map((q) => [q.id, leafMarks(q.id, childIds, marks)]));
  }, [ordered, questions]);

  const isChanged = (key: string, draft: Draft) => {
    const saved = byId.get(key);
    if (!saved) return true;
    return Object.keys(changedFields(draft, saved)).length > 0 || !sameSet(draft.co_ids, saved.co_ids);
  };
  const dirty = Object.entries(drafts).some(([key, draft]) => isChanged(key, draft));
  useEffect(() => {
    onDirtyChange(dirty);
  }, [dirty, onDirtyChange]);
  useEffect(() => () => onDirtyChange(false), [onDirtyChange]);

  useEffect(() => {
    if (!focusId) return;
    document.getElementById(`qp-row-${focusId}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
  }, [focusId]);

  const update = (key: string, change: Partial<Draft>) =>
    setDrafts((d) => {
      const current = d[key] ?? (byId.get(key) ? draftOf(byId.get(key)!) : null);
      return current ? { ...d, [key]: { ...current, ...change } } : d;
    });

  const toggleCo = (key: string, coId: string) => {
    const saved = byId.get(key);
    const current = coShown[key] ?? drafts[key]?.co_ids ?? saved?.co_ids ?? [];
    const next = current.includes(coId) ? current.filter((c) => c !== coId) : [...current, coId];
    // A row not saved yet keeps its COs with the rest of the row
    if (!saved) {
      update(key, { co_ids: next });
      return;
    }
    void saveCoTags(key, current, next);
  };

  /** Optimistic: the chips change now, a spinner shows while saving, a ✓ when
   * saved; a failed save puts the previous tags back and shows the error. */
  const saveCoTags = async (key: string, previous: string[], next: string[]) => {
    const request = (coRequest.current[key] ?? 0) + 1;
    coRequest.current[key] = request;
    clearTimeout(coTimers.current[key]);
    setCoShown((s) => ({ ...s, [key]: next }));
    setCoState((s) => ({ ...s, [key]: "saving" }));
    setErrors((e) => without(e, key));
    if (drafts[key]) update(key, { co_ids: next });
    try {
      await onSaveCoTags(key, next);
      if (coRequest.current[key] !== request) return; // a later click owns the row now
      setCoShown((s) => without(s, key));
      setCoState((s) => ({ ...s, [key]: "saved" }));
      coTimers.current[key] = setTimeout(() => setCoState((s) => without(s, key)), 1500);
    } catch (err) {
      if (coRequest.current[key] !== request) return;
      setCoShown((s) => without(s, key));
      setCoState((s) => without(s, key));
      if (drafts[key]) update(key, { co_ids: previous });
      setErrors((e) => ({ ...e, [key]: err instanceof ApiError ? err.message : "Could not save the COs." }));
    }
  };

  const discard = (key: string) => {
    setDrafts((d) => without(d, key));
    setErrors((e) => without(e, key));
  };

  useImperativeHandle(
    ref,
    () => ({
      savePending: async () => {
        let allOk = true;
        const newErrors: Record<string, string> = {};
        // Existing rows first, then the new one
        const keys = [...Object.keys(drafts).filter((k) => k !== NEW_ROW), ...(NEW_ROW in drafts ? [NEW_ROW] : [])];
        for (const key of keys) {
          const draft = drafts[key];
          const saved = byId.get(key);
          if (key !== NEW_ROW && !isChanged(key, draft)) {
            setDrafts((d) => without(d, key));
            continue;
          }
          if (key === NEW_ROW && !draft.question_no.trim() && !draft.max_marks.trim() && !draft.question_text.trim()) {
            setDrafts((d) => without(d, key));
            continue;
          }
          const problem = draftProblem(draft);
          if (problem) {
            newErrors[key] = problem;
            allOk = false;
            continue;
          }
          try {
            const fields = changedFields(draft, saved);
            const coIds = saved && sameSet(draft.co_ids, saved.co_ids) ? null : draft.co_ids;
            await onSaveRow(saved ? key : null, fields, coIds);
            setDrafts((d) => without(d, key));
          } catch (err) {
            newErrors[key] = err instanceof ApiError ? err.message : "Could not save the question.";
            allOk = false;
          }
        }
        setErrors(newErrors);
        return allOk;
      },
    }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [drafts, byId, onSaveRow]
  );

  /**
   * Swaps the question's number with its previous / next sibling's (same
   * parent), sub-parts renamed with it; the paper is always in number order.
   */
  const move = async (id: string, direction: -1 | 1) => {
    setBusy(id);
    setErrors((e) => without(e, id));
    try {
      await onMove(id, direction === -1 ? "up" : "down");
    } catch (err) {
      setErrors((e) => ({ ...e, [id]: err instanceof ApiError ? err.message : "Could not move the question." }));
    } finally {
      setBusy(null);
    }
  };

  const remove = async (q: QuestionRead) => {
    setConfirmDelete(null);
    setBusy(q.id);
    setErrors((e) => without(e, q.id));
    try {
      await onDelete(q.id);
      discard(q.id);
    } catch (err) {
      setErrors((e) => ({ ...e, [q.id]: err instanceof ApiError ? err.message : `Could not delete ${q.question_no}.` }));
    } finally {
      setBusy(null);
    }
  };

  const addRow = () =>
    setDrafts((d) => ({
      ...d,
      [NEW_ROW]: {
        question_no: `Q${ordered.filter((o) => o.depth === 0).length + 1}`,
        question_text: "",
        max_marks: "",
        section: "",
        bloom: "",
        parent: "",
        co_ids: [],
        editing: true,
      },
    }));

  const inputClass =
    "w-full rounded-lg border border-border/60 bg-white px-2.5 py-1.5 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-primary/20 focus:border-primary/50";

  /** Questions that can be `key`'s parent: not itself and not one of its own sub-parts. */
  const parentOptions = (key: string) => {
    const blocked = new Set<string>([key]);
    let grew = true;
    while (grew) {
      grew = false;
      for (const q of questions) {
        if (q.parent_question_id && blocked.has(q.parent_question_id) && !blocked.has(q.id)) {
          blocked.add(q.id);
          grew = true;
        }
      }
    }
    return ordered.filter((o) => !blocked.has(o.question.id));
  };

  const coChips = (key: string, coIds: string[], editable: boolean) => {
    const shown = editable ? cos : cos.filter((co) => coIds.includes(co.id));
    if (shown.length === 0) return <span className="text-xs text-slate-400">—</span>;
    return (
      <div className="flex flex-wrap gap-1.5" role={editable ? "group" : undefined} aria-label="Course outcomes">
        {shown.map((co) => {
          const on = coIds.includes(co.id);
          return editable ? (
            <button
              key={co.id}
              type="button"
              aria-pressed={on}
              title={co.description}
              onClick={() => toggleCo(key, co.id)}
              className={cn(
                "rounded-full border px-2 py-0.5 text-xs font-semibold font-mono transition-colors cursor-pointer",
                "focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-primary",
                on
                  ? "border-primary bg-primary/10 text-primary"
                  : "border-border/50 bg-white text-slate-400 hover:text-slate-700 hover:border-border"
              )}
            >
              {co.code}
            </button>
          ) : (
            <span
              key={co.id}
              title={co.description}
              className="rounded-full border border-primary/40 bg-primary/5 px-2 py-0.5 text-xs font-semibold font-mono text-primary"
            >
              {co.code}
            </span>
          );
        })}
        {coState[key] === "saving" && (
          <span className="inline-flex items-center" role="status" aria-label="Saving the COs">
            <Loader2 className="h-3.5 w-3.5 animate-spin text-slate-400" />
          </span>
        )}
        {coState[key] === "saved" && (
          <span className="inline-flex items-center" role="status" aria-label="COs saved">
            <Check className="h-3.5 w-3.5 text-emerald-600" />
          </span>
        )}
      </div>
    );
  };

  const errorRow = (key: string, colSpan: number) =>
    errors[key] ? (
      <tr>
        <td colSpan={colSpan} className="px-3 pb-3 pt-0">
          <div role="alert" className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
            <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
            <span>{errors[key]}</span>
          </div>
        </td>
      </tr>
    ) : null;

  const colSpan = readOnly ? 6 : 8;

  const editorCells = (key: string, draft: Draft, depth: number) => (
    <>
      <td className="px-3 py-2 align-top w-36">
        <div className="space-y-1.5" style={{ paddingLeft: depth * 20 }}>
          <input
            aria-label="Question number"
            value={draft.question_no}
            onChange={(e) => update(key, { question_no: e.target.value })}
            className={cn(inputClass, "font-mono")}
            placeholder="Q1"
          />
          <select
            aria-label="Sub-part of"
            value={draft.parent}
            onChange={(e) => update(key, { parent: e.target.value })}
            className={cn(inputClass, "cursor-pointer text-xs")}
          >
            <option value="">Not a sub-part</option>
            {parentOptions(key).map((o) => (
              <option key={o.question.id} value={o.question.id}>
                Sub-part of {o.question.question_no}
              </option>
            ))}
          </select>
        </div>
      </td>
      <td className="px-3 py-2 align-top">
        <textarea
          aria-label="Question text"
          rows={3}
          value={draft.question_text}
          onChange={(e) => update(key, { question_text: e.target.value })}
          className={cn(inputClass, "resize-y min-h-[38px]")}
        />
      </td>
      <td className="px-3 py-2 align-top w-24">
        <input
          aria-label="Marks"
          type="number"
          min={0}
          step={0.5}
          value={draft.max_marks}
          onChange={(e) => update(key, { max_marks: e.target.value })}
          className={inputClass}
        />
      </td>
      <td className="px-3 py-2 align-top w-28">
        <input
          aria-label="Section"
          value={draft.section}
          onChange={(e) => update(key, { section: e.target.value })}
          className={inputClass}
          placeholder="A"
        />
      </td>
      <td className="px-3 py-2 align-top w-24">
        <input
          aria-label="Bloom's levels"
          value={draft.bloom}
          onChange={(e) => update(key, { bloom: e.target.value })}
          className={inputClass}
          placeholder="1, 3"
          title="Bloom's levels printed beside the question, 1-6, separated by commas"
        />
      </td>
    </>
  );

  return (
    <section className="space-y-3">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h3 className="text-base font-semibold text-foreground">Questions</h3>
          <p className="text-sm text-muted-foreground">
            {readOnly
              ? "The questions as verified."
              : "Check each question against the paper. Click a CO to tag or untag it; only this class's course policy COs can be used."}
          </p>
        </div>
        {!readOnly && (
          <Button variant="outline" size="sm" onClick={addRow} disabled={NEW_ROW in drafts} className="bg-white">
            <Plus className="h-4 w-4" />
            Add question
          </Button>
        )}
      </div>

      {!readOnly && cos.length === 0 && (
        <p className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800">
          <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
          The class&apos;s course policy has no COs, so no question can be tagged yet.
        </p>
      )}

      <div className="overflow-x-auto rounded-xl border border-border/40 bg-white">
        <table className="w-full text-sm">
          <thead className="bg-secondary-bg text-left text-xs font-semibold uppercase tracking-wide text-slate-500">
            <tr>
              {!readOnly && (
                <th className="px-2 py-2.5 w-16">
                  <span className="sr-only">Order</span>
                </th>
              )}
              <th className="px-3 py-2.5 w-36">Q. no.</th>
              <th className="px-3 py-2.5">Question</th>
              <th className="px-3 py-2.5 w-24">Marks</th>
              <th className="px-3 py-2.5 w-28">Section</th>
              <th className="px-3 py-2.5 w-24" title="Bloom's levels">BL</th>
              <th className="px-3 py-2.5 min-w-48">COs</th>
              {!readOnly && (
                <th className="px-3 py-2.5 w-28 text-right">
                  <span className="sr-only">Actions</span>
                </th>
              )}
            </tr>
          </thead>
          <tbody className="divide-y divide-border/20">
            {ordered.length === 0 && !(NEW_ROW in drafts) && (
              <tr>
                <td colSpan={colSpan} className="px-3 py-8 text-center text-slate-500">
                  <p>No questions yet.</p>
                  {!readOnly && (
                    <Button variant="outline" size="sm" className="mt-3 bg-white" onClick={addRow}>
                      <Plus className="h-4 w-4" />
                      Add question
                    </Button>
                  )}
                </td>
              </tr>
            )}
            {ordered.map(({ question: q, depth, childIds }) => {
              const draft = readOnly ? undefined : drafts[q.id];
              const editing = Boolean(draft?.editing);
              const coIds = coShown[q.id] ?? draft?.co_ids ?? q.co_ids;
              // A question with sub-parts is scored through them; any other needs a CO
              const untagged = childIds.length === 0 && coIds.length === 0;
              const changed = draft ? isChanged(q.id, draft) : false;
              const siblings = ordered.filter(
                (o) => (o.question.parent_question_id ?? null) === (q.parent_question_id ?? null)
              );
              const siblingIndex = siblings.findIndex((o) => o.question.id === q.id);
              const text = q.question_text ?? "";
              const long = text.length > LONG_TEXT;
              const open = expanded[q.id];
              return (
                <Fragment key={q.id}>
                  <tr
                    id={`qp-row-${q.id}`}
                    className={cn(
                      "transition-colors",
                      untagged && "bg-amber-50/70",
                      focusId === q.id && "bg-amber-50 outline-2 -outline-offset-2 outline-amber-400"
                    )}
                  >
                    {!readOnly && (
                      <td className="px-2 py-2 align-top">
                        <div className="flex flex-col items-center gap-0.5">
                          <button
                            type="button"
                            onClick={() => void move(q.id, -1)}
                            disabled={busy !== null || siblingIndex <= 0}
                            aria-label={`Move ${q.question_no} up`}
                            title={`Swap numbers with the question above`}
                            className="rounded p-1 text-slate-500 hover:bg-secondary-bg hover:text-foreground disabled:opacity-30 disabled:cursor-not-allowed cursor-pointer"
                          >
                            <ArrowUp className="h-3.5 w-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() => void move(q.id, 1)}
                            disabled={busy !== null || siblingIndex === siblings.length - 1}
                            aria-label={`Move ${q.question_no} down`}
                            title={`Swap numbers with the question below`}
                            className="rounded p-1 text-slate-500 hover:bg-secondary-bg hover:text-foreground disabled:opacity-30 disabled:cursor-not-allowed cursor-pointer"
                          >
                            <ArrowDown className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </td>
                    )}
                    {editing && draft ? (
                      editorCells(q.id, draft, depth)
                    ) : (
                      <>
                        <td className="px-3 py-2.5 align-top font-mono font-semibold text-slate-800 whitespace-nowrap">
                          <span className="inline-flex items-center gap-1.5" style={{ paddingLeft: depth * 20 }}>
                            {depth > 0 && <CornerDownRight className="h-3.5 w-3.5 text-slate-400" aria-label="Sub-part" />}
                            {draft?.question_no ?? q.question_no}
                          </span>
                        </td>
                        <td className="px-3 py-2.5 align-top text-slate-700">
                          {text ? (
                            <>
                              <p className={cn("whitespace-pre-line", long && !open && "line-clamp-2")}>{text}</p>
                              {long && (
                                <button
                                  type="button"
                                  onClick={() => setExpanded((e) => ({ ...e, [q.id]: !open }))}
                                  aria-expanded={open}
                                  className="mt-1 inline-flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-foreground cursor-pointer"
                                >
                                  <ChevronDown className={cn("h-3.5 w-3.5 transition-transform", open && "rotate-180")} />
                                  {open ? "Show less" : "Show all"}
                                </button>
                              )}
                            </>
                          ) : (
                            <span className="text-border">—</span>
                          )}
                        </td>
                        <td className="px-3 py-2.5 align-top text-slate-800 whitespace-nowrap">
                          {childIds.length > 0 ? (
                            <span className="text-slate-400" title="The sum of its sub-parts">
                              {formatMarks(scoredMarks.get(q.id))}
                            </span>
                          ) : (
                            formatMarks(Number(q.max_marks))
                          )}
                        </td>
                        <td className="px-3 py-2.5 align-top text-slate-600">
                          {q.section || <span className="text-border">—</span>}
                        </td>
                        <td className="px-3 py-2.5 align-top text-slate-600 whitespace-nowrap">
                          {childIds.length === 0 && q.bloom_levels?.length ? (
                            `BL ${q.bloom_levels.join(", ")}`
                          ) : (
                            <span className="text-border">—</span>
                          )}
                        </td>
                      </>
                    )}
                    <td className="px-3 py-2.5 align-top">
                      {childIds.length > 0 ? (
                        <span className="inline-flex items-center rounded-full bg-secondary-bg px-2 py-0.5 text-xs text-slate-400">
                          Scored via sub-parts
                        </span>
                      ) : (
                        <>
                          {coChips(q.id, coIds, !readOnly)}
                          {untagged && !readOnly && (
                            <p className="mt-1 text-xs font-medium text-amber-700">No CO yet</p>
                          )}
                        </>
                      )}
                    </td>
                    {!readOnly && (
                      <td className="px-3 py-2 align-top text-right">
                        <div className="flex justify-end gap-1">
                          {changed || editing ? (
                            <Button
                              variant="ghost"
                              size="sm"
                              onClick={() => discard(q.id)}
                              aria-label={`Undo changes to ${q.question_no}`}
                              title="Undo changes"
                            >
                              <RotateCcw className="h-4 w-4" />
                            </Button>
                          ) : null}
                          {!editing && (
                            <Button
                              variant="ghost"
                              size="sm"
                              onClick={() => update(q.id, { editing: true })}
                              aria-label={`Edit ${q.question_no}`}
                              title="Edit"
                            >
                              <Pencil className="h-4 w-4" />
                            </Button>
                          )}
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => setConfirmDelete(q)}
                            disabled={busy === q.id}
                            aria-label={`Delete ${q.question_no}`}
                            title="Delete"
                            className="text-primary hover:text-red-700"
                          >
                            {busy === q.id ? <Loader2 className="h-4 w-4 animate-spin" /> : <Trash2 className="h-4 w-4" />}
                          </Button>
                        </div>
                      </td>
                    )}
                  </tr>
                  {errorRow(q.id, colSpan)}
                </Fragment>
              );
            })}
            {!readOnly && drafts[NEW_ROW] && (
              <>
                <tr className="bg-primary/5">
                  <td className="px-2 py-2" />
                  {editorCells(NEW_ROW, drafts[NEW_ROW], 0)}
                  <td className="px-3 py-2.5 align-top">{coChips(NEW_ROW, drafts[NEW_ROW].co_ids, true)}</td>
                  <td className="px-3 py-2 align-top text-right">
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => discard(NEW_ROW)}
                      aria-label="Remove new question"
                      className="text-slate-500 hover:text-primary"
                    >
                      <Trash2 className="h-4 w-4" />
                    </Button>
                  </td>
                </tr>
                {errorRow(NEW_ROW, colSpan)}
              </>
            )}
          </tbody>
        </table>
      </div>

      <Modal
        isOpen={confirmDelete !== null}
        onClose={() => setConfirmDelete(null)}
        title={`Delete ${confirmDelete?.question_no ?? "question"}?`}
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
        <p className="text-sm text-gray-600">
          {confirmDelete?.question_no} and its COs will be removed from this question paper. Its sub-parts, if any,
          become separate questions.
        </p>
      </Modal>
    </section>
  );
});
