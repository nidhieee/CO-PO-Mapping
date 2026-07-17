import { Modal } from "@/components/shared/Modal";
import { Button } from "@/components/shared/Button";
import { useState, useEffect } from "react";
import styles from "./QuestionMappingModal.module.css";

interface QuestionMappingModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSave: (mapping: Record<string, string[]>) => void;
  initialMapping?: Record<string, string[]>;
}

export function QuestionMappingModal({ isOpen, onClose, onSave, initialMapping = {} }: QuestionMappingModalProps) {
  // Mock data for questions (serial numbers) and COs
  const questions = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12"];
  const courseOutcomes = ["CO1", "CO2", "CO3", "CO4", "CO5", "CO6"];

  const [mapping, setMapping] = useState<Record<string, string[]>>({});

  useEffect(() => {
    if (isOpen) {
      setMapping(initialMapping);
    }
  }, [isOpen, initialMapping]);

  const handleSelectCO = (question: string, co: string) => {
    setMapping(prev => {
      const selected = prev[question] || [];
      if (selected.includes(co)) {
        return { ...prev, [question]: selected.filter(c => c !== co) };
      } else {
        return { ...prev, [question]: [...selected, co] };
      }
    });
  };

  const handleSave = () => {
    onSave(mapping);
    onClose();
  };

  const mappedCount = questions.filter(q => mapping[q] && mapping[q].length > 0).length;
  const isComplete = mappedCount === questions.length;

  return (
    <Modal isOpen={isOpen} onClose={onClose} title="Map Questions to Course Outcomes" className="w-[min(95vw,1000px)]">
      <div className="flex flex-col h-[70vh] max-h-[700px]">
        <p className="text-sm text-muted-foreground mb-6">
          The following questions were extracted from the uploaded Question Paper. Please select all applicable Course Outcomes per question.
        </p>

        <div className={`flex-1 overflow-x-auto overflow-y-scroll border rounded-xl bg-white shadow-sm relative max-h-[450px] ${styles.customScrollContainer}`}>
          <table className="w-full text-sm text-left min-w-[600px]">
            <thead className="text-xs text-gray-700 uppercase bg-gray-50 border-b sticky top-0 z-10 shadow-sm">
              <tr>
                <th scope="col" className="px-6 py-4 font-semibold w-1/4">
                  Extracted Questions
                </th>
                {courseOutcomes.map(co => (
                  <th key={co} scope="col" className="px-3 py-4 text-center font-semibold">
                    {co}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-200">
              {questions.map((q) => {
                const isMapped = mapping[q] && mapping[q].length > 0;
                return (
                  <tr 
                    key={q} 
                    className={`transition-colors hover:bg-gray-50 ${!isMapped ? "bg-red-50/30" : ""}`}
                  >
                    <td className="px-6 py-4 font-medium text-gray-900 flex items-center gap-2">
                      {q}
                    </td>
                    {courseOutcomes.map(co => (
                      <td key={`${q}-${co}`} className="px-3 py-4 text-center">
                        <label className="inline-flex items-center justify-center cursor-pointer w-full h-full relative">
                          <input
                            type="checkbox"
                            name={`question-${q}-${co}`}
                            value={co}
                            checked={(mapping[q] || []).includes(co)}
                            onChange={() => handleSelectCO(q, co)}
                            className="w-5 h-5 cursor-pointer accent-green-600 rounded border-gray-300 transition-all duration-200"
                          />
                        </label>
                      </td>
                    ))}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        {/* Footer Actions */}
        <div className="flex justify-between items-center pt-6 mt-4 border-t">
          <div className="text-sm font-medium">
            <span className={isComplete ? "text-green-600" : "text-amber-600"}>
              {mappedCount} of {questions.length} Questions Mapped
            </span>
          </div>
          <div className="flex gap-3">
            <Button variant="cancel" onClick={onClose}>
              Cancel
            </Button>
            <Button 
              variant="primary" 
              onClick={handleSave}
              disabled={!isComplete}
            >
              Save Mapping
            </Button>
          </div>
        </div>
      </div>
    </Modal>
  );
}
