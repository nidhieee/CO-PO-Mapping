/** Assessment types with no question paper: only a marks sheet (mirrors
 * the backend's MARKS_ONLY_TYPES). Their marks count for the COs tested on
 * the card: all the course policy's COs unless changed in Edit (T4.1b). */
export const MARKS_ONLY_TYPES = [
  "Project",
  "Assignment",
  "Lab Exam",
  "Research",
  "Presentation",
  "Tutorial",
  "Practical",
  "Class Participation",
];

export function isMarksOnlyType(type: string | null | undefined): boolean {
  return MARKS_ONLY_TYPES.includes(type || "");
}
