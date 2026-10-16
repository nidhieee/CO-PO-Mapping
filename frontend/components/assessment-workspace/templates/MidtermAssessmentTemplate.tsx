"use client";

import { UploadSection, type UploadWorkflowProps } from "@/components/assessment-workspace/UploadSection";
import { Card } from "@/components/shared/Card";
import { FileQuestion, HelpCircle, Tag } from "lucide-react";
import type { QuestionRead } from "@/services/questions";
import type { MarksUploadRead, MarksUploadResult } from "@/services/marksUploads";

interface MidtermAssessmentTemplateProps {
  assessmentId: string;
  assessmentName: string;
  coursePolicyId: string | null;
  savedQuestions: QuestionRead[];
  latestMarksUpload: MarksUploadRead | null;
  marksSummary?: {
    studentCount: number;
    skippedRows: number;
    warnings: string[];
  } | null;
  onQpUploaded: (questions: QuestionRead[], validation?: Record<string, unknown>) => void;
  onQpReplaced: (questions: QuestionRead[], validation?: Record<string, unknown>) => void;
  onMarksUploaded: (result: MarksUploadResult) => void;
  onMarksReplaced: (result: MarksUploadResult) => void;
  workflow: UploadWorkflowProps;
}

export function MidtermAssessmentTemplate({
  assessmentId,
  assessmentName,
  coursePolicyId,
  savedQuestions,
  latestMarksUpload,
  marksSummary,
  onQpUploaded,
  onQpReplaced,
  onMarksUploaded,
  onMarksReplaced,
  workflow,
}: MidtermAssessmentTemplateProps) {
  return (
    <div className="space-y-6">
      <UploadSection
        assessmentId={assessmentId}
        assessmentName={assessmentName}
        coursePolicyId={coursePolicyId}
        savedQuestions={savedQuestions}
        latestMarksUpload={latestMarksUpload}
        marksSummary={marksSummary}
        onQpUploaded={onQpUploaded}
        onQpReplaced={onQpReplaced}
        onMarksUploaded={onMarksUploaded}
        onMarksReplaced={onMarksReplaced}
        {...workflow}
      />

      {/* Saved questions with CO tags (read-only) */}
      <Card className="p-6 transition-all duration-300 shadow-sm border-t-4 border-t-[#1e293b] bg-white">
        <div className="flex items-center gap-3 mb-4">
          <div className="bg-[#1e293b]/10 p-2.5 rounded-lg text-[#1e293b]">
            <FileQuestion className="h-5 w-5" />
          </div>
          <div>
            <h3 className="text-lg font-semibold text-gray-900 font-heading">
              Assessment Questions &amp; CO Mappings
            </h3>
            <p className="text-sm text-gray-600">
              Extracted questions and their mapped Course Outcomes (read-only).
            </p>
          </div>
        </div>

        {savedQuestions.length === 0 ? (
          <div className="rounded-lg border border-dashed border-gray-200 p-8 text-center bg-gray-50/50">
            <HelpCircle className="h-8 w-8 text-gray-400 mx-auto mb-2" />
            <p className="text-sm font-medium text-gray-700">No question paper uploaded yet</p>
            <p className="text-xs text-gray-500 mt-1">
              Upload a Question Paper to view extracted questions and their Course Outcome mappings.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto rounded-lg border border-gray-200">
            <table className="w-full text-sm text-left">
              <thead className="text-xs text-gray-700 uppercase bg-gray-50 border-b">
                <tr>
                  <th scope="col" className="px-4 py-3 font-semibold w-24">
                    Q. No.
                  </th>
                  <th scope="col" className="px-4 py-3 font-semibold">
                    Question Text
                  </th>
                  <th scope="col" className="px-4 py-3 font-semibold w-28 text-center">
                    Max Marks
                  </th>
                  <th scope="col" className="px-4 py-3 font-semibold w-48">
                    Mapped COs
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-200">
                {savedQuestions.map((q) => (
                  <tr key={q.id} className="hover:bg-gray-50/80 transition-colors">
                    <td className="px-4 py-3 font-semibold text-gray-900">
                      {q.question_no}
                    </td>
                    <td className="px-4 py-3 text-gray-600">
                      {q.question_text || "—"}
                    </td>
                    <td className="px-4 py-3 text-center text-gray-700 font-medium">
                      {q.max_marks}
                    </td>
                    <td className="px-4 py-3">
                      {q.co_codes && q.co_codes.length > 0 ? (
                        <div className="flex flex-wrap gap-1.5">
                          {q.co_codes.map((co) => (
                            <span
                              key={co}
                              className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200"
                            >
                              <Tag className="w-3 h-3" />
                              {co}
                            </span>
                          ))}
                        </div>
                      ) : (
                        <span className="text-xs text-amber-600 font-medium bg-amber-50 px-2 py-0.5 rounded border border-amber-200">
                          Untagged
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
