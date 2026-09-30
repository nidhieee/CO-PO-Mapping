import { Modal } from "@/components/shared/Modal";
import { Button } from "@/components/shared/Button";
import { Input } from "@/components/shared/Input";
import { FormEvent, useState } from "react";
import { Loader2 } from "lucide-react";
import { CustomSelect } from "@/components/shared/CustomSelect";
<<<<<<< HEAD
import { CustomDatePicker } from "@/components/shared/CustomDatePicker";
=======
import { ApiError } from "@/services/apiClient";
>>>>>>> 29967e6e4e5292c56e7a9b8a526b455e81f04c5d
import type { Assessment } from "./AssessmentGrid";

interface AddAssessmentModalProps {
  isOpen: boolean;
  onClose: () => void;
  onAdd: (assessment: Assessment) => Promise<void>;
  assessments: Assessment[];
}

const ASSESSMENT_TYPE_OPTIONS = [
  { label: "Mid-Term", value: "Mid-Term" },
  { label: "Quiz", value: "Quiz" },
  { label: "Project", value: "Project" },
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
<<<<<<< HEAD
=======
    const formData = new FormData(e.currentTarget);
    const name = formData.get('name') as string;
    const type = formData.get('type') as string;
    const marks = Number(formData.get('marks'));
    const date = formData.get('date') as string;
    // "description" has no corresponding backend field (AssessmentCreate
    // has no description column) — collected in the form but intentionally
    // not sent anywhere; see docs/frontend code needed.md.
>>>>>>> 29967e6e4e5292c56e7a9b8a526b455e81f04c5d

    const isDuplicate = assessments.some(
      (a) => a.name.trim().toLowerCase() === name.trim().toLowerCase()
    );

    if (isDuplicate) {
      setError("An assessment with this name already exists in this class.");
      return;
    }

    setSubmitting(true);
<<<<<<< HEAD
    await new Promise((r) => setTimeout(r, 600));

    onAdd({
      id: `a${Date.now()}`,
      name: name.trim(),
      type: assessmentType,
      totalMarks: Number(marks),
      coAttainment: 0,
      studentCount: 0,
      lastUpdated: assessmentDate || new Date().toISOString().split("T")[0],
    });

    setSubmitting(false);
    // Reset fields
    setName("");
    setMarks("");
    setAssessmentType("Mid-Term");
    setAssessmentDate("");
    onClose();
=======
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
>>>>>>> 29967e6e4e5292c56e7a9b8a526b455e81f04c5d
  };

  return (
    <Modal isOpen={isOpen} onClose={onClose} title="Add New Assessment" className="w-[min(90vw,600px)]">
      <form onSubmit={handleSubmit} className="space-y-4">
<<<<<<< HEAD
=======
        <Input
          label="Assessment Name"
          id="name"
          name="name"
          required
          placeholder="e.g. Midterm Exam"
          onChange={() => setError("")}
        />
        {error && <p className="text-xs text-red-500 font-medium -mt-2">{error}</p>}

>>>>>>> 29967e6e4e5292c56e7a9b8a526b455e81f04c5d
        <div>
          <label htmlFor="add-asmt-name" className="mb-1.5 block text-sm font-medium text-foreground">
            Assessment Name <span className="text-[#890000] ml-1 text-[13px] align-top">*</span>
          </label>
          <input
            id="add-asmt-name"
            type="text"
            required
            value={name}
            onChange={(e) => { setName(e.target.value); if (error) setError(""); }}
            placeholder="e.g. Midterm Exam"
            className="w-full rounded-lg border border-border/60 bg-white px-3.5 py-2.5 text-sm text-foreground placeholder:text-border/70 transition-all duration-200 min-h-[44px] focus:outline-none focus:ring-2 focus:ring-primary/20 focus:border-primary/50"
          />
        </div>
<<<<<<< HEAD
=======

        <Input label="Total Marks" id="marks" name="marks" type="number" required min="1" placeholder="100" />
>>>>>>> 29967e6e4e5292c56e7a9b8a526b455e81f04c5d

        {error && <p className="text-xs text-red-500 font-medium -mt-2">{error}</p>}

        <CustomSelect
          id="add-asmt-type"
          label="Assessment Type"
          required
          value={assessmentType}
          onChange={setAssessmentType}
          options={ASSESSMENT_TYPE_OPTIONS}
        />

        <div>
          <label htmlFor="add-asmt-marks" className="mb-1.5 block text-sm font-medium text-foreground">
            Total Marks <span className="text-[#890000] ml-1 text-[13px] align-top">*</span>
          </label>
          <input
            id="add-asmt-marks"
            type="number"
            required
            min="1"
            value={marks}
            onChange={(e) => setMarks(e.target.value)}
            placeholder="100"
            className="w-full rounded-lg border border-border/60 bg-white px-3.5 py-2.5 text-sm text-foreground placeholder:text-border/70 transition-all duration-200 min-h-[44px] [appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none focus:outline-none focus:ring-2 focus:ring-primary/20 focus:border-primary/50"
          />
        </div>

        <CustomDatePicker
          id="add-asmt-date"
          label="Assessment Date"
          required
          value={assessmentDate}
          onChange={setAssessmentDate}
          placeholder="Select assessment date"
        />

        <div>
          <label htmlFor="add-asmt-desc" className="mb-1.5 block text-sm font-medium text-foreground">
            Description
          </label>
          <textarea
            id="add-asmt-desc"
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
        </div>
      </form>
    </Modal>
  );
}
