import { Modal } from "@/components/shared/Modal";
import { Button } from "@/components/shared/Button";
import { AlertTriangle } from "lucide-react";
import { Assessment } from "./AssessmentGrid";

interface DeleteAssessmentModalProps {
  isOpen: boolean;
  onClose: () => void;
  assessment: Assessment | null;
}

export function DeleteAssessmentModal({ isOpen, onClose, assessment }: DeleteAssessmentModalProps) {
  const handleDelete = () => {
    // Mock delete
    onClose();
  };

  return (
    <Modal isOpen={isOpen} onClose={onClose} title="Delete Assessment">
      <div className="flex flex-col items-center text-center">
        <div className="h-12 w-12 rounded-full bg-red-100 flex items-center justify-center mb-4">
          <AlertTriangle className="h-6 w-6 text-red-600" />
        </div>
        <p className="text-foreground mb-2">
          Are you sure you want to delete <strong>{assessment?.name}</strong>?
        </p>
        <p className="text-sm text-muted-foreground mb-6">
          This action cannot be undone. All associated marks and data will be permanently removed.
        </p>
        <div className="flex justify-center gap-3 w-full">
          <Button type="button" variant="ghost" onClick={onClose} className="w-full">
            Cancel
          </Button>
          <Button type="button" variant="primary" onClick={handleDelete} className="w-full bg-red-600 hover:bg-red-700">
            Delete
          </Button>
        </div>
      </div>
    </Modal>
  );
}
