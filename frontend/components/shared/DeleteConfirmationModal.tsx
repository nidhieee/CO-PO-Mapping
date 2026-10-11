import { useEffect, useState } from "react";
import { Loader2, Trash2 } from "lucide-react";
import { Modal, ModalError } from "@/components/shared/Modal";
import { Button } from "@/components/shared/Button";
import { Input } from "@/components/shared/Input";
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
    <Modal
      isOpen={isOpen}
      onClose={handleClose}
      title={TITLES[kind]}
      subtitle="This cannot be undone"
      size="sm"
      disableClose={submitting}
      footer={
        <>
          <Button variant="outline" onClick={handleClose} disabled={submitting}>
            Cancel
          </Button>
          <Button
            variant="danger"
            onClick={handleDelete}
            disabled={submitting || loadingImpact || !nameMatches}
          >
            {submitting ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Deleting...
              </>
            ) : (
              <>
                <Trash2 className="h-4 w-4" />
                Delete
              </>
            )}
          </Button>
        </>
      }
    >
      {error && <ModalError>{error}</ModalError>}

      <p className="text-sm text-gray-600">
        Are you sure you want to delete{" "}
        <span className="font-semibold text-foreground">&quot;{itemName}&quot;</span>?
      </p>

      <div className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700">
        {loadingImpact ? (
          <span className="flex items-center gap-2 text-gray-500">
            <Loader2 className="h-4 w-4 animate-spin" />
            Checking what will be deleted...
          </span>
        ) : current?.impact === null ? (
          <span>
            Could not load what will be deleted. Everything under this {kind} is deleted with it.
          </span>
        ) : impactParts.length > 0 ? (
          <span>
            This deletes <span className="font-semibold">{impactParts.join(", ")}</span> along with
            the {kind}.
          </span>
        ) : (
          <span>Nothing else is stored under this {kind}.</span>
        )}
      </div>

      <Input
        id="delete-confirm-name"
        label={`Type "${itemName}" to confirm`}
        value={typedName}
        onChange={(e) => setTypedName(e.target.value)}
        placeholder={itemName}
        autoComplete="off"
      />
    </Modal>
  );
}
