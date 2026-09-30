import { DeleteConfirmationModal } from "@/components/shared/DeleteConfirmationModal";
import { Assessment } from "./AssessmentGrid";

interface DeleteAssessmentModalProps {
  isOpen: boolean;
  onClose: () => void;
  assessment: Assessment | null;
  onDelete: (assessmentId: string) => void | Promise<void>;
}

export function DeleteAssessmentModal({ isOpen, onClose, assessment, onDelete }: DeleteAssessmentModalProps) {
  const handleDelete = async () => {
    if (!assessment) return;
    await onDelete(assessment.id);
  };

  return (
    <DeleteConfirmationModal
      isOpen={isOpen}
      onClose={onClose}
      onConfirm={handleDelete}
      title="Delete Assessment"
      itemName={assessment?.name || ""}
      warningMessage="This action cannot be undone. All associated marks and data will be permanently removed."
    />
  );
}
