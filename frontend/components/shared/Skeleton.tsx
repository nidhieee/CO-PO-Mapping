import { cn } from "@/lib/utils";

interface SkeletonProps {
  className?: string;
  rounded?: "sm" | "md" | "lg" | "full" | "xl" | "2xl";
}

export function Skeleton({ className, rounded = "md" }: SkeletonProps) {
  const roundedClass: Record<string, string> = {
    sm: "rounded-sm",
    md: "rounded-md",
    lg: "rounded-lg",
    xl: "rounded-xl",
    "2xl": "rounded-2xl",
    full: "rounded-full",
  };

  return (
    <div
      className={cn(
        "animate-skeleton-pulse bg-border/25",
        roundedClass[rounded],
        className
      )}
      aria-hidden="true"
    />
  );
}
