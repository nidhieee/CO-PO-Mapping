import { Modal } from "@/components/shared/Modal";
import { Button } from "@/components/shared/Button";
import { Input } from "@/components/shared/Input";
import { FormEvent, useEffect, useState } from "react";
import { Loader2, AlertTriangle } from "lucide-react";
import { CustomSelect } from "@/components/shared/CustomSelect";
<<<<<<< HEAD
import { CustomDatePicker } from "@/components/shared/CustomDatePicker";
=======
import { ApiError } from "@/services/apiClient";
>>>>>>> 29967e6e4e5292c56e7a9b8a526b455e81f04c5d
import { Assessment } from "./AssessmentGrid";

interface EditAssessmentModalProps {
  isOpen: boolean;
  onClose: () => void;
  assessment: Assessment | null;
  onEdit: (assessment: Assessment) => Promise<void>;
  assessments: Assessment[];
}

interface EditFormData {
  name: string;
  type: string;
  marks: string;
  date: string;
  description: string;
}

export function EditAssessmentModal({ isOpen, onClose, assessment, onEdit, assessments }: EditAssessmentModalProps) {
  const [formData, setFormData] = useState<EditFormData>({
    name: "",
    type: "Mid-Term",
    marks: "",
    date: "",
    description: "",
  });
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const [showConfirm, setShowConfirm] = useState(false);
  const [pendingFormData, setPendingFormData] = useState<EditFormData | null>(null);

  useEffect(() => {
    if (assessment) {
      setFormData({
        name: assessment.name,
        type: assessment.type,
        marks: assessment.totalMarks.toString(),
        date: assessment.date || "",
        // No backend field for this (AssessmentUpdate has no description
        // column) — kept as a local-only UI field; see docs/frontend code
        // needed.md.
        description: "",
      });
      setError("");
      setShowConfirm(false);
    }
  }, [assessment, isOpen]);

  const hasData = assessment ? (assessment.coAttainment > 0 || assessment.questionCount !== undefined) : false;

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

    const isTypeChanged = assessment && formData.type !== assessment.type;

    if (isTypeChanged && hasData) {
      setPendingFormData(formData);
      setShowConfirm(true);
      return;
    }

    executeSave(formData, false);
  };

  const executeSave = async (data: EditFormData, clearData: boolean) => {
    if (!assessment) return;
    setSubmitting(true);
    try {
      await onEdit({
        ...assessment,
        name: data.name.trim(),
        type: data.type,
        totalMarks: Number(data.marks),
        date: data.date || null,
        lastUpdated: new Date().toISOString().split("T")[0],
        ...(clearData ? { coAttainment: 0, questionCount: undefined } : {}),
      });
      setSubmitting(false);
      setShowConfirm(false);
      onClose();
    } catch (err) {
      setSubmitting(false);
      setShowConfirm(false);
      setError(err instanceof ApiError ? err.message : "Something went wrong. Please try again.");
    }
  };

  if (showConfirm) {
    return (
      <Modal isOpen={isOpen} onClose={() => setShowConfirm(false)} title="Change Assessment Type?" className="w-[min(90vw,500px)]">
        <div className="space-y-6">
          <div className="flex gap-4 items-start">
            <div className="p-3 bg-red-50 text-red-600 rounded-full shrink-0">
              <AlertTriangle className="h-6 w-6" />
            </div>
            <div>
              <p className="text-sm text-foreground leading-relaxed mt-1">
                Changing the assessment type will remove all uploaded files, mappings and generated attainment data associated with this assessment. This action cannot be undone. Do you want to continue?
              </p>
            </div>
          </div>
          
          <div className="flex justify-end gap-3 pt-4 border-t border-border/40">
            <Button type="button" variant="outline" onClick={() => setShowConfirm(false)} disabled={submitting}>
              Cancel
            </Button>
            <Button type="button" variant="primary" className="bg-red-600 hover:bg-red-700 text-white border-transparent" onClick={() => pendingFormData && executeSave(pendingFormData, true)} disabled={submitting}>
              {submitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin mr-2" />
                  Processing...
                </>
              ) : (
                "Yes, Change Type"
              )}
            </Button>
          </div>
        </div>
      </Modal>
    );
  }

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

        <div>
          <label htmlFor="edit-type" className="mb-1.5 block text-sm font-medium text-foreground">
            Assessment Type <span className="text-[#890000] ml-1 text-[13px] align-top">*</span>
          </label>
          <CustomSelect
            id="edit-type"
            name="type"
            required
            value={formData.type}
            onChange={(val) => setFormData({...formData, type: val})}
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

        <Input 
          label="Total Marks" 
          id="edit-marks" 
          type="number" 
          required 
          min="1" 
          value={formData.marks}
          onChange={(e) => setFormData({...formData, marks: e.target.value})}
        />

        <CustomDatePicker
          id="edit-date"
          label="Assessment Date"
          required
          value={formData.date}
          onChange={(val) => setFormData({...formData, date: val})}
          placeholder="Select assessment date"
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
