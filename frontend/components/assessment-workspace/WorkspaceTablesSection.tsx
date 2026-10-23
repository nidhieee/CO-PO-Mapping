"use client";

import { Card } from "@/components/shared/Card";
import { formatPercent } from "@/services/attainment";

export interface COSummaryRow {
  co: string;
  /** The assessment CO %: the average of its questions' % */
  attainmentPct: number;
}

export interface QuestionSummaryRow {
  question: string;
  cos: string;
  maxMarks: number;
  /** Students with a number entered (blank and AB left out) */
  attempted: number;
  /** Of those, marks >= 40% of the max */
  attained: number;
  /** null when nobody attempted it (left out of the CO average) */
  attainmentPct: number | null;
}

interface WorkspaceTablesSectionProps {
  coRows: COSummaryRow[];
  questionRows: QuestionSummaryRow[];
  threshold: number;
}

/**
 * The calculation of one assessment (T4.1): the CO % as chips, then each
 * question's attempted, attained and %. Values are stored at full precision;
 * shown here to 2 decimals.
 */
export function WorkspaceTablesSection({ coRows, questionRows, threshold }: WorkspaceTablesSectionProps) {
  return (
    <div className="mt-8 space-y-8">
      <Card className="p-6 space-y-4">
        <div>
          <h3 className="text-lg font-semibold text-foreground">CO attainment</h3>
          <p className="text-sm text-muted-foreground">The average of the question % of the questions tagged with each CO.</p>
        </div>
        {coRows.length === 0 ? (
          <p className="text-sm text-muted-foreground">No CO has a value: nobody attempted a question tagged with a CO.</p>
        ) : (
          <div className="flex flex-wrap gap-2">
            {coRows.map((row) => (
              <span
                key={row.co}
                className="inline-flex items-center gap-2 rounded-full border border-green-200 bg-green-50 px-3 py-1 text-sm"
              >
                <span className="font-semibold text-foreground">{row.co}</span>
                <span className="font-semibold text-green-700">{formatPercent(row.attainmentPct)}</span>
              </span>
            ))}
          </div>
        )}
      </Card>

      <Card className="overflow-hidden">
        <div className="px-6 py-4 border-b border-border/40 bg-gray-50/80">
          <h3 className="text-lg font-semibold text-foreground">Question attainment</h3>
          <p className="text-sm text-muted-foreground">
            Attained = at least {threshold}% of the question&apos;s marks. Attempts count per question: a blank
            part of an answered question, or a compulsory question left blank, is 0; a whole optional question left
            blank is not attempted; absent students are left out.
          </p>
        </div>
        <div className="overflow-x-auto p-4 sm:p-6">
          {questionRows.length === 0 ? (
            <p className="text-sm text-muted-foreground px-2 py-4">No question-level results for this calculation.</p>
          ) : (
            <table className="w-full text-left border-collapse">
              <thead className="text-sm text-muted-foreground uppercase bg-gray-50/50">
                <tr>
                  <th className="px-4 py-3 font-semibold border-b border-border/40">Question</th>
                  <th className="px-4 py-3 font-semibold border-b border-border/40">CO</th>
                  <th className="px-4 py-3 font-semibold border-b border-border/40 text-right">Attempted</th>
                  <th className="px-4 py-3 font-semibold border-b border-border/40 text-right">Attained</th>
                  <th className="px-4 py-3 font-semibold border-b border-border/40 text-right">%</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/40">
                {questionRows.map((row) => (
                  <tr key={row.question} className="hover:bg-gray-50/50 transition-colors">
                    <td className="px-4 py-3 font-medium text-foreground">
                      {row.question}
                      <span className="ml-2 text-xs text-muted-foreground">/ {row.maxMarks}</span>
                    </td>
                    <td className="px-4 py-3 text-muted-foreground">{row.cos || "—"}</td>
                    <td className="px-4 py-3 text-right tabular-nums">{row.attempted}</td>
                    <td className="px-4 py-3 text-right tabular-nums">{row.attained}</td>
                    <td className="px-4 py-3 text-right tabular-nums">
                      {row.attainmentPct === null ? (
                        <span className="text-muted-foreground" title="Nobody attempted it: left out of the CO average">
                          —
                        </span>
                      ) : (
                        <span className="font-semibold text-foreground">{formatPercent(row.attainmentPct)}</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </Card>
    </div>
  );
}
