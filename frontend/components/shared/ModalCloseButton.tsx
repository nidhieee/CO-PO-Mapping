import { X } from "lucide-react";
import { cn } from "@/lib/utils";

interface ModalCloseButtonProps {
  onClick: () => void;
  ariaLabel?: string;
  disabled?: boolean;
  className?: string;
}

/**
 * The close (×) button of every modal and wizard. Its circular background is
 * always visible and never changes on hover; only the × rotates 90° on
 * hover/focus and back on leave.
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
        "group flex h-8 w-8 items-center justify-center rounded-full bg-[#F3F4F6] text-gray-600",
        "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#890000] cursor-pointer shrink-0",
        "disabled:opacity-30 disabled:pointer-events-none disabled:cursor-not-allowed",
        className
      )}
      aria-label={ariaLabel}
    >
      <X
        className="h-4 w-4 transition-transform duration-[400ms] ease-in-out group-hover:rotate-90 group-focus-visible:rotate-90 motion-reduce:transform-none motion-reduce:transition-none"
        strokeWidth={2.5}
      />
    </button>
  );
}
