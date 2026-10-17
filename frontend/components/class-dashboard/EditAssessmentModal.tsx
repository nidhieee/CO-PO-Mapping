import { Modal } from "@/components/shared/Modal";
import { Button } from "@/components/shared/Button";
import { Input } from "@/components/shared/Input";
import { FormEvent, useState } from "react";
import { Loader2, AlertTriangle } from "lucide-react";
import { CustomSelect } from "@/components/shared/CustomSelect";
import { CustomDatePicker } from "@/components/shared/CustomDatePicker";
import { ApiError } from "@/services/apiClient";
import { Assessment } from "./AssessmentGrid";
import { ASSESSMENT_TYPE_OPTIONS } from "./AddAssessmentModal";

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
}

export function EditAssessmentModal({ isOpen, onClose, assessment, onEdit, assessments }: EditAssessmentModalProps) {
  const [formData, setFormData] = useState<EditFormData>({
    name: "",
    type: "Mid-Term",
    marks: "",
    date: "",
  });
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const [showConfirm, setShowConfirm] = useState(false);
  const [pendingFormData, setPendingFormData] = useState<EditFormData | null>(null);

  const [prevId, setPrevId] = useState<string | null>(null);
  if (isOpen && assessment && assessment.id !== prevId) {
    setPrevId(assessment.id);
    setFormData({
      name: assessment.name,
      type: assessment.type,
      marks: assessment.totalMarks.toString(),
      date: assessment.date || "",
    });
    setError("");
    setShowConfirm(false);
  } else if (!isOpen && prevId !== null) {
    setPrevId(null);
  }

  const hasData = assessment ? ((assessment.coAttainment ?? 0) > 0 || assessment.questionCount !== undefined) : false;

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
        coIds: assessment.coIds,
        lastUpdated: new Date().toISOString().split("T")[0],
        ...(clearData ? { coAttainment: null, questionCount: undefined } : {}),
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
      <Modal
        isOpen={isOpen}
        onClose={() => setShowConfirm(false)}
        title="Change Assessment Type?"
        subtitle="This cannot be undone"
        size="sm"
        disableClose={submitting}
        footer={
          <>
            <Button type="button" variant="outline" onClick={() => setShowConfirm(false)} disabled={submitting}>
              Cancel
            </Button>
            <Button
              type="button"
              variant="danger"
              onClick={() => pendingFormData && executeSave(pendingFormData, true)}
              disabled={submitting}
            >
              {submitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Processing...
                </>
              ) : (
                "Yes, Change Type"
              )}
            </Button>
          </>
        }
      >
        <div className="flex items-start gap-3 rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
          <span>
            Changing the assessment type will remove all uploaded files, mappings and generated
            attainment data associated with this assessment. Do you want to continue?
          </span>
        </div>
      </Modal>
    );
  }

  return (
    <Modal
      isOpen={isOpen}
      onClose={onClose}
      title="Edit Assessment"
      subtitle="Update the assessment details"
      size="md"
      onSubmit={handleSubmit}
      disableClose={submitting}
      footer={
        <>
          <Button type="button" variant="outline" onClick={onClose} disabled={submitting}>
            Cancel
          </Button>
          <Button type="submit" variant="primary" disabled={submitting}>
            {submitting ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Saving...
              </>
            ) : (
              "Save Changes"
            )}
          </Button>
        </>
      }
    >
        <Input 
          label="Assessment Name" 
          id="edit-name" 
          required 
          value={formData.name}
          onChange={(e) => {
            setFormData({...formData, name: e.target.value});
            if (error) setError("");
          }}
          error={error || undefined}
        />

        <CustomSelect
          id="edit-type"
          label="Assessment Type"
          required
          value={formData.type}
          onChange={(val) => setFormData({...formData, type: val})}
          options={ASSESSMENT_TYPE_OPTIONS}
        />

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
    </Modal>
  );
}
