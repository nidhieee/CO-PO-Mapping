"use client";

import { UploadSection } from "@/components/assessment-workspace/UploadSection";

interface MidtermAssessmentTemplateProps {
  qpFile: File | null;
  marksFile: File | null;
  onQpFileChange: (file: File | null) => void;
  onMarksFileChange: (file: File | null) => void;
}

export function MidtermAssessmentTemplate({
  qpFile,
  marksFile,
  onQpFileChange,
  onMarksFileChange
}: MidtermAssessmentTemplateProps) {
  return (
    <UploadSection 
      qpFile={qpFile}
      marksFile={marksFile}
      onQpFileChange={onQpFileChange}
      onMarksFileChange={onMarksFileChange}
    />
  );
}
