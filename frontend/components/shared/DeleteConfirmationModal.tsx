import { Modal } from "@/components/shared/Modal";
import { Button } from "@/components/shared/Button";
import { TrashIcon } from "@/components/icons";

interface DeleteConfirmationModalProps {
  isOpen: boolean;
  onClose: () => void;
  onConfirm: () => void;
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
  return (
    <Modal isOpen={isOpen} onClose={onClose}>
      <div className="flex flex-col items-center text-center pb-2 pt-4 px-2">
        <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-full bg-[#890000]/10">
          <TrashIcon className="h-7 w-7 text-[#890000]" />
        </div>
        <h3 className="text-xl font-bold font-heading text-foreground mb-2">
          {title}
        </h3>
        <p className="text-gray-600 mb-2 font-body text-sm sm:text-base">
          Are you sure you want to delete <span className="font-semibold text-foreground">"{itemName}"</span>?
        </p>
        <p className="text-gray-500 mb-8 font-body text-xs sm:text-sm">
          {warningMessage}
        </p>
        <div className="flex w-full justify-center gap-3">
          <Button
            variant="ghost"
            onClick={onClose}
            className="flex-1 bg-gray-100 hover:bg-gray-200 text-gray-800 border-none transition-colors"
          >
            Cancel
          </Button>
          <Button
            variant="primary"
            onClick={() => {
              onConfirm();
              onClose();
            }}
            className="flex-1 bg-[#890000] hover:bg-[#890000]/90 text-white transition-colors"
          >
            Delete
          </Button>
        </div>
      </div>
    </Modal>
  );
}
