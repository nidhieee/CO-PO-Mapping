import { cn } from "@/lib/utils";
import type { DisplayNameChoice as Choice } from "@/lib/displayName";

interface DisplayNameChoiceProps {
  /** Unique per form, used as the radio group name. */
  name: string;
  value: Choice;
  onChange: (value: Choice) => void;
  className?: string;
}

const OPTIONS: { value: Choice; label: string }[] = [
  { value: "full", label: "Full name" },
  { value: "abbreviation", label: "Abbreviation" },
];

/** Radio group "Show on cards: Full name / Abbreviation" for courses and classes. */
export function DisplayNameChoice({ name, value, onChange, className }: DisplayNameChoiceProps) {
  return (
    <fieldset className={cn("w-full", className)}>
      <legend className="mb-1.5 block text-sm font-medium text-foreground">Show on cards</legend>
      <div className="flex flex-wrap gap-3">
        {OPTIONS.map((option) => (
          <label
            key={option.value}
            className={cn(
              "flex flex-1 items-center gap-2 rounded-xl border bg-white px-4 py-2.5 text-sm min-h-[44px] cursor-pointer transition-all duration-200",
              value === option.value
                ? "border-primary/50 ring-2 ring-primary/20 text-foreground"
                : "border-border/60 text-foreground hover:border-border"
            )}
          >
            <input
              type="radio"
              name={name}
              value={option.value}
              checked={value === option.value}
              onChange={() => onChange(option.value)}
              className="h-4 w-4 accent-primary"
            />
            {option.label}
          </label>
        ))}
      </div>
    </fieldset>
  );
}
