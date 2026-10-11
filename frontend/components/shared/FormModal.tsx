"use client";

import { useEffect, type FormEvent, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { cn } from "@/lib/utils";
import { ModalCloseButton } from "./ModalCloseButton";

interface FormModalProps {
  isOpen: boolean;
  onClose: () => void;
  title: string;
  subtitle?: string;
  onSubmit: (e: FormEvent<HTMLFormElement>) => void;
  footer: ReactNode;
  children: ReactNode;
  /** Blocks backdrop / Escape / close-button dismissal (e.g. while saving) */
  disableClose?: boolean;
  className?: string;
}

/**
 * Form dialog with the same layout as the Add Class wizard: fixed header and
 * footer, only the body scrolls, capped at 90vh, full-viewport backdrop.
 */
export function FormModal({
  isOpen,
  onClose,
  title,
  subtitle,
  onSubmit,
  footer,
  children,
  disableClose = false,
  className,
}: FormModalProps) {
  // Lock page scrolling while modal is open, restore on close
  useEffect(() => {
    if (!isOpen) return;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = prevOverflow;
    };
  }, [isOpen]);

  useEffect(() => {
    if (!isOpen || disableClose) return;
    const handleKey = (e: KeyboardEvent) => {
      // Open dropdowns / date pickers consume Escape first
      if (e.key === "Escape" && !e.defaultPrevented) onClose();
    };
    document.addEventListener("keydown", handleKey);
    return () => document.removeEventListener("keydown", handleKey);
  }, [isOpen, disableClose, onClose]);

  if (!isOpen) return null;

  // Portalled to <body> so the backdrop always covers the full viewport
  return createPortal(
    <div className="fixed inset-0 z-[1000] flex items-center justify-center p-3 sm:p-4">
      {/* Backdrop */}
      <div
        className="fixed inset-0 bg-black/60 backdrop-blur-md animate-fade-in motion-reduce:animate-none"
        onClick={!disableClose ? onClose : undefined}
        aria-hidden="true"
      />

      {/* Dialog */}
      <div
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className={cn(
          "relative z-10 flex flex-col w-[min(95vw,600px)] max-h-[90vh] rounded-2xl border border-border/40 bg-white shadow-2xl animate-modal-in motion-reduce:animate-none overflow-hidden",
          className
        )}
      >
        {/* Fixed Header */}
        <div className="shrink-0 px-6 py-5 border-b border-border/20 bg-white flex items-center justify-between">
          <div className="min-w-0 pr-4">
            <h2 className="text-lg sm:text-xl font-semibold text-foreground leading-snug break-words">
              {title}
            </h2>
            {subtitle && <p className="text-xs text-muted-foreground mt-0.5">{subtitle}</p>}
          </div>
          <ModalCloseButton onClick={onClose} disabled={disableClose} />
        </div>

        <form onSubmit={onSubmit} className="flex flex-col flex-1 min-h-0">
          {/* Scrollable Body */}
          <div className="flex-1 overflow-y-auto overflow-x-hidden p-6 custom-scrollbar space-y-4">
            {children}
          </div>

          {/* Fixed Footer */}
          <div className="shrink-0 px-6 py-4 border-t border-border/20 bg-white flex justify-end gap-3">
            {footer}
          </div>
        </form>
      </div>
    </div>,
    document.body
  );
}
