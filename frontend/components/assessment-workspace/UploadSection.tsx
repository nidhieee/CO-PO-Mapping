"use client";

import { Card } from "@/components/shared/Card";
import FileUpload from "@/components/shared/FileUpload";
import { FileUp } from "lucide-react";

interface UploadSectionProps {
  qpFile: File | null;
  marksFile: File | null;
  onQpFileChange: (file: File | null) => void;
  onMarksFileChange: (file: File | null) => void;
  hideQp?: boolean;
}

export function UploadSection({
  qpFile,
  marksFile,
  onQpFileChange,
  onMarksFileChange,
  hideQp = false
}: UploadSectionProps) {
  return (
    <div className="space-y-4 mt-8">
      <div className="flex items-center gap-2 mb-2">
        <FileUp className="h-5 w-5 text-foreground" />
        <h2 className="text-xl font-bold text-foreground font-heading">Upload Files</h2>
      </div>
      
      <div className={`grid grid-cols-1 ${hideQp ? '' : 'lg:grid-cols-2'} gap-6`}>
        {!hideQp && (
          <Card className="p-6 transition-all duration-300 hover:shadow-lg border-t-4 border-t-[#1e293b]">
          <h3 className="text-lg font-semibold text-foreground mb-4">Question Paper</h3>
          <p className="text-sm text-muted-foreground mb-6">
            Upload the question paper for this assessment. This is used to map questions to Course Outcomes.
          </p>
          <FileUpload
            label=""
            accept=".pdf"
            file={qpFile}
            onChange={onQpFileChange}
            theme="slate"
            title="Click to upload or drag & drop the Question Paper here."
            description="Accepted format: PDF (.pdf) only"
          />
        </Card>
        )}

        <Card className="p-6 transition-all duration-300 hover:shadow-lg border-t-4 border-t-[#1e293b]">
          <h3 className="text-lg font-semibold text-foreground mb-4">Student Marks</h3>
          <p className="text-sm text-muted-foreground mb-6">
            Upload the student marks sheet. This is used to calculate the attainment based on the mapping.
          </p>
          <FileUpload
            label=""
            accept=".xls,.xlsx"
            file={marksFile}
            onChange={onMarksFileChange}
            theme="slate"
            title="Click to upload or drag & drop the Student Marks here."
            description="Accepted formats: Excel (.xls, .xlsx) only"
          />
        </Card>
      </div>
    </div>
  );
}
