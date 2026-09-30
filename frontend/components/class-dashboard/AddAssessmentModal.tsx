import { Modal } from "@/components/shared/Modal";
import { Button } from "@/components/shared/Button";
import { Input } from "@/components/shared/Input";
import { FormEvent, useState } from "react";
import { Loader2 } from "lucide-react";
import { CustomSelect } from "@/components/shared/CustomSelect";
import { ApiError } from "@/services/apiClient";
import type { Assessment } from "./AssessmentGrid";

interface AddAssessmentModalProps {
  isOpen: boolean;
  onClose: () => void;
  onAdd: (assessment: Assessment) => Promise<void>;
  assessments: Assessment[];
}

export function AddAssessmentModal({ isOpen, onClose, onAdd, assessments }: AddAssessmentModalProps) {
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [assessmentType, setAssessmentType] = useState("Mid-Term");

  const handleSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (error) setError("");
    const formData = new FormData(e.currentTarget);
    const name = formData.get('name') as string;
    const type = formData.get('type') as string;
    const marks = Number(formData.get('marks'));
    const date = formData.get('date') as string;
    // "description" has no corresponding backend field (AssessmentCreate
    // has no description column) — collected in the form but intentionally
    // not sent anywhere; see docs/frontend code needed.md.

    const isDuplicate = assessments.some(
      a => a.name.trim().toLowerCase() === name.trim().toLowerCase()
    );

    if (isDuplicate) {
      setError("An assessment with this name already exists in this class.");
      return;
    }

    setSubmitting(true);
    try {
      await onAdd({
        id: "",
        class_id: "",
        name: name.trim(),
        type: type,
        totalMarks: marks,
        coAttainment: 0,
        studentCount: 0,
        lastUpdated: new Date().toISOString().split("T")[0],
        date: date || null,
      });
      setSubmitting(false);
      onClose();
    } catch (err) {
      setSubmitting(false);
      setError(err instanceof ApiError ? err.message : "Something went wrong. Please try again.");
    }
  };

  return (
    <Modal isOpen={isOpen} onClose={onClose} title="Add New Assessment" className="w-[min(90vw,600px)]">
      <form onSubmit={handleSubmit} className="space-y-4">
        <Input
          label="Assessment Name"
          id="name"
          name="name"
          required
          placeholder="e.g. Midterm Exam"
          onChange={() => setError("")}
        />
        {error && <p className="text-xs text-red-500 font-medium -mt-2">{error}</p>}

        <div>
          <label htmlFor="type" className="mb-1.5 block text-sm font-medium text-foreground">
            Assessment Type <span className="text-[#890000] ml-1 text-[13px] align-top">*</span>
          </label>
          <CustomSelect
            id="type"
            name="type"
            required
            value={assessmentType}
            onChange={setAssessmentType}
            options={[
              { label: "Mid-Term", value: "Mid-Term" },
              { label: "Quiz", value: "Quiz" },
              { label: "Project", value: "Project" },
              { label: "Research", value: "Research" },
              { label: "Presentation", value: "Presentation" },
              { label: "Tutorial", value: "Tutorial" },
              { label: "Practical", value: "Practical" },
              { label: "Class Participation", value: "Class Participation" },
            ]}
          />
        </div>

        <Input label="Total Marks" id="marks" name="marks" type="number" required min="1" placeholder="100" />

        <Input label="Assessment Date" id="date" name="date" type="date" required />

        <div>
          <label htmlFor="description" className="mb-1.5 block text-sm font-medium text-foreground">
            Description
          </label>
          <textarea
            id="description"
            name="description"
            rows={3}
            className="w-full rounded-xl border border-border/60 bg-white px-4 py-2.5 text-sm text-foreground focus:border-primary/50 focus:outline-none focus:ring-2 focus:ring-primary/20 resize-none"
            placeholder="Add any extra details..."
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
                Adding...
              </>
            ) : (
              "Create Assessment"
            )}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
