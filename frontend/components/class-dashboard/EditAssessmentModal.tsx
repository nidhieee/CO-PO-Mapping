import { Modal } from "@/components/shared/Modal";
import { Button } from "@/components/shared/Button";
import { Input } from "@/components/shared/Input";
import { FormEvent, useEffect, useState } from "react";
import { Assessment } from "./AssessmentGrid";

interface EditAssessmentModalProps {
  isOpen: boolean;
  onClose: () => void;
  assessment: Assessment | null;
}

export function EditAssessmentModal({ isOpen, onClose, assessment }: EditAssessmentModalProps) {
  const [formData, setFormData] = useState({
    name: "",
    type: "",
    marks: "",
    questions: "",
    date: "",
    description: "",
  });

  useEffect(() => {
    if (assessment) {
      setFormData({
        name: assessment.name,
        type: assessment.type,
        marks: assessment.totalMarks.toString(),
        questions: assessment.questionCount.toString(),
        date: "2024-03-15", // Mock date
        description: "Mock description for existing assessment",
      });
    }
  }, [assessment]);

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    // Mock save
    onClose();
  };

  const assessmentTypes = [
    "Internal Assessment",
    "Mid Semester",
    "End Semester",
    "Quiz",
    "Assignment",
    "Practical",
    "Lab Evaluation",
    "Other",
  ];

  return (
    <Modal isOpen={isOpen} onClose={onClose} title="Edit Assessment" className="w-[min(90vw,600px)]">
      <form onSubmit={handleSubmit} className="space-y-4">
        <Input 
          label="Assessment Name" 
          id="edit-name" 
          required 
          value={formData.name}
          onChange={(e) => setFormData({...formData, name: e.target.value})}
        />
        
        <div>
          <label htmlFor="edit-type" className="mb-1.5 block text-sm font-medium text-foreground">
            Assessment Type
          </label>
          <select
            id="edit-type"
            required
            value={formData.type}
            onChange={(e) => setFormData({...formData, type: e.target.value})}
            className="w-full rounded-full border border-border/60 bg-white px-4 py-2.5 text-sm text-foreground focus:border-primary/50 focus:outline-none focus:ring-2 focus:ring-primary/20 min-h-[44px]"
          >
            <option value="">Select type...</option>
            {assessmentTypes.map((type) => (
              <option key={type} value={type}>
                {type}
              </option>
            ))}
          </select>
        </div>

        <div className="grid grid-cols-2 gap-4">
          <Input 
            label="Total Marks" 
            id="edit-marks" 
            type="number" 
            required 
            min="1" 
            value={formData.marks}
            onChange={(e) => setFormData({...formData, marks: e.target.value})}
          />
          <Input 
            label="Number of Questions" 
            id="edit-questions" 
            type="number" 
            required 
            min="1" 
            value={formData.questions}
            onChange={(e) => setFormData({...formData, questions: e.target.value})}
          />
        </div>

        <Input 
          label="Assessment Date" 
          id="edit-date" 
          type="date" 
          required 
          value={formData.date}
          onChange={(e) => setFormData({...formData, date: e.target.value})}
        />

        <div>
          <label htmlFor="edit-description" className="mb-1.5 block text-sm font-medium text-foreground">
            Description
          </label>
          <textarea
            id="edit-description"
            rows={3}
            value={formData.description}
            onChange={(e) => setFormData({...formData, description: e.target.value})}
            className="w-full rounded-xl border border-border/60 bg-white px-4 py-2.5 text-sm text-foreground focus:border-primary/50 focus:outline-none focus:ring-2 focus:ring-primary/20 resize-none"
          />
        </div>

        <div className="flex justify-end gap-3 pt-4">
          <Button type="button" variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" variant="primary">
            Save Changes
          </Button>
        </div>
      </form>
    </Modal>
  );
}
