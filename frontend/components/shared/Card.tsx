import { forwardRef, type HTMLAttributes } from "react";
import { cn } from "@/lib/utils";

interface CardProps extends HTMLAttributes<HTMLDivElement> {
  hoverable?: boolean;
}

const Card = forwardRef<HTMLDivElement, CardProps>(
  ({ className, hoverable = false, children, ...props }, ref) => {
    return (
      <div
        ref={ref}
        className={cn(
          "rounded-xl bg-white border border-border/40 shadow-sm",
          "transition-all duration-200 ease-in-out",
          hoverable && [
            "hover:shadow-md hover:border-accent-blue",
            "hover:-translate-y-0.5",
            "focus-within:shadow-md focus-within:border-accent-blue/40",
          ],
          className
        )}
        {...props}
      >
        {children}
      </div>
    );
  }
);

Card.displayName = "Card";

export { Card };
export type { CardProps };
