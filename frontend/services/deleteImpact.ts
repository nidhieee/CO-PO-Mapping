import { apiGet } from "./apiClient";

/** Counts of everything a cascading delete will remove (backend DeleteImpact). */
export interface DeleteImpact {
  classes: number;
  course_policies: number;
  assessments: number;
  students: number;
  questions: number;
  marks_uploads: number;
  student_marks: number;
  calculations: number;
  reports: number;
}

export type DeletableKind = "course" | "class" | "assessment";

const IMPACT_PATH: Record<DeletableKind, string> = {
  course: "courses",
  class: "classes",
  assessment: "assessments",
};

export function getDeleteImpact(kind: DeletableKind, id: string): Promise<DeleteImpact> {
  return apiGet<DeleteImpact>(`/api/v1/${IMPACT_PATH[kind]}/${id}/delete-impact`);
}

// Order and wording of the counts in the confirmation sentence
const IMPACT_LABELS: [keyof DeleteImpact, string, string][] = [
  ["classes", "class", "classes"],
  ["course_policies", "course policy", "course policies"],
  ["assessments", "assessment", "assessments"],
  ["questions", "question", "questions"],
  ["students", "student", "students"],
  ["student_marks", "mark", "marks"],
  ["calculations", "attainment calculation", "attainment calculations"],
  ["reports", "report", "reports"],
];

/** e.g. ["2 classes", "5 assessments", "120 marks"]; empty when nothing depends on the item. */
export function describeDeleteImpact(impact: DeleteImpact): string[] {
  return IMPACT_LABELS.filter(([key]) => impact[key] > 0).map(
    ([key, singular, plural]) => `${impact[key]} ${impact[key] === 1 ? singular : plural}`
  );
}
