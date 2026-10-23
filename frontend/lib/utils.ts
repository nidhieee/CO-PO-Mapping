import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatDate(dateString: string): string {
  const date = new Date(dateString);
  return date.toLocaleDateString("en-US", {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

/**
 * Outcome codes in natural order, by their number: PO1, PO2 … PO10, PSO1,
 * PSO2 ("PO-1" = "PO1"), as the backend's `outcome_sort_key` (NEW-17). A
 * code that is not letters + number goes after the others of its kind.
 */
export function byOutcomeCode(a: { code: string }, b: { code: string }): number {
  const parse = (code: string) => {
    const match = /^\s*([A-Za-z]+)[\s\-‐-―]*0*(\d+)\s*$/.exec(code);
    return match
      ? { kind: match[1].toUpperCase(), rank: 0, n: Number(match[2]) }
      : { kind: code.replace(/[^A-Za-z].*$/, "").toUpperCase(), rank: 1, n: 0 };
  };
  const x = parse(a.code);
  const y = parse(b.code);
  return x.kind.localeCompare(y.kind) || x.rank - y.rank || x.n - y.n || a.code.localeCompare(b.code);
}

const ROMAN: Record<string, number> = { i: 1, v: 5, x: 10, l: 50, c: 100 };

function romanValue(text: string): number {
  let total = 0;
  for (let i = 0; i < text.length; i++) {
    const value = ROMAN[text[i]];
    total += i + 1 < text.length && ROMAN[text[i + 1]] > value ? -value : value;
  }
  return total;
}

/** "Q1(b)(ii)" -> ["1", "b", "ii"], as the backend's normalize_question_id; null when unreadable. */
function questionPath(questionNo: string): string[] | null {
  const text = (questionNo ?? "").trim().replace(/^[Qq][.\s]*/, "").trim();
  const match = /^(\d+)(?:[.\s([]*([a-zA-Z])[.\s)\]]*)?(?:[.\s([]*(i{1,3}|iv|v)[.\s)\]]*)?$/i.exec(text);
  if (!match) return null;
  let sub: string | undefined = match[2];
  let subsub: string | undefined = match[3];
  if (sub && !subsub && /^(i{1,3}|iv|v)$/i.test(sub)) {
    subsub = sub;
    sub = undefined;
  }
  return [match[1], ...(sub ? [sub.toLowerCase()] : []), ...(subsub ? [subsub.toLowerCase()] : [])];
}

function levelKey(level: number, part: string): [number, number, string] {
  if (/^\d+$/.test(part)) return [0, Number(part), ""];
  if (level >= 2 && /^[ivxlc]+$/.test(part)) return [0, romanValue(part), ""];
  if (/^[a-z]$/.test(part)) return [0, part.charCodeAt(0) - 96, ""];
  if (/^[ivxlc]+$/.test(part)) return [0, romanValue(part), ""];
  return [1, 0, part];
}

/**
 * Question numbers in natural order, as the backend's `question_sort_key`
 * (NEW-13, NEW-19): Q1 < Q1(a) < Q1(a)(i) < Q1(a)(ii) < Q1(b) < Q2 < Q10; a
 * parent just before its sub-parts; an unreadable number after the others.
 */
export function compareQuestionNo(a: string, b: string): number {
  const x = questionPath(a);
  const y = questionPath(b);
  if (!x || !y) return (x ? 0 : 1) - (y ? 0 : 1);
  for (let i = 0; i < Math.min(x.length, y.length); i++) {
    const p = levelKey(i, x[i]);
    const q = levelKey(i, y[i]);
    const diff = p[0] - q[0] || p[1] - q[1] || p[2].localeCompare(q[2]);
    if (diff) return diff;
  }
  return x.length - y.length;
}
