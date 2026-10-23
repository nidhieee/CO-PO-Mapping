"use client";

import { UploadSection, type UploadWorkflowProps } from "@/components/assessment-workspace/UploadSection";
import { CardCosNotice } from "./CardCosNotice";
import type { MarksUploadRead, MarksUploadResult } from "@/services/marksUploads";

interface MarksOnlyAssessmentTemplateProps {
  assessmentId: string;
  assessmentName: string;
  /** The COs this card counts for, and where they come from (NEW-21) */
  coCodes: string[];
  coSource: "table" | "all" | "card" | null;
  coursePolicyId: string | null;
  latestMarksUpload: MarksUploadRead | null;
  marksSummary?: {
    studentCount: number;
    skippedRows: number;
    warnings: string[];
  } | null;
  onMarksUploaded: (result: MarksUploadResult) => void;
  onMarksReplaced: (result: MarksUploadResult) => void;
  workflow: UploadWorkflowProps;
}

export function MarksOnlyAssessmentTemplate({
  assessmentId,
  assessmentName,
  coCodes,
  coSource,
  coursePolicyId,
  latestMarksUpload,
  marksSummary,
  onMarksUploaded,
  onMarksReplaced,
  workflow,
}: MarksOnlyAssessmentTemplateProps) {
  return (
    <div className="space-y-6">
      <UploadSection
        assessmentId={assessmentId}
        assessmentName={assessmentName}
        coursePolicyId={coursePolicyId}
        savedQuestions={[]}
        latestMarksUpload={latestMarksUpload}
        marksSummary={marksSummary}
        onQpUploaded={() => {}}
        onQpReplaced={() => {}}
        onMarksUploaded={onMarksUploaded}
        onMarksReplaced={onMarksReplaced}
        {...workflow}
        hideQp={true}
      />
      <CardCosNotice coCodes={coCodes} coSource={coSource} />
    </div>
  );
}
