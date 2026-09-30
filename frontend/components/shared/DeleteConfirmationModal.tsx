import { useState } from "react";
import { Loader2 } from "lucide-react";
import { Modal } from "@/components/shared/Modal";
import { Button } from "@/components/shared/Button";
import { TrashIcon } from "@/components/icons";
import { ApiError } from "@/services/apiClient";

interface DeleteConfirmationModalProps {
  isOpen: boolean;
  onClose: () => void;
  onConfirm: () => void | Promise<void>;
  title: string;
  itemName: string;
  warningMessage: string;
}

export function DeleteConfirmationModal({
  isOpen,
  onClose,
  onConfirm,
  title,
  itemName,
  warningMessage,
}: DeleteConfirmationModalProps) {
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  const handleClose = () => {
    setError("");
    setSubmitting(false);
    onClose();
  };

  const handleDelete = async () => {
    setError("");
    setSubmitting(true);
    try {
      await onConfirm();
      setSubmitting(false);
      onClose();
    } catch (err) {
      setSubmitting(false);
      setError(err instanceof ApiError ? err.message : "Something went wrong. Please try again.");
    }
  };

  return (
    <Modal isOpen={isOpen} onClose={handleClose}>
      <div className="flex flex-col items-center text-center pb-2 pt-4 px-2">
        <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-full bg-[#890000]/10">
          <TrashIcon className="h-7 w-7 text-[#890000]" />
        </div>
        <h3 className="text-xl font-bold font-heading text-foreground mb-2">
          {title}
        </h3>
        <p className="text-gray-600 mb-2 font-body text-sm sm:text-base">
          Are you sure you want to delete <span className="font-semibold text-foreground">&quot;{itemName}&quot;</span>?
        </p>
        <p className="text-[#890000] mb-2 font-body text-xs sm:text-sm">
          {warningMessage}
        </p>
        {error && (
          <p className="mb-4 text-xs sm:text-sm text-red-600 font-medium">{error}</p>
        )}
        <div className="flex w-full justify-center gap-3 mt-6">
          <Button
            variant="cancel"
            onClick={handleClose}
            disabled={submitting}
            className="flex-1 border-none transition-colors"
          >
            Cancel
          </Button>
          <Button
            variant="primary"
            onClick={handleDelete}
            disabled={submitting}
            className="flex-1 bg-[#890000] hover:bg-[#890000]/90 text-white transition-colors"
          >
            {submitting ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin mr-2" />
                Deleting...
              </>
            ) : (
              "Delete"
            )}
          </Button>
        </div>
      </div>
    </Modal>
  );
}
