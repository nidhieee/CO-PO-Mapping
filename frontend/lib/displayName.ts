import type { Course } from "@/types/dashboard";
import type { ClassEntry } from "@/types/classes";

/** Which of an item's two names the UI shows on cards, titles and breadcrumbs. */
export type DisplayNameChoice = "full" | "abbreviation";

export const ABBREVIATION_MAX_LENGTH = 15;

export interface DisplayLabel {
  /** The name the teacher chose to show. */
  primary: string;
  /** The other name, for a tooltip or subtitle; empty when there is nothing else to show. */
  secondary: string;
}

export function displayLabel(
  fullName: string | null | undefined,
  abbreviation: string | null | undefined,
  choice: DisplayNameChoice | undefined
): DisplayLabel {
  const full = (fullName || "").trim();
  const short = (abbreviation || "").trim();
  const primary = choice === "abbreviation" && short ? short : full || short;
  const other = primary === short ? full : short;
  return { primary, secondary: other && other !== primary ? other : "" };
}

export function courseLabel(course: Pick<Course, "course_name" | "abbreviation" | "display_name">) {
  return displayLabel(course.course_name, course.abbreviation, course.display_name);
}

export function classLabel(cls: Pick<ClassEntry, "class_name" | "abbreviation" | "display_name">) {
  return displayLabel(cls.class_name, cls.abbreviation, cls.display_name);
}
