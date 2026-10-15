"use client";

import { UploadSection, type UploadWorkflowProps } from "@/components/assessment-workspace/UploadSection";
import { EqualDistributionCard } from "./EqualDistributionCard";
import type { MarksUploadRead, MarksUploadResult } from "@/services/marksUploads";

interface MarksOnlyAssessmentTemplateProps {
  assessmentId: string;
  assessmentName: string;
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
      <EqualDistributionCard />
    </div>
  );
}
