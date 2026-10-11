"use client";

import { UploadSection } from "@/components/assessment-workspace/UploadSection";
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
}

export function MarksOnlyAssessmentTemplate({
  assessmentId,
  assessmentName,
  coursePolicyId,
  latestMarksUpload,
  marksSummary,
  onMarksUploaded,
  onMarksReplaced,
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
        hideQp={true}
      />
      <EqualDistributionCard />
    </div>
  );
}
