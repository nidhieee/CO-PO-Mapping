import { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";
import { Modal } from "@/components/shared/Modal";
import { Button } from "@/components/shared/Button";
import { TrashIcon } from "@/components/icons";
import { ApiError } from "@/services/apiClient";
import {
  describeDeleteImpact,
  getDeleteImpact,
  type DeletableKind,
  type DeleteImpact,
} from "@/services/deleteImpact";

interface DeleteConfirmationModalProps {
  isOpen: boolean;
  onClose: () => void;
  /** Performs the delete; a thrown error keeps the dialog open and is shown. */
  onConfirm: () => void | Promise<void>;
  kind: DeletableKind;
  /** Backend id of the item, used to load what the delete will remove. */
  itemId: string;
  itemName: string;
}

const TITLES: Record<DeletableKind, string> = {
  course: "Delete Course",
  class: "Delete Class",
  assessment: "Delete Assessment",
};

/**
 * The one confirmation dialog for every delete (course, class, assessment).
 * Deletes cascade down the hierarchy, so it lists what will go with the item
 * (from the backend's delete-impact) and requires typing the item's name.
 */
export function DeleteConfirmationModal({
  isOpen,
  onClose,
  onConfirm,
  kind,
  itemId,
  itemName,
}: DeleteConfirmationModalProps) {
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [typedName, setTypedName] = useState("");
  // Impact of the item it was loaded for; `impact: null` = could not be loaded
  const [loaded, setLoaded] = useState<{ key: string; impact: DeleteImpact | null } | null>(null);

  const impactKey = `${kind}:${itemId}`;

  useEffect(() => {
    if (!isOpen || !itemId) return;
    let ignore = false;
    getDeleteImpact(kind, itemId)
      .then((impact) => {
        if (!ignore) setLoaded({ key: `${kind}:${itemId}`, impact });
      })
      .catch(() => {
        if (!ignore) setLoaded({ key: `${kind}:${itemId}`, impact: null });
      });
    return () => {
      ignore = true;
    };
  }, [isOpen, kind, itemId]);

  const current = loaded?.key === impactKey ? loaded : null;
  const loadingImpact = isOpen && current === null;
  const impactParts = current?.impact ? describeDeleteImpact(current.impact) : [];

  const handleClose = () => {
    setError("");
    setTypedName("");
    setSubmitting(false);
    setLoaded(null);
    onClose();
  };

  const handleDelete = async () => {
    setError("");
    setSubmitting(true);
    try {
      await onConfirm();
      setSubmitting(false);
      handleClose();
    } catch (err) {
      setSubmitting(false);
      setError(err instanceof ApiError ? err.message : "Something went wrong. Please try again.");
    }
  };

  const nameMatches = typedName.trim() === itemName.trim() && itemName.trim() !== "";

  return (
    <Modal isOpen={isOpen} onClose={handleClose}>
      <div className="flex flex-col items-center text-center pb-2 pt-4 px-2">
        <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-full bg-[#890000]/10">
          <TrashIcon className="h-7 w-7 text-[#890000]" />
        </div>
        <h3 className="text-xl font-bold font-heading text-foreground mb-2">
          {TITLES[kind]}
        </h3>
        <p className="text-gray-600 mb-3 font-body text-sm sm:text-base">
          Are you sure you want to delete <span className="font-semibold text-foreground">&quot;{itemName}&quot;</span>?
        </p>

        <div className="w-full rounded-xl border border-red-200 bg-red-50/60 p-3 text-left text-xs sm:text-sm text-[#890000] font-body">
          {loadingImpact ? (
            <span className="flex items-center justify-center gap-2 text-slate-500">
              <Loader2 className="h-4 w-4 animate-spin" />
              Checking what will be deleted...
            </span>
          ) : current?.impact === null ? (
            <span>
              Could not load what will be deleted. Everything under this {kind} is deleted with it.
              This cannot be undone.
            </span>
          ) : impactParts.length > 0 ? (
            <span>
              This deletes <span className="font-semibold">{impactParts.join(", ")}</span> along
              with the {kind}. This cannot be undone.
            </span>
          ) : (
            <span>Nothing else is stored under this {kind}. This cannot be undone.</span>
          )}
        </div>

        <div className="w-full my-3 text-left">
          <label
            htmlFor="delete-confirm-name"
            className="block text-xs font-medium text-slate-600 mb-1"
          >
            Please type <span className="font-semibold text-slate-900">&quot;{itemName}&quot;</span> to confirm:
          </label>
          <input
            id="delete-confirm-name"
            type="text"
            value={typedName}
            onChange={(e) => setTypedName(e.target.value)}
            placeholder={itemName}
            autoComplete="off"
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-[#890000] focus:ring-1 focus:ring-[#890000]"
          />
        </div>

        {error && (
          <p className="mb-2 text-xs sm:text-sm text-red-600 font-medium">{error}</p>
        )}
        <div className="flex w-full justify-center gap-3 mt-4">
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
            disabled={submitting || loadingImpact || !nameMatches}
            className="flex-1 bg-[#890000] hover:bg-[#890000]/90 text-white transition-colors disabled:opacity-50"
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
