import type { Course } from "@/types/dashboard";
import type { ClassEntry } from "@/types/classes";

export const ABBREVIATION_MAX_LENGTH = 15;
export type DisplayNameChoice = "full" | "abbreviation";

export interface DisplayLabel {
  /** The full name as primary title. */
  primary: string;
  /** The abbreviation as subtitle/tooltip; empty when identical or missing. */
  secondary: string;
}

export function displayLabel(
  fullName: string | null | undefined,
  abbreviation: string | null | undefined
): DisplayLabel {
  const full = (fullName || "").trim();
  const short = (abbreviation || "").trim();
  const primary = full || short;
  const secondary = short && full && short !== full ? short : "";
  return { primary, secondary };
}

export function courseLabel(course: Pick<Course, "course_name" | "abbreviation"> | { course_name?: string | null; abbreviation?: string | null }) {
  return displayLabel(course.course_name, course.abbreviation);
}

export function classLabel(cls: Pick<ClassEntry, "class_name" | "abbreviation"> | { class_name?: string | null; abbreviation?: string | null }) {
  return displayLabel(cls.class_name, cls.abbreviation);
}
