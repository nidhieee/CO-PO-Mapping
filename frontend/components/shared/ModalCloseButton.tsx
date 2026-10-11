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
 * hover/focus (Tailwind v4's `transition-transform` includes `rotate`).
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
        "group flex h-8 w-8 items-center justify-center rounded-full bg-primary text-white transform-gpu",
        "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary cursor-pointer shrink-0",
        "disabled:opacity-30 disabled:pointer-events-none disabled:cursor-not-allowed",
        className
      )}
      aria-label={ariaLabel}
    >
      <X
        className="block h-4 w-4 transform-gpu will-change-transform backface-hidden transition-transform duration-300 ease-out group-hover:rotate-90 group-focus-visible:rotate-90 motion-reduce:transition-none motion-reduce:group-hover:rotate-0 motion-reduce:group-focus-visible:rotate-0"
        strokeWidth={2.5}
      />
    </button>
  );
}
