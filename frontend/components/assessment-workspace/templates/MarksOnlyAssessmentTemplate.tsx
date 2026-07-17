"use client";

import { UploadSection } from "@/components/assessment-workspace/UploadSection";
import { EqualDistributionCard } from "./EqualDistributionCard";

interface MarksOnlyAssessmentTemplateProps {
  marksFile: File | null;
  onMarksFileChange: (file: File | null) => void;
}

export function MarksOnlyAssessmentTemplate({
  marksFile,
  onMarksFileChange
}: MarksOnlyAssessmentTemplateProps) {
  return (
    <div className="space-y-6">
      <UploadSection 
        qpFile={null}
        marksFile={marksFile}
        onQpFileChange={() => {}}
        onMarksFileChange={onMarksFileChange}
        hideQp={true}
      />
      <EqualDistributionCard />
    </div>
  );
}
