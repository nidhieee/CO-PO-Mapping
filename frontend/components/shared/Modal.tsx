"use client";

import { useEffect, useId, type FormEvent, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { AlertCircle } from "lucide-react";
import { cn } from "@/lib/utils";
import { ModalCloseButton } from "./ModalCloseButton";

/** The one width scale for every dialog. */
const SIZES = {
  sm: "w-[min(95vw,440px)]", // confirmations
  md: "w-[min(95vw,600px)]", // forms and upload dialogs
  lg: "w-[min(95vw,960px)]", // multi-pane panels
  full: "w-[95vw] sm:w-[90vw] h-[90vh]", // review workspaces (question paper review)
} as const;

// Open dialogs, innermost last: Escape closes only the top one, so a confirm
// opened from inside a larger dialog does not close both
const openDialogs: string[] = [];

interface ModalProps {
  isOpen: boolean;
  onClose: () => void;
  title: string;
  subtitle?: string;
  /** Shown beside the title, e.g. a status badge */
  titleExtra?: ReactNode;
  /** A fixed band under the header that does not scroll with the body (e.g. a step bar) */
  headerBelow?: ReactNode;
  size?: keyof typeof SIZES;
  /** Action buttons: secondary first, primary last. Wrap left-aligned extras in `mr-auto`. */
  footer?: ReactNode;
  /** Makes the body and footer one <form>; the primary button is then `type="submit"`. */
  onSubmit?: (e: FormEvent<HTMLFormElement>) => void;
  /** Blocks backdrop / Escape / close-button dismissal (e.g. while saving or extracting). */
  disableClose?: boolean;
  children: ReactNode;
  bodyClassName?: string;
}

/**
 * The single structure shared by every modal, dialog and wizard:
 *
 *   header  title + optional subtitle + close button, with a divider
 *   body    scrolls; 24px padding, 16px between fields
 *   footer  divider; secondary button left of the primary button
 *
 * Capped at 90vh, portalled to <body> with a full-viewport backdrop.
 */
export function Modal({
  isOpen,
  onClose,
  title,
  subtitle,
  titleExtra,
  headerBelow,
  size = "md",
  footer,
  onSubmit,
  disableClose = false,
  children,
  bodyClassName,
}: ModalProps) {
  const titleId = useId();

  // Lock page scrolling while open, restore on close
  useEffect(() => {
    if (!isOpen) return;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = prevOverflow;
    };
  }, [isOpen]);

  useEffect(() => {
    if (!isOpen) return;
    openDialogs.push(titleId);
    return () => {
      const index = openDialogs.lastIndexOf(titleId);
      if (index >= 0) openDialogs.splice(index, 1);
    };
  }, [isOpen, titleId]);

  useEffect(() => {
    if (!isOpen || disableClose) return;
    const handleKey = (e: KeyboardEvent) => {
      // Open dropdowns / date pickers consume Escape first; only the top dialog closes
      if (e.key === "Escape" && !e.defaultPrevented && openDialogs[openDialogs.length - 1] === titleId) {
        onClose();
      }
    };
    document.addEventListener("keydown", handleKey);
    return () => document.removeEventListener("keydown", handleKey);
  }, [isOpen, disableClose, onClose, titleId]);

  if (!isOpen) return null;

  const content = (
    <>
      <div
        className={cn(
          "flex-1 min-h-0 overflow-y-auto overflow-x-hidden p-6 custom-scrollbar space-y-4",
          bodyClassName
        )}
      >
        {children}
      </div>
      {footer && (
        <div className="shrink-0 px-6 py-4 border-t border-border/20 bg-white flex flex-wrap items-center justify-end gap-3">
          {footer}
        </div>
      )}
    </>
  );

  return createPortal(
    <div className="fixed inset-0 z-[1000] flex items-center justify-center p-3 sm:p-4 font-body">
      <div
        className="fixed inset-0 bg-black/60 backdrop-blur-md animate-fade-in motion-reduce:animate-none"
        onClick={!disableClose ? onClose : undefined}
        aria-hidden="true"
      />

      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className={cn(
          "relative z-10 flex flex-col max-h-[90vh] rounded-2xl border border-border/40 bg-white shadow-2xl animate-modal-in motion-reduce:animate-none overflow-hidden",
          SIZES[size]
        )}
      >
        <div className="shrink-0 px-6 py-5 border-b border-border/20 bg-white flex items-center justify-between gap-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <h2
                id={titleId}
                className="text-lg font-semibold font-heading text-foreground leading-snug break-words"
              >
                {title}
              </h2>
              {titleExtra}
            </div>
            {subtitle && <p className="mt-0.5 text-sm text-gray-500">{subtitle}</p>}
          </div>
          <ModalCloseButton onClick={onClose} disabled={disableClose} />
        </div>
        {headerBelow && (
          <div className="shrink-0 border-b border-border/20 bg-white px-6 py-3">{headerBelow}</div>
        )}

        {onSubmit ? (
          <form onSubmit={onSubmit} className="flex flex-col flex-1 min-h-0">
            {content}
          </form>
        ) : (
          <div className="flex flex-col flex-1 min-h-0">{content}</div>
        )}
      </div>
    </div>,
    document.body
  );
}

/** A form- or dialog-level error, shown at the top of a modal body. */
export function ModalError({ children }: { children: ReactNode }) {
  return (
    <div
      role="alert"
      className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700"
    >
      <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
      <span>{children}</span>
    </div>
  );
}
