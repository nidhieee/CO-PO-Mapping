import { Modal } from "@/components/shared/Modal";
import { Button } from "@/components/shared/Button";
import { Input } from "@/components/shared/Input";
import { FormEvent } from "react";

interface AddAssessmentModalProps {
  isOpen: boolean;
  onClose: () => void;
}

export function AddAssessmentModal({ isOpen, onClose }: AddAssessmentModalProps) {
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
    <Modal isOpen={isOpen} onClose={onClose} title="Add New Assessment" className="w-[min(90vw,600px)]">
      <form onSubmit={handleSubmit} className="space-y-4">
        <Input label="Assessment Name" id="name" required placeholder="e.g. Midterm Exam" />
        
        <div>
          <label htmlFor="type" className="mb-1.5 block text-sm font-medium text-foreground">
            Assessment Type
          </label>
          <select
            id="type"
            required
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
          <Input label="Total Marks" id="marks" type="number" required min="1" placeholder="100" />
          <Input label="Number of Questions" id="questions" type="number" required min="1" placeholder="5" />
        </div>

        <Input label="Assessment Date" id="date" type="date" required />

        <div>
          <label htmlFor="description" className="mb-1.5 block text-sm font-medium text-foreground">
            Description
          </label>
          <textarea
            id="description"
            rows={3}
            className="w-full rounded-xl border border-border/60 bg-white px-4 py-2.5 text-sm text-foreground focus:border-primary/50 focus:outline-none focus:ring-2 focus:ring-primary/20 resize-none"
            placeholder="Add any extra details..."
          />
        </div>

        <div className="flex justify-end gap-3 pt-4">
          <Button type="button" variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" variant="primary">
            Create Assessment
          </Button>
        </div>
      </form>
    </Modal>
  );
}
