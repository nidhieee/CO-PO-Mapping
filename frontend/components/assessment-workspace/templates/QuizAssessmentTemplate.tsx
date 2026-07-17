"use client";

import { UploadSection } from "@/components/assessment-workspace/UploadSection";
import { QuestionMappingModal } from "./QuestionMappingModal";
import { Button } from "@/components/shared/Button";
import { CheckCircle2, Network } from "lucide-react";
import { useState } from "react";
import { Card } from "@/components/shared/Card";

interface QuizAssessmentTemplateProps {
  qpFile: File | null;
  marksFile: File | null;
  onQpFileChange: (file: File | null) => void;
  onMarksFileChange: (file: File | null) => void;
  isMappingSaved: boolean;
  onMappingSavedChange: (saved: boolean) => void;
}

export function QuizAssessmentTemplate({
  qpFile,
  marksFile,
  onQpFileChange,
  onMarksFileChange,
  isMappingSaved,
  onMappingSavedChange
}: QuizAssessmentTemplateProps) {
  const [isMappingModalOpen, setIsMappingModalOpen] = useState(false);
  const [mappingData, setMappingData] = useState<Record<string, string[]>>({});

  const handleSaveMapping = (data: Record<string, string[]>) => {
    setMappingData(data);
    onMappingSavedChange(true);
  };

  return (
    <div className="space-y-6">
      <UploadSection 
        qpFile={qpFile}
        marksFile={marksFile}
        onQpFileChange={(file) => {
          onQpFileChange(file);
          // If the file is removed, reset mapping saved state
          if (!file) {
            onMappingSavedChange(false);
          }
        }}
        onMarksFileChange={onMarksFileChange}
      />

      {qpFile && !isMappingSaved && (
        <Card className="p-6 transition-all duration-300 shadow-sm border-t-4 border-t-[#890000] bg-[#890000]/5">
          <div className="flex flex-col sm:flex-row items-center justify-between gap-4">
            <div className="flex items-center gap-4">
              <div className="bg-[#890000]/10 p-3 rounded-full text-[#890000]">
                <Network className="h-6 w-6" />
              </div>
              <div>
                <h3 className="text-lg font-semibold text-gray-900 mb-1">CO Mapping Required</h3>
                <p className="text-sm text-gray-600">
                  Please map the extracted questions to their corresponding Course Outcomes.
                </p>
              </div>
            </div>
            
            <div className="flex items-center gap-3">
              <Button 
                variant="outline" 
                onClick={() => setIsMappingModalOpen(true)}
              >
                Map Questions
              </Button>
            </div>
          </div>
        </Card>
      )}

      {qpFile && isMappingSaved && (
        <Card className="p-6 transition-all duration-300 shadow-sm border-t-4 border-t-emerald-600 bg-white">
          <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
            <div className="flex items-center gap-4">
              <div className="bg-emerald-50 p-3 rounded-full text-emerald-600 border border-emerald-100">
                <CheckCircle2 className="h-6 w-6" />
              </div>
              <div>
                <h3 className="text-lg font-semibold text-gray-900 mb-1 font-heading">Mapping Complete</h3>
                <p className="text-sm text-gray-600">
                  {Object.keys(mappingData).length} questions have been successfully mapped to Course Outcomes.
                </p>
              </div>
            </div>
            
            <Button 
              variant="outline" 
              onClick={() => setIsMappingModalOpen(true)}
            >
              Edit Mapping
            </Button>
          </div>
        </Card>
      )}

      <QuestionMappingModal
        isOpen={isMappingModalOpen}
        onClose={() => setIsMappingModalOpen(false)}
        onSave={handleSaveMapping}
        initialMapping={mappingData}
      />
    </div>
  );
}
