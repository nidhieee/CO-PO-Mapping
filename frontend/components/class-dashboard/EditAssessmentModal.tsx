import { Modal } from "@/components/shared/Modal";
import { Button } from "@/components/shared/Button";
import { Input } from "@/components/shared/Input";
import { FormEvent, useEffect, useState } from "react";
import { Loader2 } from "lucide-react";
import { Assessment } from "./AssessmentGrid";

interface EditAssessmentModalProps {
  isOpen: boolean;
  onClose: () => void;
  assessment: Assessment | null;
  onEdit: (assessment: Assessment) => void;
  assessments: Assessment[];
}

export function EditAssessmentModal({ isOpen, onClose, assessment, onEdit, assessments }: EditAssessmentModalProps) {
  const [formData, setFormData] = useState({
    name: "",
    marks: "",
    date: "",
    description: "",
  });
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (assessment) {
      setFormData({
        name: assessment.name,
        marks: assessment.totalMarks.toString(),
        date: "2024-03-15", // Mock date
        description: "Mock description for existing assessment",
      });
      setError("");
    }
  }, [assessment, isOpen]);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (error) setError("");

    const isDuplicate = assessments.some(
      a => a.name.trim().toLowerCase() === formData.name.trim().toLowerCase() && a.id !== assessment?.id
    );

    if (isDuplicate) {
      setError("An assessment with this name already exists in this class.");
      return;
    }

    setSubmitting(true);
    await new Promise(r => setTimeout(r, 600));

    if (assessment) {
      onEdit({
        ...assessment,
        name: formData.name.trim(),
        totalMarks: Number(formData.marks),
        lastUpdated: new Date().toISOString().split("T")[0]
      });
    }
    setSubmitting(false);
    onClose();
  };

  return (
    <Modal isOpen={isOpen} onClose={onClose} title="Edit Assessment" className="w-[min(90vw,600px)]">
      <form onSubmit={handleSubmit} className="space-y-4">
        <Input 
          label="Assessment Name" 
          id="edit-name" 
          required 
          value={formData.name}
          onChange={(e) => {
            setFormData({...formData, name: e.target.value});
            if (error) setError("");
          }}
        />
        {error && <p className="text-xs text-red-500 font-medium -mt-2">{error}</p>}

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
          <Button type="button" variant="cancel" onClick={onClose} disabled={submitting}>
            Cancel
          </Button>
          <Button type="submit" variant="primary" disabled={submitting}>
            {submitting ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin mr-2" />
                Saving Changes...
              </>
            ) : (
              "Save Changes"
            )}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
