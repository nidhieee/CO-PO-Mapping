import { apiDelete, apiGet, apiGetFile, apiPatch, apiPost, apiUpload, saveBlob } from "./apiClient";
import type { AssessmentRead } from "./assessments";
import type { UnlockImpact, ValidationReport } from "./coursePolicies";

export interface MarksUploadRead {
  id: string;
  assessment_id: string;
  document_id: string | null;
  template_version: string | null;
  file_hash: string | null;
  uploaded_at: string;
  status: string;
  validation_result: Record<string, unknown> | null;
  student_count: number;
}

export interface MarksUploadResult {
  marks_upload: MarksUploadRead;
  validation: Record<string, unknown>;
}

/** One problem in a filled-in template, e.g. {cell: "E12", message: "E12: 3 is more than the max 1.5"}. */
export interface MarksIssue {
  cell: string;
  message: string;
}

/** What a dry run of the marks template found (nothing is saved). */
export interface MarksPreview {
  students_found: number;
  new_students: number;
  existing_students: number;
  ignored_rows: number;
  /** Students per set on a several-set paper (M2.5b); null otherwise */
  sets?: Record<string, number> | null;
  /** attempted: by the engine's rule (per top-level question, M2.3c); absent: AB cells */
  questions: { label: string; max_marks: number; co: string; attempted: number; absent: number }[];
  /** A no-paper card (one Marks column): the fill-in note differs (NEW-22) */
  marks_only?: boolean;
  errors: MarksIssue[];
  warnings: MarksIssue[];
  /** No errors and at least one student */
  can_save: boolean;
  /** Saving replaces the assessment's current marks */
  replaces_existing: boolean;
}

/** Downloads the AttainX marks template for this assessment (T3.2). */
export async function downloadMarksTemplate(assessmentId: string): Promise<void> {
  const { blob, filename } = await apiGetFile(`/api/v1/assessments/${assessmentId}/marks-template.xlsx`);
  saveBlob(blob, filename || "AttainX_marks_template.xlsx");
}

/** Checks a filled-in template (dry run): counts, errors with cell references, warnings. Saves nothing. */
export async function checkMarks(assessmentId: string, file: File): Promise<MarksPreview> {
  const result = await apiUpload<{ validation: MarksPreview }>(
    `/api/v1/assessments/${assessmentId}/marks-uploads?dry_run=true`,
    file
  );
  return result.validation;
}

export interface MarksReplaceImpact {
  marks_uploads: number;
  student_marks: number;
  calculations: number;
  reports: number;
}

export function uploadMarks(
  assessmentId: string,
  file: File,
  replace: boolean = false
): Promise<MarksUploadResult> {
  const query = replace ? "&replace=true" : "";
  return apiUpload(`/api/v1/assessments/${assessmentId}/marks-uploads?dry_run=false${query}`, file);
}

export function getMarksReplaceImpact(assessmentId: string): Promise<MarksReplaceImpact> {
  return apiGet<MarksReplaceImpact>(`/api/v1/assessments/${assessmentId}/marks/replace-impact`);
}

export function listMarksUploadsForAssessment(assessmentId: string): Promise<MarksUploadRead[]> {
  return apiGet<MarksUploadRead[]>(`/api/v1/assessments/${assessmentId}/marks-uploads`);
}

export function deleteMarksUpload(marksUploadId: string): Promise<void> {
  return apiDelete(`/api/v1/marks-uploads/${marksUploadId}`);
}

// ── Marks verification (T2.4) ──

/** The latest marks upload as students × questions, read-only. */
export interface MarksGrid {
  marks_upload_id: string | null;
  questions: { id: string; question_no: string; max_marks: number }[];
  /** `marks` has one value per question, in `questions` order; null = blank
   * (counted as 0 inside an answered or compulsory question, M2.3c), "AB" = absent.
   * `final` = compulsory + best k per optional group. */
  students: {
    id: string;
    identifier: string;
    /** The set the student wrote (M2.5b); null on a one-set paper */
    set_label?: string | null;
    name: string;
    roll_no?: string | null;
    marks: (number | "AB" | null)[];
    final?: number | null;
  }[];
  /** How Final is worked out, in `questions` indexes (null for a pre-template upload) */
  final_rule?: MarksFinalRule | null;
  summary: { students: number; questions: number; skipped_rows: number; warnings: number };
  /** The paper's set labels when it has several (M2.5b), the primary first */
  sets?: string[];
}

export interface MarksFinalRule {
  compulsory: number[];
  groups: { label: string; choose_count: number; members: number[][] }[];
}

export type MarksGridStudent = MarksGrid["students"][number];
export type MarkValue = number | "AB" | null;

/** One corrected cell (T3.4): a number 0..max, "AB" (absent) or null (blank). */
export interface MarksCellEdit {
  student_id: string;
  question_id: string;
  value: MarkValue;
}

/** A problem with one cell of `editMarksCells` (422 `error.details.errors`). */
export interface MarksCellError {
  student_id: string;
  question_id: string;
  message: string;
}

/** Corrects cells; all or nothing. Answers the updated grid. */
export function editMarksCells(assessmentId: string, cells: MarksCellEdit[]): Promise<MarksGrid> {
  return apiPatch<MarksGrid>(`${marks(assessmentId)}/cells`, cells);
}

export function updateMarksStudent(
  assessmentId: string,
  studentId: string,
  fields: { roll_no?: string | null; name?: string; set_label?: string }
): Promise<MarksGrid> {
  return apiPatch<MarksGrid>(`/api/v1/assessments/${assessmentId}/students/${studentId}`, fields);
}

/** Adds a student missing from the sheet (SAP ID unique in the class); every column starts blank. */
export function addMarksStudent(
  assessmentId: string,
  data: { sap_id: string; roll_no?: string | null; name: string; set_label?: string }
): Promise<MarksGrid> {
  return apiPost<MarksGrid>(`${marks(assessmentId)}/students`, data);
}

/** Removes that student's marks for this assessment only (the student stays in the class). */
export function removeMarksStudent(assessmentId: string, studentId: string): Promise<MarksGrid> {
  return apiDelete<MarksGrid>(`${marks(assessmentId)}/students/${studentId}`);
}

const marks = (assessmentId: string) => `/api/v1/assessments/${assessmentId}/marks`;

export function getMarksGrid(assessmentId: string): Promise<MarksGrid> {
  return apiGet<MarksGrid>(marks(assessmentId));
}

export function validateMarks(assessmentId: string): Promise<ValidationReport> {
  return apiGet<ValidationReport>(`${marks(assessmentId)}/validate`);
}

/** Verified marks are locked: replace and delete answer 409 until an admin unlocks them. */
export function approveMarks(assessmentId: string): Promise<AssessmentRead> {
  return apiPost<AssessmentRead>(`${marks(assessmentId)}/approve`);
}

/** Admin only: what unlocking would delete. */
export function getMarksUnlockImpact(assessmentId: string): Promise<UnlockImpact> {
  return apiGet<UnlockImpact>(`${marks(assessmentId)}/unlock-impact`);
}

/** Admin only: back to "Not verified"; the assessment's calculations and reports are deleted. */
export function unlockMarks(assessmentId: string): Promise<AssessmentRead> {
  return apiPost<AssessmentRead>(`${marks(assessmentId)}/unlock`);
}
