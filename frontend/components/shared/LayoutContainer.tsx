import { ReactNode } from "react";
import { cn } from "@/lib/utils";

interface LayoutContainerProps {
  children: ReactNode;
  className?: string;
}

export function LayoutContainer({ children, className }: LayoutContainerProps) {
  return (
    <div
      className={cn(
        "mx-auto w-full max-w-[1800px] px-4 md:px-6 lg:px-8 2xl:px-10",
        className
      )}
    >
      {children}
    </div>
  );
}
