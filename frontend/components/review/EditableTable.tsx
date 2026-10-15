"use client";

import { forwardRef, Fragment, useEffect, useImperativeHandle, useState, type ReactNode } from "react";
import { AlertCircle, Loader2, Pencil, Plus, Trash2 } from "lucide-react";
import { Button } from "@/components/shared/Button";
import { Modal } from "@/components/shared/Modal";
import { ApiError } from "@/services/apiClient";
import { cn } from "@/lib/utils";

export interface EditableColumn {
  key: string;
  label: string;
  placeholder?: string;
  /** A textarea instead of a one-line input */
  multiline?: boolean;
  /** Tailwind width class for the column, e.g. "w-28" */
  widthClass?: string;
  mono?: boolean;
  /** If set, renders a select dropdown instead of an input */
  options?: { label: string; value: string }[];
}

export interface EditableRow {
  /** Stable key: the row's id (or its position for the assessment scheme) */
  key: string;
  values: Record<string, string>;
  /** Read-only cells shown after the editable ones */
  extra?: ReactNode[];
  /** The label used in "Delete CO3?" */
  label: string;
}

export interface EditableTableHandle {
  savePending: () => Promise<boolean>;
  isDirty: () => boolean;
}

interface EditableTableProps {
  title: string;
  description?: ReactNode;
  columns: EditableColumn[];
  /** Headers of the read-only `extra` cells */
  extraColumns?: string[];
  rows: EditableRow[];
  /** "CO", "PO", "item" … used in buttons and the delete dialog */
  noun: string;
  emptyText: string;
  onCreate: (values: Record<string, string>) => Promise<void>;
  onUpdate: (key: string, values: Record<string, string>) => Promise<void>;
  onDelete: (key: string) => Promise<void>;
  /** Told whenever the table starts or stops holding unsaved edits */
  onDirtyChange: (dirty: boolean) => void;
  /** Rows are addressed by position: no delete while any row is being edited */
  positional?: boolean;
  /** The row a validation message points at: scrolled to and outlined */
  focusKey?: string | null;
  /** A verified (locked) course policy: rows are shown only, no Add / Edit / Delete */
  readOnly?: boolean;
}

const NEW_ROW = "__new__";

function without<T>(record: Record<string, T>, key: string): Record<string, T> {
  const copy = { ...record };
  delete copy[key];
  return copy;
}

function message(err: unknown, fallback: string): string {
  return err instanceof ApiError ? err.message : fallback;
}

/**
 * The review page's table of COs / POs / PSOs / assessment-scheme rows:
 * No Save buttons: edits stay pending until "Looks correct, next" is clicked.
 * Delete asks first.
 */
export const EditableTable = forwardRef<EditableTableHandle, EditableTableProps>(
  function EditableTable(
    {
      title,
      description,
      columns,
      extraColumns = [],
      rows,
      noun,
      emptyText,
      onCreate,
      onUpdate,
      onDelete,
      onDirtyChange,
      positional = false,
      focusKey,
      readOnly = false,
    },
    ref
  ) {
    // Rows in edit mode (and the new row) with their current input values
    const [drafts, setDrafts] = useState<Record<string, Record<string, string>>>({});
    const [errors, setErrors] = useState<Record<string, string>>({});
    const [saving, setSaving] = useState<string | null>(null);
    const [confirmDelete, setConfirmDelete] = useState<EditableRow | null>(null);

    const original = (key: string): Record<string, string> =>
      rows.find((row) => row.key === key)?.values ??
      Object.fromEntries(columns.map((c) => [c.key, ""]));

    const dirty = Object.entries(drafts).some(([key, values]) => {
      const before = original(key);
      return columns.some((c) => (values[c.key] ?? "") !== (before[c.key] ?? ""));
    });
    useEffect(() => {
      onDirtyChange(dirty);
    }, [dirty, onDirtyChange]);
    // Leaving the page with the table unmounted must not keep it "dirty"
    useEffect(() => () => onDirtyChange(false), [onDirtyChange]);

    useEffect(() => {
      if (!focusKey) return;
      document.getElementById(`review-row-${focusKey}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
    }, [focusKey]);

    const editing = Object.keys(drafts).length > 0;

    const startEdit = (row: EditableRow) => {
      setDrafts((d) => ({ ...d, [row.key]: { ...row.values } }));
      setErrors((e) => ({ ...e, [row.key]: "" }));
    };

    const stopEdit = (key: string) => {
      setDrafts((d) => without(d, key));
      setErrors((e) => without(e, key));
    };

    const setValue = (key: string, column: string, value: string) =>
      setDrafts((d) => ({ ...d, [key]: { ...d[key], [column]: value } }));

    useImperativeHandle(
      ref,
      () => ({
        savePending: async () => {
          const keys = Object.keys(drafts);
          if (keys.length === 0) return true;
          let allOk = true;
          const newErrors: Record<string, string> = {};

          // 1. Update existing rows first
          for (const key of keys) {
            if (key === NEW_ROW) continue;
            const values = drafts[key];
            const before = original(key);
            const changed = Object.fromEntries(
              Object.entries(values).filter(([column, value]) => value !== (before[column] ?? ""))
            );
            if (Object.keys(changed).length > 0) {
              try {
                await onUpdate(key, changed);
                setDrafts((d) => without(d, key));
              } catch (err) {
                newErrors[key] = message(err, `Could not save the ${noun}.`);
                allOk = false;
              }
            } else {
              setDrafts((d) => without(d, key));
            }
          }

          // 2. Create new row if present
          if (NEW_ROW in drafts) {
            const values = drafts[NEW_ROW];
            const hasContent = Object.values(values).some((v) => (v ?? "").trim() !== "");
            if (hasContent) {
              try {
                await onCreate(values);
                setDrafts((d) => without(d, NEW_ROW));
              } catch (err) {
                newErrors[NEW_ROW] = message(err, `Could not save the ${noun}.`);
                allOk = false;
              }
            } else {
              setDrafts((d) => without(d, NEW_ROW));
            }
          }

          setErrors(newErrors);
          return allOk;
        },
        isDirty: () => dirty,
      }),
      // eslint-disable-next-line react-hooks/exhaustive-deps
      [drafts, dirty, rows, columns, noun, onCreate, onUpdate]
    );

    const remove = async (row: EditableRow) => {
      setConfirmDelete(null);
      setSaving(row.key);
      setErrors((e) => ({ ...e, [row.key]: "" }));
      try {
        await onDelete(row.key);
        stopEdit(row.key);
      } catch (err) {
        setErrors((e) => ({ ...e, [row.key]: message(err, `Could not delete ${row.label}.`) }));
      } finally {
        setSaving(null);
      }
    };

    const inputClass =
      "w-full rounded-lg border border-border/60 bg-white px-2.5 py-1.5 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-primary/20 focus:border-primary/50";

    const renderEditor = (key: string) => (
      <>
        {columns.map((column) => (
          <td key={column.key} className={cn("px-3 py-2 align-top", column.widthClass)}>
            {column.options ? (
              <select
                aria-label={column.label}
                value={drafts[key]?.[column.key] ?? ""}
                onChange={(e) => setValue(key, column.key, e.target.value)}
                className={cn(inputClass, "bg-white cursor-pointer")}
              >
                <option value="">Select type...</option>
                {column.options.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            ) : column.multiline ? (
              <textarea
                aria-label={column.label}
                rows={2}
                value={drafts[key]?.[column.key] ?? ""}
                placeholder={column.placeholder}
                onChange={(e) => setValue(key, column.key, e.target.value)}
                className={cn(inputClass, "resize-y min-h-[38px]")}
              />
            ) : (
              <input
                aria-label={column.label}
                value={drafts[key]?.[column.key] ?? ""}
                placeholder={column.placeholder}
                onChange={(e) => setValue(key, column.key, e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Escape") stopEdit(key);
                }}
                className={cn(inputClass, column.mono && "font-mono")}
              />
            )}
          </td>
        ))}
      </>
    );

    const errorRow = (key: string) =>
      errors[key] ? (
        <tr>
          <td colSpan={columns.length + extraColumns.length + (readOnly ? 0 : 1)} className="px-3 pb-3 pt-0">
            <div role="alert" className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
              <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
              <span>{errors[key]}</span>
            </div>
          </td>
        </tr>
      ) : null;

    return (
      <section className="space-y-3">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h3 className="text-base font-semibold text-foreground">{title}</h3>
            {description && <p className="text-sm text-muted-foreground">{description}</p>}
          </div>
          {!readOnly && (
            <Button
              variant="outline"
              size="sm"
              onClick={() => setDrafts((d) => ({ ...d, [NEW_ROW]: Object.fromEntries(columns.map((c) => [c.key, ""])) }))}
              disabled={NEW_ROW in drafts}
              className="bg-white"
            >
              <Plus className="h-4 w-4" />
              Add {noun}
            </Button>
          )}
        </div>

        <div className="overflow-x-auto rounded-xl border border-border/40 bg-white">
          <table className="w-full text-sm">
            <thead className="bg-secondary-bg text-left text-xs font-semibold uppercase tracking-wide text-slate-500">
              <tr>
                {columns.map((column) => (
                  <th key={column.key} className={cn("px-3 py-2.5", column.widthClass)}>
                    {column.label}
                  </th>
                ))}
                {extraColumns.map((label) => (
                  <th key={label} className="px-3 py-2.5 whitespace-nowrap">
                    {label}
                  </th>
                ))}
                {!readOnly && (
                  <th className="px-3 py-2.5 text-right w-24">
                    <span className="sr-only">Actions</span>
                  </th>
                )}
              </tr>
            </thead>
            <tbody className="divide-y divide-border/20">
              {rows.length === 0 && !(NEW_ROW in drafts) && (
                <tr>
                  <td colSpan={columns.length + extraColumns.length + (readOnly ? 0 : 1)} className="px-3 py-8 text-center text-slate-500">
                    <p>{emptyText}</p>
                    {!readOnly && (
                      <Button
                        variant="outline"
                        size="sm"
                        className="mt-3 bg-white"
                        onClick={() => setDrafts((d) => ({ ...d, [NEW_ROW]: Object.fromEntries(columns.map((c) => [c.key, ""])) }))}
                      >
                        <Plus className="h-4 w-4" />
                        Add {noun}
                      </Button>
                    )}
                  </td>
                </tr>
              )}
              {rows.map((row) => {
                const isEditing = !readOnly && row.key in drafts;
                return (
                  <Fragment key={row.key}>
                    <tr
                      id={`review-row-${row.key}`}
                      className={cn(
                        "transition-colors",
                        focusKey === row.key && "bg-amber-50 outline-2 -outline-offset-2 outline-amber-400"
                      )}
                    >
                      {isEditing ? (
                        renderEditor(row.key)
                      ) : (
                        columns.map((column) => (
                          <td
                            key={column.key}
                            className={cn(
                              "px-3 py-2.5 align-top text-slate-800 whitespace-pre-line",
                              column.mono && "font-mono font-semibold",
                              column.widthClass
                            )}
                          >
                            {row.values[column.key] || <span className="text-border">—</span>}
                          </td>
                        ))
                      )}
                      {(row.extra ?? []).map((cell, i) => (
                        <td key={i} className="px-3 py-2.5 align-top text-slate-600 whitespace-nowrap">
                          {cell}
                        </td>
                      ))}
                      {!readOnly && (
                        <td className="px-3 py-2 align-top text-right">
                          {isEditing ? (
                            <div className="flex justify-end gap-1.5">
                              <Button
                                variant="ghost"
                                size="sm"
                                onClick={() => setConfirmDelete(row)}
                                disabled={saving === row.key}
                                aria-label={`Delete ${row.label}`}
                                className="text-primary hover:text-red-700"
                              >
                                {saving === row.key ? (
                                  <Loader2 className="h-4 w-4 animate-spin" />
                                ) : (
                                  <Trash2 className="h-4 w-4" />
                                )}
                              </Button>
                            </div>
                          ) : (
                            <div className="flex justify-end gap-1.5">
                              <Button
                                variant="ghost"
                                size="sm"
                                onClick={() => startEdit(row)}
                                disabled={saving === row.key}
                                aria-label={`Edit ${row.label}`}
                              >
                                <Pencil className="h-4 w-4" />
                                Edit
                              </Button>
                              <Button
                                variant="ghost"
                                size="sm"
                                onClick={() => setConfirmDelete(row)}
                                disabled={saving === row.key || (positional && editing)}
                                title={positional && editing ? "Save pending edits first" : undefined}
                                aria-label={`Delete ${row.label}`}
                                className="text-primary hover:text-red-700"
                              >
                                {saving === row.key ? (
                                  <Loader2 className="h-4 w-4 animate-spin" />
                                ) : (
                                  <Trash2 className="h-4 w-4" />
                                )}
                              </Button>
                            </div>
                          )}
                        </td>
                      )}
                    </tr>
                    {errorRow(row.key)}
                  </Fragment>
                );
              })}
              {!readOnly && NEW_ROW in drafts && (
                <>
                  <tr className="bg-primary/5">
                    {renderEditor(NEW_ROW)}
                    {extraColumns.map((label) => (
                      <td key={label} className="px-3 py-2.5" />
                    ))}
                    <td className="px-3 py-2 align-top text-right">
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => stopEdit(NEW_ROW)}
                        aria-label="Remove new row"
                        className="text-slate-500 hover:text-primary"
                      >
                        <Trash2 className="h-4 w-4" />
                      </Button>
                    </td>
                  </tr>
                  {errorRow(NEW_ROW)}
                </>
              )}
            </tbody>
          </table>
        </div>

        <Modal
          isOpen={confirmDelete !== null}
          onClose={() => setConfirmDelete(null)}
          title={`Delete ${confirmDelete?.label ?? noun}?`}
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
            {confirmDelete?.label} will be removed from this course policy.
          </p>
        </Modal>
      </section>
    );
  }
);
