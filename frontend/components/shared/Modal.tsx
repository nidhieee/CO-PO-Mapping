"use client";

import { useEffect, useRef, type ReactNode } from "react";
import { cn } from "@/lib/utils";
import { ModalCloseButton } from "./ModalCloseButton";

interface ModalProps {
  isOpen: boolean;
  onClose: () => void;
  title?: string;
  children: ReactNode;
  className?: string;
  contentClassName?: string;
}

export function Modal({
  isOpen,
  onClose,
  title,
  children,
  className,
  contentClassName,
}: ModalProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;

    if (isOpen) {
      dialog.showModal();
      document.body.style.overflow = "hidden";
    } else {
      dialog.close();
      document.body.style.overflow = "";
    }

    return () => {
      document.body.style.overflow = "";
    };
  }, [isOpen]);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;

    const handleClose = () => {
      document.body.style.overflow = "";
      onClose();
    };
    dialog.addEventListener("close", handleClose);
    return () => dialog.removeEventListener("close", handleClose);
  }, [onClose]);

  return (
    <dialog
      ref={dialogRef}
      className={cn(
        "m-auto rounded-2xl border border-border/40 bg-white p-0 shadow-xl",
        "backdrop:bg-black/60 backdrop:backdrop-blur-md",
        "w-[min(90vw,480px)]",
        "animate-modal-in motion-reduce:animate-none",
        className
      )}
      aria-label={title || "Dialog"}
    >
      <div className={cn("p-6", contentClassName)}>
        {title ? (
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-lg font-semibold text-foreground">{title}</h2>
            <ModalCloseButton onClick={onClose} />
          </div>
        ) : (
          <ModalCloseButton onClick={onClose} className="absolute right-3 top-3 z-10" />
        )}
        {children}
      </div>
    </dialog>
  );
}
