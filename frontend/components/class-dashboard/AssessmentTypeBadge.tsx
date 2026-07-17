import { cn } from "@/lib/utils";

interface AssessmentTypeBadgeProps {
  type: string;
  className?: string;
}

export function AssessmentTypeBadge({ type, className }: AssessmentTypeBadgeProps) {
  return (
    <span
      className={cn(
        "inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-semibold border uppercase tracking-wide",
        "bg-[#890000]/10 text-[#890000] border-[#890000]/20",
        className
      )}
    >
      {type}
    </span>
  );
}
