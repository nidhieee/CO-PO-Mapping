"use client";

import { useState } from "react";
import { Card } from "@/components/shared/Card";
import { ChevronDown } from "lucide-react";
import { cn } from "@/lib/utils";

export interface COSummaryRow {
  co: string;
  mappedQuestions: string;
  attainmentPct: number;
}

export interface QuestionSummaryRow {
  question: string;
  co: string;
  maxMarks: number;
  attainmentPct: number;
}

interface WorkspaceTablesSectionProps {
  coRows: COSummaryRow[];
  questionRows: QuestionSummaryRow[];
}

export function WorkspaceTablesSection({ coRows, questionRows }: WorkspaceTablesSectionProps) {
  const [coExpanded, setCoExpanded] = useState(false);
  const [qExpanded, setQExpanded] = useState(false);

  return (
    <div className="mt-8 space-y-8">

      {/* CO Summary Table */}
      <Card className="overflow-hidden shadow-sm hover:shadow-md transition-shadow duration-300">
        <button
          onClick={() => setCoExpanded(!coExpanded)}
          className="w-full px-6 py-4 border-b border-border/40 bg-gray-50/80 hover:bg-gray-100 transition-colors flex items-center justify-between cursor-pointer"
        >
          <h3 className="text-lg font-semibold text-foreground">CO Summary</h3>
          <ChevronDown className={cn(
            "h-5 w-5 text-muted-foreground transition-transform duration-300",
            coExpanded && "rotate-180"
          )} />
        </button>

        <div className={cn(
          "grid transition-all duration-300 ease-in-out",
          coExpanded ? "grid-rows-[1fr] opacity-100" : "grid-rows-[0fr] opacity-0"
        )}>
          <div className="overflow-hidden">
            <div className="overflow-x-auto p-4 sm:p-6">
              {coRows.length === 0 ? (
                <p className="text-sm text-muted-foreground px-2 py-4">No Course Outcome results for this calculation.</p>
              ) : (
              <table className="w-full text-left border-collapse">
                <thead className="text-sm text-muted-foreground uppercase bg-gray-50/50">
                  <tr>
                    <th className="px-6 py-4 font-semibold border-b border-border/40">Course Outcome (CO)</th>
                    <th className="px-6 py-4 font-semibold border-b border-border/40">Mapped Questions</th>
                    <th className="px-6 py-4 font-semibold border-b border-border/40">Average Marks</th>
                    <th className="px-6 py-4 font-semibold border-b border-border/40">Attainment %</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/40">
                  {coRows.map((row) => (
                    <tr key={row.co} className="hover:bg-gray-50/50 transition-colors">
                      <td className="px-6 py-4 font-medium text-foreground">{row.co}</td>
                      <td className="px-6 py-4 text-muted-foreground">{row.mappedQuestions || "—"}</td>
                      {/* No backend field for a computed average — see
                          docs/backend code needed.md, BE item on
                          average-marks-per-question/CO. */}
                      <td className="px-6 py-4 text-muted-foreground">—</td>
                      <td className="px-6 py-4">
                        <span className="inline-flex items-center rounded-full bg-green-50 px-3 py-1 text-xs font-semibold text-green-700 border border-green-200">
                          {row.attainmentPct}%
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              )}
            </div>
          </div>
        </div>
      </Card>

      {/* Question Summary Table */}
      <Card className="overflow-hidden shadow-sm hover:shadow-md transition-shadow duration-300">
        <button
          onClick={() => setQExpanded(!qExpanded)}
          className="w-full px-6 py-4 border-b border-border/40 bg-gray-50/80 hover:bg-gray-100 transition-colors flex items-center justify-between cursor-pointer"
        >
          <h3 className="text-lg font-semibold text-foreground">Question Summary</h3>
          <ChevronDown className={cn(
            "h-5 w-5 text-muted-foreground transition-transform duration-300",
            qExpanded && "rotate-180"
          )} />
        </button>

        <div className={cn(
          "grid transition-all duration-300 ease-in-out",
          qExpanded ? "grid-rows-[1fr] opacity-100" : "grid-rows-[0fr] opacity-0"
        )}>
          <div className="overflow-hidden">
            <div className="overflow-x-auto p-4 sm:p-6">
              {questionRows.length === 0 ? (
                <p className="text-sm text-muted-foreground px-2 py-4">No question-level results for this calculation.</p>
              ) : (
              <table className="w-full text-left border-collapse">
                <thead className="text-sm text-muted-foreground uppercase bg-gray-50/50">
                  <tr>
                    <th className="px-6 py-4 font-semibold border-b border-border/40">Question Number</th>
                    <th className="px-6 py-4 font-semibold border-b border-border/40">Mapped CO</th>
                    <th className="px-6 py-4 font-semibold border-b border-border/40">Average Marks</th>
                    <th className="px-6 py-4 font-semibold border-b border-border/40">Attainment %</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/40">
                  {questionRows.map((row, i) => (
                    <tr key={`${row.question}-${i}`} className="hover:bg-gray-50/50 transition-colors">
                      <td className="px-6 py-4 font-medium text-foreground">{row.question}</td>
                      <td className="px-6 py-4 text-muted-foreground">{row.co}</td>
                      {/* No backend field for a computed average — see
                          docs/backend code needed.md, BE item on
                          average-marks-per-question/CO. Max marks: {row.maxMarks}. */}
                      <td className="px-6 py-4 text-muted-foreground">{"— / " + row.maxMarks}</td>
                      <td className="px-6 py-4">
                        <span className="inline-flex items-center rounded-full bg-green-50 px-3 py-1 text-xs font-semibold text-green-700 border border-green-200">
                          {row.attainmentPct}%
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              )}
            </div>
          </div>
        </div>
      </Card>

    </div>
  );
}
