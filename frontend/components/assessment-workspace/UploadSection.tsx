"use client";

import { Card } from "@/components/shared/Card";
import FileUpload from "@/components/shared/FileUpload";
import { useState } from "react";
import { FileUp } from "lucide-react";

export function UploadSection() {
  const [qpFile, setQpFile] = useState<File | null>(null);
  const [marksFile, setMarksFile] = useState<File | null>(null);

  return (
    <div className="space-y-4 mt-8">
      <div className="flex items-center gap-2 mb-2">
        <FileUp className="h-5 w-5 text-[#890000]" />
        <h2 className="text-xl font-bold text-foreground font-heading">Assessment Files</h2>
      </div>
      
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card className="p-6 transition-all duration-300 hover:shadow-lg border-t-4 border-t-[#890000]">
          <h3 className="text-lg font-semibold text-foreground mb-4">Question Paper</h3>
          <p className="text-sm text-muted-foreground mb-6">
            Upload the question paper for this assessment. This is used to map questions to Course Outcomes.
          </p>
          <FileUpload
            label=""
            accept=".pdf,.docx"
            file={qpFile}
            onChange={(file) => setQpFile(file)}
          />
        </Card>

        <Card className="p-6 transition-all duration-300 hover:shadow-lg border-t-4 border-t-[#1e293b]">
          <h3 className="text-lg font-semibold text-foreground mb-4">Student Marks</h3>
          <p className="text-sm text-muted-foreground mb-6">
            Upload the student marks sheet. This is used to calculate the attainment based on the mapping.
          </p>
          <FileUpload
            label=""
            accept=".xls,.xlsx"
            file={marksFile}
            onChange={(file) => setMarksFile(file)}
          />
        </Card>
      </div>
    </div>
  );
}
