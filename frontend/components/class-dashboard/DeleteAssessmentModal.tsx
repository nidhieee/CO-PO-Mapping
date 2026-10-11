import { DeleteConfirmationModal } from "@/components/shared/DeleteConfirmationModal";
import { Assessment } from "./AssessmentGrid";

interface DeleteAssessmentModalProps {
  isOpen: boolean;
  onClose: () => void;
  assessment: Assessment | null;
  onDelete: (assessmentId: string) => void | Promise<void>;
}

export function DeleteAssessmentModal({ isOpen, onClose, assessment, onDelete }: DeleteAssessmentModalProps) {
  return (
    <DeleteConfirmationModal
      isOpen={isOpen}
      onClose={onClose}
      onConfirm={async () => {
        if (assessment) await onDelete(assessment.id);
      }}
      kind="assessment"
      itemId={assessment?.id || ""}
      itemName={assessment?.name || ""}
    />
  );
}
