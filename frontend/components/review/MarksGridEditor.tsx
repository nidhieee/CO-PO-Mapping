"use client";

import { forwardRef, useEffect, useImperativeHandle, useMemo, useState, type KeyboardEvent } from "react";
import { AlertCircle, Loader2, Pencil, Plus, Trash2, UserPlus, X } from "lucide-react";
import { Button } from "@/components/shared/Button";
import { Modal } from "@/components/shared/Modal";
import { cn } from "@/lib/utils";
import { ApiError } from "@/services/apiClient";
import * as marksApi from "@/services/marksUploads";
import type { MarkValue, MarksCellError, MarksFinalRule, MarksGrid, MarksGridStudent } from "@/services/marksUploads";
import { formatMarks } from "./questionPaper";

export interface MarksGridEditorHandle {
  /** Saves every pending cell and student edit; false if anything failed (shown in red). */
  savePending: () => Promise<boolean>;
}

interface MarksGridEditorProps {
  assessmentId: string;
  grid: MarksGrid;
  /** Verified marks: plain read-only table */
  readOnly: boolean;
  filter: string;
  onDirtyChange: (dirty: boolean) => void;
  /** Something was saved (a pending save, an added or removed student): the parent reloads grid and checks */
  onSaved: (grid: MarksGrid) => void;
}

type Parsed = { ok: true; value: MarkValue } | { ok: false; message: string };

const cellKey = (studentId: string, questionId: string) => `${studentId}:${questionId}`;

function markText(value: MarkValue): string {
  return value === null ? "" : value === "AB" ? "AB" : formatMarks(value);
}

/** Same rules as the template and the API: blank, AB, or a number from 0 to max. */
function parseMark(raw: string, max: number): Parsed {
  const text = raw.trim();
  if (text === "") return { ok: true, value: null };
  if (text.toUpperCase() === "AB") return { ok: true, value: "AB" };
  const n = Number(text);
  if (!Number.isFinite(n)) return { ok: false, message: `"${text}" is not a mark. Enter a number, AB or leave it blank.` };
  if (n < 0) return { ok: false, message: `${formatMarks(n)} is less than 0.` };
  if (n > max) return { ok: false, message: `${formatMarks(n)} is more than ${formatMarks(max)}.` };
  return { ok: true, value: n };
}

/** Compulsory marks + best k of each optional group (a member = sum of its columns); blank and AB count 0. */
function finalOf(values: MarkValue[], rule: MarksFinalRule): number {
  const v = (i: number) => (typeof values[i] === "number" ? (values[i] as number) : 0);
  let total = rule.compulsory.reduce((sum, i) => sum + v(i), 0);
  for (const group of rule.groups) {
    const members = group.members.map((cols) => cols.reduce((sum, i) => sum + v(i), 0)).sort((a, b) => b - a);
    total += members.slice(0, group.choose_count).reduce((sum, m) => sum + m, 0);
  }
  return Math.round(total * 10000) / 10000;
}

interface StudentDraft {
  roll_no: string;
  name: string;
}

/**
 * Step 2 of the marks review (T2.4; editable before verification, T3.4,
 * DEC-83): students × questions. Click a cell to correct it (a number, AB, or
 * clear it); Tab / Enter move to the next cell, Shift+Tab back, Escape undoes
 * the cell. Wrong values show in red. Cell and name / roll no edits stay
 * pending until "Looks correct" (`savePending`); adding or removing a student
 * saves at once. Final follows the edits (best k per optional group).
 */
export const MarksGridEditor = forwardRef<MarksGridEditorHandle, MarksGridEditorProps>(function MarksGridEditor(
  { assessmentId, grid, readOnly, filter, onDirtyChange, onSaved },
  ref
) {
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [studentDrafts, setStudentDrafts] = useState<Record<string, StudentDraft>>({});
  // Several sets (M2.5b): the set each student wrote, changed here until saved
  const [setDrafts, setSetDrafts] = useState<Record<string, string>>({});
  const [serverErrors, setServerErrors] = useState<Record<string, string>>({});
  const [saveError, setSaveError] = useState<string | null>(null);
  const [active, setActive] = useState<string | null>(null);

  const [adding, setAdding] = useState<StudentDraft & { sap_id: string; set_label: string } | null>(null);
  const [addBusy, setAddBusy] = useState(false);
  const [addError, setAddError] = useState<string | null>(null);
  const [removing, setRemoving] = useState<MarksGridStudent | null>(null);
  const [removeBusy, setRemoveBusy] = useState(false);
  const [removeError, setRemoveError] = useState<string | null>(null);

  const questions = grid.questions;
  const sets = grid.sets ?? [];
  const hasSets = sets.length > 1;
  const shown = useMemo(() => {
    const needle = filter.trim().toLowerCase();
    if (!needle) return grid.students;
    return grid.students.filter(
      (s) => s.identifier.toLowerCase().includes(needle) || s.name.toLowerCase().includes(needle)
    );
  }, [grid.students, filter]);

  const dirty =
    Object.keys(edits).length > 0 || Object.keys(studentDrafts).length > 0 || Object.keys(setDrafts).length > 0;
  useEffect(() => {
    onDirtyChange(dirty);
  }, [dirty, onDirtyChange]);
  useEffect(() => () => onDirtyChange(false), [onDirtyChange]);

  const parsedEdit = (key: string, qIndex: number): Parsed | null =>
    key in edits ? parseMark(edits[key], questions[qIndex].max_marks) : null;

  /** The value a cell has now: its valid pending edit, else what is saved. */
  const currentValue = (s: MarksGridStudent, qIndex: number): MarkValue => {
    const parsed = parsedEdit(cellKey(s.id, questions[qIndex].id), qIndex);
    return parsed && parsed.ok ? parsed.value : s.marks[qIndex];
  };

  const invalidCount = Object.entries(edits).filter(([key, raw]) => {
    const qIndex = questions.findIndex((q) => key.endsWith(`:${q.id}`));
    return qIndex >= 0 && !parseMark(raw, questions[qIndex].max_marks).ok;
  }).length;

  const setEdit = (s: MarksGridStudent, qIndex: number, raw: string) => {
    const key = cellKey(s.id, questions[qIndex].id);
    setServerErrors((e) => {
      if (!(key in e)) return e;
      const copy = { ...e };
      delete copy[key];
      return copy;
    });
    setEdits((current) => {
      const copy = { ...current };
      const parsed = parseMark(raw, questions[qIndex].max_marks);
      // Back to what is saved: nothing pending
      if (parsed.ok && markText(parsed.value) === markText(s.marks[qIndex])) delete copy[key];
      else copy[key] = raw;
      return copy;
    });
  };

  /** The cells in the order Tab / Enter walk them (rows of the shown students). */
  const order = useMemo(
    () => shown.flatMap((s) => questions.map((q) => cellKey(s.id, q.id))),
    [shown, questions]
  );
  const move = (key: string, step: 1 | -1) => {
    const index = order.indexOf(key);
    setActive(order[index + step] ?? null);
  };

  const onCellKey = (event: KeyboardEvent<HTMLInputElement>, s: MarksGridStudent, qIndex: number) => {
    const key = cellKey(s.id, questions[qIndex].id);
    if (event.key === "Tab" || event.key === "Enter") {
      event.preventDefault();
      move(key, event.shiftKey ? -1 : 1);
    } else if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      setEdits((current) => {
        const copy = { ...current };
        delete copy[key];
        return copy;
      });
      setActive(null);
    }
  };

  const draftOf = (s: MarksGridStudent): StudentDraft => studentDrafts[s.id] ?? { roll_no: s.roll_no ?? "", name: s.name };
  const setDraft = (s: MarksGridStudent, change: Partial<StudentDraft>) =>
    setStudentDrafts((d) => ({ ...d, [s.id]: { ...draftOf(s), ...change } }));
  const dropDraft = (id: string) =>
    setStudentDrafts((d) => {
      const copy = { ...d };
      delete copy[id];
      return copy;
    });

  useImperativeHandle(
    ref,
    () => ({
      savePending: async () => {
        setSaveError(null);
        if (invalidCount > 0) {
          setSaveError(`Fix the ${invalidCount === 1 ? "cell" : `${invalidCount} cells`} in red first.`);
          return false;
        }
        let latest: MarksGrid | null = null;
        const cells = Object.entries(edits).map(([key, raw]) => {
          const [student_id, question_id] = key.split(":");
          const qIndex = questions.findIndex((q) => q.id === question_id);
          const parsed = parseMark(raw, questions[qIndex].max_marks);
          return { student_id, question_id, value: parsed.ok ? parsed.value : null };
        });
        try {
          if (cells.length > 0) {
            latest = await marksApi.editMarksCells(assessmentId, cells);
            setEdits({});
          }
        } catch (err) {
          const errors = err instanceof ApiError ? (err.details as { errors?: MarksCellError[] } | undefined)?.errors : undefined;
          if (errors?.length) {
            setServerErrors(Object.fromEntries(errors.map((e) => [cellKey(e.student_id, e.question_id), e.message])));
          }
          setSaveError(err instanceof ApiError ? err.message : "Could not save the marks.");
          return false;
        }
        for (const [id, draft] of Object.entries(studentDrafts)) {
          const saved = grid.students.find((s) => s.id === id);
          if (!saved) continue;
          try {
            latest = await marksApi.updateMarksStudent(assessmentId, id, {
              roll_no: draft.roll_no.trim() || null,
              name: draft.name,
            });
            dropDraft(id);
          } catch (err) {
            setSaveError(err instanceof ApiError ? err.message : "Could not save the student.");
            if (latest) onSaved(latest);
            return false;
          }
        }
        for (const [id, label] of Object.entries(setDrafts)) {
          try {
            latest = await marksApi.updateMarksStudent(assessmentId, id, { set_label: label });
            setSetDrafts((d) => {
              const copy = { ...d };
              delete copy[id];
              return copy;
            });
          } catch (err) {
            setSaveError(err instanceof ApiError ? err.message : "Could not save the student's set.");
            if (latest) onSaved(latest);
            return false;
          }
        }
        if (latest) onSaved(latest);
        return true;
      },
    }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [edits, studentDrafts, setDrafts, grid, invalidCount, assessmentId, onSaved]
  );

  const addStudent = async () => {
    if (!adding) return;
    if (!/^\d+$/.test(adding.sap_id.trim())) {
      setAddError("The SAP ID can only contain digits.");
      return;
    }
    setAddBusy(true);
    setAddError(null);
    try {
      const updated = await marksApi.addMarksStudent(assessmentId, {
        sap_id: adding.sap_id.trim(),
        roll_no: adding.roll_no.trim() || null,
        name: adding.name.trim(),
        ...(hasSets ? { set_label: adding.set_label } : {}),
      });
      setAdding(null);
      onSaved(updated);
    } catch (err) {
      setAddError(err instanceof ApiError ? err.message : "Could not add the student.");
    } finally {
      setAddBusy(false);
    }
  };

  const removeStudent = async () => {
    if (!removing) return;
    setRemoveBusy(true);
    setRemoveError(null);
    try {
      const updated = await marksApi.removeMarksStudent(assessmentId, removing.id);
      setEdits((current) =>
        Object.fromEntries(Object.entries(current).filter(([key]) => !key.startsWith(`${removing.id}:`)))
      );
      dropDraft(removing.id);
      setRemoving(null);
      onSaved(updated);
    } catch (err) {
      setRemoveError(err instanceof ApiError ? err.message : "Could not remove the student.");
    } finally {
      setRemoveBusy(false);
    }
  };

  const rule = grid.final_rule ?? null;
  const hasFinal = Boolean(rule) || grid.students.some((s) => s.final != null);
  const colSpan = questions.length + (hasFinal ? 2 : 1) + (readOnly ? 0 : 1) + (hasSets ? 1 : 0);
  const inputClass =
    "w-full rounded-md border border-border/60 bg-white px-2 py-1 text-sm focus:outline-none focus:ring-2 focus:ring-primary/20 focus:border-primary/50";

  return (
    <div className="space-y-3">
      {saveError && (
        <div role="alert" className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
          <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
          <span>{saveError}</span>
        </div>
      )}
      <div className="overflow-auto rounded-xl border border-border/40 bg-white max-h-[55vh]">
        <table className="w-full text-sm">
          <thead className="sticky top-0 z-10 bg-secondary-bg text-left text-xs font-semibold uppercase tracking-wide text-slate-500">
            <tr>
              <th className="sticky left-0 z-20 bg-secondary-bg px-3 py-2.5 min-w-56">Student</th>
              {hasSets && (
                <th className="px-3 py-2.5 whitespace-nowrap" title="The set (question paper) the student wrote">
                  Set
                </th>
              )}
              {questions.map((q) => (
                <th key={q.id} className="px-3 py-2.5 text-right whitespace-nowrap">
                  <span className="font-mono normal-case">{q.question_no}</span>
                  <span className="block font-normal normal-case text-slate-400">/ {formatMarks(q.max_marks)}</span>
                </th>
              ))}
              {hasFinal && <th className="px-3 py-2.5 text-right whitespace-nowrap normal-case">Final</th>}
              {!readOnly && <th className="px-2 py-2.5" aria-label="Actions" />}
            </tr>
          </thead>
          <tbody className="divide-y divide-border/20">
            {shown.length === 0 && (
              <tr>
                <td colSpan={colSpan} className="px-3 py-6 text-center text-slate-500">
                  {grid.students.length === 0 ? "No marks uploaded yet." : "No student matches."}
                </td>
              </tr>
            )}
            {shown.map((s) => {
              const draft = studentDrafts[s.id];
              const values = questions.map((_, i) => currentValue(s, i));
              const final = rule ? finalOf(values, rule) : s.final;
              return (
                <tr key={s.id}>
                  <td className="sticky left-0 z-[1] bg-white px-3 py-2 align-top">
                    {draft ? (
                      <div className="space-y-1">
                        <span className="font-mono text-xs text-slate-500">{s.identifier}</span>
                        <input
                          aria-label="Name"
                          value={draft.name}
                          onChange={(e) => setDraft(s, { name: e.target.value })}
                          className={inputClass}
                          placeholder="Name"
                        />
                        <div className="flex items-center gap-1">
                          <input
                            aria-label="Roll no"
                            value={draft.roll_no}
                            onChange={(e) => setDraft(s, { roll_no: e.target.value })}
                            className={inputClass}
                            placeholder="Roll no"
                          />
                          <button
                            type="button"
                            onClick={() => dropDraft(s.id)}
                            title="Undo"
                            className="rounded-md p-1 text-slate-400 hover:text-slate-700 cursor-pointer"
                          >
                            <X className="h-4 w-4" />
                          </button>
                        </div>
                      </div>
                    ) : (
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <span className="font-mono text-xs text-slate-500">
                            {s.identifier}
                            {s.roll_no ? ` · Roll ${s.roll_no}` : ""}
                          </span>
                          <span className="block text-slate-800">{s.name || <span className="text-slate-400">No name</span>}</span>
                        </div>
                        {!readOnly && (
                          <button
                            type="button"
                            onClick={() => setDraft(s, {})}
                            title="Edit name and roll no"
                            aria-label={`Edit ${s.name || s.identifier}`}
                            className="rounded-md p-1 text-slate-400 hover:text-slate-700 cursor-pointer"
                          >
                            <Pencil className="h-3.5 w-3.5" />
                          </button>
                        )}
                      </div>
                    )}
                  </td>
                  {hasSets && (
                    <td className="px-3 py-2 align-top">
                      {readOnly ? (
                        <span className="font-mono text-slate-700">{s.set_label ?? "—"}</span>
                      ) : (
                        <select
                          aria-label={`Set of ${s.name || s.identifier}`}
                          value={setDrafts[s.id] ?? s.set_label ?? sets[0]}
                          onChange={(e) => {
                            const label = e.target.value;
                            setSetDrafts((d) => {
                              const copy = { ...d };
                              if (label === (s.set_label ?? sets[0])) delete copy[s.id];
                              else copy[s.id] = label;
                              return copy;
                            });
                          }}
                          className={cn(
                            inputClass,
                            "w-16 cursor-pointer font-mono",
                            s.id in setDrafts && "border-amber-400 bg-amber-50"
                          )}
                        >
                          {sets.map((label) => (
                            <option key={label} value={label}>
                              {label}
                            </option>
                          ))}
                        </select>
                      )}
                    </td>
                  )}
                  {questions.map((q, i) => {
                    const key = cellKey(s.id, q.id);
                    const pending = key in edits;
                    const parsed = parsedEdit(key, i);
                    const message = (parsed && !parsed.ok ? parsed.message : null) ?? serverErrors[key] ?? null;
                    const value = values[i];
                    if (readOnly) {
                      return (
                        <td key={q.id} className="px-3 py-2 text-right tabular-nums text-slate-800">
                          {value === null ? (
                            <span className="text-slate-300">—</span>
                          ) : value === "AB" ? (
                            <span className="text-xs font-semibold text-amber-700">AB</span>
                          ) : (
                            formatMarks(value)
                          )}
                        </td>
                      );
                    }
                    return (
                      <td
                        key={q.id}
                        className={cn(
                          "px-1.5 py-1 text-right tabular-nums align-top",
                          pending && !message && "bg-amber-50/70",
                          message && "bg-red-50"
                        )}
                      >
                        {active === key ? (
                          <input
                            autoFocus
                            aria-label={`${s.identifier} ${q.question_no}`}
                            value={pending ? edits[key] : markText(s.marks[i])}
                            onChange={(e) => setEdit(s, i, e.target.value)}
                            onKeyDown={(e) => onCellKey(e, s, i)}
                            onBlur={() => setActive((a) => (a === key ? null : a))}
                            onFocus={(e) => e.target.select()}
                            className={cn(
                              "w-16 rounded-md border px-1.5 py-1 text-right text-sm focus:outline-none focus:ring-2",
                              message
                                ? "border-red-400 text-red-700 focus:ring-red-200"
                                : "border-primary/50 focus:ring-primary/20"
                            )}
                          />
                        ) : (
                          <button
                            type="button"
                            onClick={() => setActive(key)}
                            title={message ?? "Click to correct: a number, AB, or clear it"}
                            className={cn(
                              "w-16 rounded-md px-1.5 py-1 text-right cursor-text hover:bg-secondary-bg",
                              message ? "text-red-700 font-semibold" : "text-slate-800"
                            )}
                          >
                            {pending ? (
                              edits[key].trim() === "" ? (
                                <span className="text-slate-300">—</span>
                              ) : (
                                edits[key].trim().toUpperCase() === "AB" ? "AB" : edits[key].trim()
                              )
                            ) : value === null ? (
                              <span className="text-slate-300">—</span>
                            ) : value === "AB" ? (
                              <span className="text-xs font-semibold text-amber-700">AB</span>
                            ) : (
                              formatMarks(value)
                            )}
                          </button>
                        )}
                        {message && <span className="mt-0.5 block max-w-40 text-left text-[11px] leading-tight text-red-700">{message}</span>}
                      </td>
                    );
                  })}
                  {hasFinal && (
                    <td className="px-3 py-2 text-right tabular-nums font-semibold text-slate-900 align-top">
                      {final == null ? <span className="text-slate-300">—</span> : formatMarks(final)}
                    </td>
                  )}
                  {!readOnly && (
                    <td className="px-2 py-2 align-top text-right">
                      <button
                        type="button"
                        onClick={() => {
                          setRemoveError(null);
                          setRemoving(s);
                        }}
                        title="Remove this student's marks"
                        aria-label={`Remove ${s.name || s.identifier}`}
                        className="rounded-md p-1 text-slate-400 hover:text-primary cursor-pointer"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </td>
                  )}
                </tr>
              );
            })}
            {!readOnly && (
              <tr>
                <td colSpan={colSpan} className="px-3 py-2.5 bg-secondary-bg/40">
                  {adding ? (
                    <div className="flex flex-wrap items-start gap-2">
                      <input
                        aria-label="SAP ID"
                        placeholder="SAP ID"
                        inputMode="numeric"
                        value={adding.sap_id}
                        onChange={(e) => setAdding({ ...adding, sap_id: e.target.value })}
                        className={cn(inputClass, "w-40")}
                      />
                      <input
                        aria-label="Roll no"
                        placeholder="Roll no"
                        value={adding.roll_no}
                        onChange={(e) => setAdding({ ...adding, roll_no: e.target.value })}
                        className={cn(inputClass, "w-24")}
                      />
                      <input
                        aria-label="Name"
                        placeholder="Name"
                        value={adding.name}
                        onChange={(e) => setAdding({ ...adding, name: e.target.value })}
                        className={cn(inputClass, "w-56")}
                      />
                      {hasSets && (
                        <select
                          aria-label="Set"
                          title="The set (question paper) the student wrote"
                          value={adding.set_label}
                          onChange={(e) => setAdding({ ...adding, set_label: e.target.value })}
                          className={cn(inputClass, "w-20 cursor-pointer font-mono")}
                        >
                          {sets.map((label) => (
                            <option key={label} value={label}>
                              Set {label}
                            </option>
                          ))}
                        </select>
                      )}
                      <Button variant="primary" size="sm" onClick={() => void addStudent()} disabled={addBusy || !adding.sap_id.trim()}>
                        {addBusy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Plus className="h-4 w-4" />}
                        Add
                      </Button>
                      <Button variant="outline" size="sm" className="bg-white" onClick={() => setAdding(null)} disabled={addBusy}>
                        Cancel
                      </Button>
                      {addError && (
                        <p role="alert" className="basis-full flex items-center gap-1.5 text-xs text-red-700">
                          <AlertCircle className="h-3.5 w-3.5 shrink-0" />
                          {addError}
                        </p>
                      )}
                    </div>
                  ) : (
                    <Button
                      variant="outline"
                      size="sm"
                      className="gap-1.5 bg-white"
                      onClick={() => {
                        setAddError(null);
                        setAdding({ sap_id: "", roll_no: "", name: "", set_label: sets[0] ?? "" });
                      }}
                    >
                      <UserPlus className="h-4 w-4" />
                      Add student
                    </Button>
                  )}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      <Modal
        isOpen={removing !== null}
        onClose={() => setRemoving(null)}
        title="Remove this student's marks?"
        size="sm"
        disableClose={removeBusy}
        footer={
          <>
            <Button variant="outline" onClick={() => setRemoving(null)} disabled={removeBusy}>
              Cancel
            </Button>
            <Button variant="danger" onClick={() => void removeStudent()} disabled={removeBusy}>
              {removeBusy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Trash2 className="h-4 w-4" />}
              Remove
            </Button>
          </>
        }
      >
        <p className="text-sm text-gray-600">
          The marks of <span className="font-semibold">{removing?.name || removing?.identifier}</span> are removed from
          this assessment. The student stays in the class and in other assessments.
        </p>
        {removeError && (
          <p role="alert" className="flex items-center gap-1.5 text-sm text-red-700">
            <AlertCircle className="h-4 w-4 shrink-0" />
            {removeError}
          </p>
        )}
      </Modal>
    </div>
  );
});
