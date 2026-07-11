import { forwardRef, type InputHTMLAttributes, type ReactNode } from "react";
import { cn } from "@/lib/utils";

interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  icon?: ReactNode;
  label?: string;
  error?: string;
}

const Input = forwardRef<HTMLInputElement, InputProps>(
  ({ className, icon, label, id, error, required, ...props }, ref) => {
    return (
      <div className="w-full">
        {label && (
          <label
            htmlFor={id}
            className="mb-1.5 block text-sm font-medium text-foreground"
          >
            {label}
            {required && <span className="text-[#890000] ml-1 text-[13px] align-top">*</span>}
          </label>
        )}
        <div className="relative">
          {icon && (
            <div className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-border">
              {icon}
            </div>
          )}
          <input
            ref={ref}
            id={id}
            required={required}
            className={cn(
              "w-full rounded-xl border bg-white",
              "px-4 py-2.5 text-sm text-foreground",
              "placeholder:text-border",
              "transition-all duration-200",
              "focus:outline-none focus:ring-2 min-h-[44px]",
              error 
                ? "border-red-400 focus:ring-red-200 focus:border-red-400" 
                : "border-border/60 focus:border-primary/50 focus:ring-primary/20",
              icon && "pl-10",
              className
            )}
            {...props}
          />
        </div>
        {error && <p className="mt-1 text-xs text-red-500">{error}</p>}
      </div>
    );
  }
);

Input.displayName = "Input";

export { Input };
export type { InputProps };
