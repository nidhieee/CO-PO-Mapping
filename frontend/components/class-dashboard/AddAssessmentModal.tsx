import { FormModal } from "@/components/shared/FormModal";
import { Button } from "@/components/shared/Button";
import { Input } from "@/components/shared/Input";
import { FormEvent, useState } from "react";
import { Loader2 } from "lucide-react";
import { CustomSelect } from "@/components/shared/CustomSelect";
import { CustomDatePicker } from "@/components/shared/CustomDatePicker";
import { ApiError } from "@/services/apiClient";
import type { Assessment } from "./AssessmentGrid";

interface AddAssessmentModalProps {
  isOpen: boolean;
  onClose: () => void;
  onAdd: (assessment: Assessment) => Promise<void>;
  assessments: Assessment[];
}

// Mirrors the backend's AssessmentType (schemas/assessment.py)
export const ASSESSMENT_TYPE_OPTIONS = [
  { label: "Mid-Term", value: "Mid-Term" },
  { label: "Quiz", value: "Quiz" },
  { label: "Final Exam", value: "Final Exam" },
  { label: "Project", value: "Project" },
  { label: "Assignment", value: "Assignment" },
  { label: "Lab Exam", value: "Lab Exam" },
  { label: "Research", value: "Research" },
  { label: "Presentation", value: "Presentation" },
  { label: "Tutorial", value: "Tutorial" },
  { label: "Practical", value: "Practical" },
  { label: "Class Participation", value: "Class Participation" },
];

export function AddAssessmentModal({ isOpen, onClose, onAdd, assessments }: AddAssessmentModalProps) {
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [assessmentType, setAssessmentType] = useState("Mid-Term");
  const [assessmentDate, setAssessmentDate] = useState("");
  const [name, setName] = useState("");
  const [marks, setMarks] = useState("");

  // Button is active only when all required fields are filled
  const isFormValid =
    name.trim().length > 0 &&
    marks !== "" && Number(marks) >= 1 &&
    assessmentDate !== "";

  const handleSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (error) setError("");

    const isDuplicate = assessments.some(
      (a) => a.name.trim().toLowerCase() === name.trim().toLowerCase()
    );

    if (isDuplicate) {
      setError("An assessment with this name already exists in this class.");
      return;
    }

    setSubmitting(true);
    try {
      await onAdd({
        id: "",
        slug: "",
        class_id: "",
        name: name.trim(),
        type: assessmentType,
        totalMarks: Number(marks),
        coAttainment: 0,
        studentCount: 0,
        lastUpdated: assessmentDate || new Date().toISOString().split("T")[0],
        date: assessmentDate || null,
      });
      setSubmitting(false);
      setName("");
      setMarks("");
      setAssessmentType("Mid-Term");
      setAssessmentDate("");
      onClose();
    } catch (err) {
      setSubmitting(false);
      setError(err instanceof ApiError ? err.message : "Something went wrong. Please try again.");
    }
  };

  return (
    <FormModal
      isOpen={isOpen}
      onClose={onClose}
      title="Add New Assessment"
      subtitle="Enter the assessment details"
      onSubmit={handleSubmit}
      disableClose={submitting}
      footer={
        <>
          <Button type="button" variant="cancel" onClick={onClose} disabled={submitting}>
            Cancel
          </Button>
          <Button type="submit" variant="primary" disabled={submitting || !isFormValid}>
            {submitting ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin mr-2" />
                Adding...
              </>
            ) : (
              "Create Assessment"
            )}
          </Button>
        </>
      }
    >
        <Input
          label="Assessment Name"
          id="add-asmt-name"
          required
          value={name}
          placeholder="e.g. Midterm Exam"
          onChange={(e) => { setName(e.target.value); if (error) setError(""); }}
        />
        {error && <p className="text-xs text-red-500 font-medium -mt-2">{error}</p>}

        <CustomSelect
          id="add-asmt-type"
          label="Assessment Type"
          required
          value={assessmentType}
          onChange={setAssessmentType}
          options={ASSESSMENT_TYPE_OPTIONS}
        />

        <Input 
          label="Total Marks" 
          id="add-asmt-marks" 
          type="number" 
          required 
          min="1" 
          value={marks}
          onChange={(e) => setMarks(e.target.value)}
          placeholder="100"
        />

        <CustomDatePicker
          id="add-asmt-date"
          label="Assessment Date"
          required
          value={assessmentDate}
          onChange={setAssessmentDate}
          placeholder="Select assessment date"
        />
    </FormModal>
  );
}
