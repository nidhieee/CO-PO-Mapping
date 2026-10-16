"use client";

import { useCallback, useState } from "react";
import { Loader2, Lock, LockOpen } from "lucide-react";
import { Button } from "@/components/shared/Button";
import type { UnlockImpact } from "@/services/coursePolicies";
import { Input } from "@/components/shared/Input";
import { Modal } from "@/components/shared/Modal";

const CONFIRM_WORD = "i-verify";

interface VerifyConfirmModalProps {
  isOpen: boolean;
  /** "course policy", "question paper" */
  what: string;
  busy: boolean;
  onClose: () => void;
  onConfirm: () => void;
}

/** "Mark as verified?": explains the lock and asks for "i-verify" to be typed (DEC-61). */
export function VerifyConfirmModal({ isOpen, what, busy, onClose, onConfirm }: VerifyConfirmModalProps) {
  const [typed, setTyped] = useState("");
  // Each opening starts with an empty field
  const [wasOpen, setWasOpen] = useState(isOpen);
  if (wasOpen !== isOpen) {
    setWasOpen(isOpen);
    if (isOpen) setTyped("");
  }
  const matches = typed.trim().toLowerCase() === CONFIRM_WORD;

  return (
    <Modal
      isOpen={isOpen}
      onClose={onClose}
      title="Mark as verified?"
      size="sm"
      disableClose={busy}
      footer={
        <>
          <Button variant="outline" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button variant="primary" onClick={onConfirm} disabled={!matches || busy}>
            {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Lock className="h-4 w-4" />}
            Verify and lock
          </Button>
        </>
      }
    >
      <p className="text-sm text-gray-600">
        Once verified, this {what} is locked. You won&apos;t be able to edit, replace or re-verify it. Only an
        admin can unlock it.
      </p>
      <Input
        id={`verify-${what.replace(/\s+/g, "-")}-confirm`}
        label={`Type "${CONFIRM_WORD}" to confirm`}
        value={typed}
        onChange={(e) => setTyped(e.target.value)}
        placeholder={CONFIRM_WORD}
        autoComplete="off"
      />
    </Modal>
  );
}

interface UnlockConfirmModalProps {
  isOpen: boolean;
  what: string;
  busy: boolean;
  /** The results the unlock deletes (T2.4); null while they are being counted */
  impact?: UnlockImpact | null;
  /** Whose results: "this assessment" or "every assessment of this class" */
  scope?: string;
  onClose: () => void;
  onConfirm: () => void;
}

function plural(n: number, word: string): string {
  return `${n} ${word}${n === 1 ? "" : "s"}`;
}

/** The admin's "Unlock this …?" confirmation, with what it deletes. */
export function UnlockConfirmModal({
  isOpen,
  what,
  busy,
  impact,
  scope = "this assessment",
  onClose,
  onConfirm,
}: UnlockConfirmModalProps) {
  const counting = impact === null;
  const deletes = impact ? impact.calculations + impact.reports > 0 : false;
  return (
    <Modal
      isOpen={isOpen}
      onClose={onClose}
      title={`Unlock this ${what}?`}
      size="sm"
      disableClose={busy}
      footer={
        <>
          <Button variant="outline" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button variant="danger" onClick={onConfirm} disabled={busy || counting}>
            {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <LockOpen className="h-4 w-4" />}
            Unlock
          </Button>
        </>
      }
    >
      <p className="text-sm text-gray-600">
        It goes back to Not verified. Its teacher can then edit or replace it, and has to review and verify it
        again.
      </p>
      {impact !== undefined && (
        <div
          className={
            deletes
              ? "rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700"
              : "rounded-xl border border-border/40 bg-secondary-bg p-3 text-sm text-slate-600"
          }
        >
          {counting ? (
            <span className="flex items-center gap-2 text-gray-500">
              <Loader2 className="h-4 w-4 animate-spin" />
              Checking what will be deleted…
            </span>
          ) : deletes && impact ? (
            <>
              Unlocking also deletes the results built on it, for {scope}:{" "}
              <span className="font-semibold">{plural(impact.calculations, "attainment calculation")}</span> and{" "}
              <span className="font-semibold">{plural(impact.reports, "report")}</span>. This cannot be undone.
            </>
          ) : (
            <>No attainment results depend on it, so nothing else is deleted.</>
          )}
        </div>
      )}
    </Modal>
  );
}

/**
 * What an admin unlock would delete, read when the confirm opens:
 * `request(load)` starts counting (impact null), then holds the counts;
 * if they cannot be read the confirm simply shows none (undefined).
 */
export function useUnlockImpact() {
  const [impact, setImpact] = useState<UnlockImpact | null | undefined>(undefined);
  const request = useCallback((load: () => Promise<UnlockImpact>) => {
    setImpact(null);
    load().then(setImpact, () => setImpact(undefined));
  }, []);
  return { impact, request };
}
