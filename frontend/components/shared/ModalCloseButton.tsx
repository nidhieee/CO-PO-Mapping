import { X } from "lucide-react";
import { cn } from "@/lib/utils";

interface ModalCloseButtonProps {
  onClick: () => void;
  ariaLabel?: string;
  disabled?: boolean;
  className?: string;
}

/**
 * The close (×) button of every modal and wizard: a primary-red circle with a
 * white × that looks the same on hover. Only the × rotates 90° on
 * hover/focus, in CSS (`.modal-close-button` / `.modal-close-icon` in
 * globals.css): no React state, and only `transform` is transitioned
 * (200 ms ease-out), so the circle's background is never repainted.
 */
export function ModalCloseButton({
  onClick,
  ariaLabel = "Close modal",
  disabled = false,
  className,
}: ModalCloseButtonProps) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className={cn(
        "modal-close-button flex h-8 w-8 items-center justify-center rounded-full bg-primary text-white",
        "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary cursor-pointer shrink-0",
        "disabled:opacity-30 disabled:pointer-events-none disabled:cursor-not-allowed",
        className
      )}
      aria-label={ariaLabel}
    >
      <X
        className="modal-close-icon block h-4 w-4"
        strokeWidth={2.5}
      />
    </button>
  );
}
