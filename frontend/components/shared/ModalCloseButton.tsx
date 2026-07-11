import { X } from "lucide-react";

interface ModalCloseButtonProps {
  onClick: () => void;
  ariaLabel?: string;
}

export function ModalCloseButton({
  onClick,
  ariaLabel = "Close modal",
}: ModalCloseButtonProps) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="flex h-8 w-8 items-center justify-center rounded-full bg-transparent text-gray-500 transition-all duration-200 hover:bg-[#890000] hover:text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#890000] cursor-pointer shrink-0"
      aria-label={ariaLabel}
    >
      <X className="h-4 w-4" strokeWidth={2.5} />
    </button>
  );
}
