import { ReactNode } from "react";
import { cn } from "@/lib/utils";

interface InfoBadgeProps {
  children: ReactNode;
  className?: string;
}

export function InfoBadge({ children, className }: InfoBadgeProps) {
  return (
    <span 
      className={cn(
        "inline-flex items-center rounded-md bg-[#890000]/10 px-2.5 py-1 text-xs font-medium text-[#890000] font-body h-6",
        className
      )}
    >
      {children}
    </span>
  );
}
