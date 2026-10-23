import { compareQuestionNo } from "@/lib/utils";
import type { ValidationIssue } from "@/services/coursePolicies";

/** The question paper review, in order (T2.3). */
export type QpStepId = "questions" | "groups";

/** Which step a validation message of `GET …/questions/validate` is about. */
export function qpIssueStep(issue: ValidationIssue): QpStepId {
  switch (issue.code) {
    case "TOTAL_MARKS_MISMATCH":
    case "INVALID_GROUP_RULE":
    case "GROUP_MIXED_LEVELS":
      return "groups";
  }
  return issue.ref?.kind === "question_group" ? "groups" : "questions";
}

export function formatMarks(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return Number.isInteger(value) ? String(value) : String(Number(value.toFixed(2)));
}

/** The minimal shape the ordering needs (saved questions, or with pending edits applied). */
export interface QuestionNode {
  id: string;
  question_no: string;
  parent_question_id: string | null;
  display_order: number | null;
}

export interface OrderedQuestion<Q extends QuestionNode> {
  question: Q;
  depth: number;
  /** Ids of its direct sub-parts, in order */
  childIds: string[];
}

/**
 * The paper as it reads: top-level questions in number order, each followed
 * by its sub-parts (indented one level per depth). A parent outside the paper
 * or a loop counts as top level, as the backend's check does.
 */
export function orderQuestions<Q extends QuestionNode>(questions: Q[]): OrderedQuestion<Q>[] {
  const ids = new Set(questions.map((q) => q.id));
  // Question-number order (NEW-19); the stored order only breaks ties
  const byOrder = [...questions].sort(
    (a, b) =>
      compareQuestionNo(a.question_no, b.question_no) ||
      (a.display_order ?? Number.MAX_SAFE_INTEGER) - (b.display_order ?? Number.MAX_SAFE_INTEGER)
  );
  const children = new Map<string | null, Q[]>();
  for (const q of byOrder) {
    const parent = q.parent_question_id && ids.has(q.parent_question_id) ? q.parent_question_id : null;
    children.set(parent, [...(children.get(parent) ?? []), q]);
  }
  const out: OrderedQuestion<Q>[] = [];
  const seen = new Set<string>();
  const walk = (parent: string | null, depth: number) => {
    for (const q of children.get(parent) ?? []) {
      if (seen.has(q.id)) continue;
      seen.add(q.id);
      out.push({ question: q, depth, childIds: (children.get(q.id) ?? []).map((c) => c.id) });
      walk(q.id, depth + 1);
    }
  };
  walk(null, 0);
  // Anything left is in a loop of parents: shown at the top level
  for (const q of byOrder) {
    if (!seen.has(q.id)) {
      seen.add(q.id);
      out.push({ question: q, depth: 0, childIds: [] });
    }
  }
  return out;
}

/**
 * An optional group's label from its (top-level) questions, the same rule as
 * the backend's `group_label` (NEW-11): in number order, "Q2–Q4" when the
 * numbers follow each other, else "Q2, Q4". Only previews an unsaved group;
 * a saved group's label comes from the backend.
 */
export function groupLabel(questionIds: string[], questions: { id: string; question_no: string }[]): string {
  const parsed = questions
    .filter((q) => questionIds.includes(q.id))
    .map((q) => {
      const match = /^\s*(?:Q[.\s]*)?(\d+)\s*$/i.exec(q.question_no);
      return { name: match ? `Q${Number(match[1])}` : q.question_no.trim(), number: match ? Number(match[1]) : null };
    })
    .sort((a, b) => (a.number ?? Number.MAX_SAFE_INTEGER) - (b.number ?? Number.MAX_SAFE_INTEGER));
  const consecutive =
    parsed.length > 1 &&
    parsed.every((p, i) => p.number !== null && (i === 0 || p.number === (parsed[i - 1].number ?? NaN) + 1));
  return consecutive ? `${parsed[0].name}–${parsed[parsed.length - 1].name}` : parsed.map((p) => p.name).join(", ");
}

export interface GroupRule {
  key: string;
  label: string;
  choose_count: number;
  question_ids: string[];
}

export interface PaperTotal {
  /** Compulsory marks plus the best k of each optional group */
  total: number;
  /** Marks of the top-level questions outside any group (sub-parts add up into their parent) */
  compulsory: number;
  groups: { key: string; label: string; questionIds: string[]; chooseCount: number; memberCount: number; best: number }[];
}

/**
 * What the paper is out of, worked out like the backend's check
 * (services/review_validation.py): a question with sub-parts counts as the
 * total of its sub-parts; at each level the questions outside a group count
 * in full and each group counts its best `choose_count` questions.
 */
export function paperTotal(
  questions: { id: string; question_no: string; parent_question_id: string | null; display_order: number | null; max_marks: number }[],
  groups: GroupRule[]
): PaperTotal {
  const ordered = orderQuestions(questions);
  const childIds = new Map(ordered.map((o) => [o.question.id, o.childIds]));
  const byId = new Map(questions.map((q) => [q.id, q]));
  const groupOf = new Map<string, GroupRule>();
  for (const group of groups) for (const id of group.question_ids) groupOf.set(id, group);

  const levelTotal = (level: string[], seen: Set<string>) => {
    let plain = 0;
    const perGroup = new Map<string, number[]>();
    for (const id of level) {
      const marks = effective(id, seen);
      const group = groupOf.get(id);
      if (group) perGroup.set(group.key, [...(perGroup.get(group.key) ?? []), marks]);
      else plain += marks;
    }
    const best = new Map<string, number>();
    for (const [key, marks] of perGroup) {
      const group = groups.find((g) => g.key === key)!;
      best.set(
        key,
        [...marks].sort((a, b) => b - a).slice(0, Math.max(0, group.choose_count)).reduce((a, b) => a + b, 0)
      );
    }
    return { plain, best };
  };

  const effective = (id: string, seen: Set<string>): number => {
    const subs = childIds.get(id) ?? [];
    if (subs.length === 0 || seen.has(id)) return Number(byId.get(id)?.max_marks) || 0;
    const { plain, best } = levelTotal(subs, new Set([...seen, id]));
    return plain + [...best.values()].reduce((a, b) => a + b, 0);
  };

  const top = ordered.filter((o) => o.depth === 0).map((o) => o.question.id);
  const { plain, best } = levelTotal(top, new Set());
  const groupRows = groups
    .filter((g) => best.has(g.key))
    .map((g) => ({
      key: g.key,
      label: g.label,
      questionIds: g.question_ids,
      chooseCount: g.choose_count,
      memberCount: g.question_ids.length,
      best: best.get(g.key) ?? 0,
    }));
  return {
    compulsory: plain,
    groups: groupRows,
    total: plain + groupRows.reduce((a, g) => a + g.best, 0),
  };
}

/** A question's marks as scored: the sum of its leaf sub-parts, or its own when it has none (DEC-67). */
export function leafMarks(
  id: string,
  childIds: Map<string, string[]>,
  marks: Map<string, number>,
  seen: Set<string> = new Set()
): number {
  const subs = childIds.get(id) ?? [];
  if (subs.length === 0 || seen.has(id)) return marks.get(id) ?? 0;
  const next = new Set([...seen, id]);
  return subs.reduce((sum, sub) => sum + leafMarks(sub, childIds, marks, next), 0);
}

/** "{Q2, Q3, Q4}": a group's members as the totals line names them. */
export function memberText(questionIds: string[], ordered: { question: { id: string; question_no: string } }[]): string {
  const nos = ordered.filter((o) => questionIds.includes(o.question.id)).map((o) => o.question.question_no);
  return `{${nos.join(", ")}}`;
}
