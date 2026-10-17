import { Check } from "lucide-react";
import { cn } from "@/lib/utils";

export interface CourseOutcomeOption {
  id: string;
  code: string;
  description?: string | null;
}

interface CosTestedPickerProps {
  /** The course policy's COs */
  options: CourseOutcomeOption[];
  value: string[];
  onChange: (coIds: string[]) => void;
  disabled?: boolean;
  /** Shown under the chips */
  hint?: string;
  id?: string;
}

/**
 * "COs tested" of a marks-only assessment (T4.1): a multi-select of the
 * course policy's COs as toggle chips. Its marks count for each chosen CO;
 * at least one is needed before Generate.
 */
export function CosTestedPicker({ options, value, onChange, disabled, hint, id = "cos-tested" }: CosTestedPickerProps) {
  const toggle = (coId: string) =>
    onChange(value.includes(coId) ? value.filter((v) => v !== coId) : [...value, coId]);

  return (
    <div className="space-y-2" role="group" aria-labelledby={`${id}-label`}>
      <p id={`${id}-label`} className="text-sm font-medium text-foreground">
        COs tested
      </p>
      {options.length === 0 ? (
        <p className="text-sm text-muted-foreground">The course policy has no course outcomes yet.</p>
      ) : (
        <div className="flex flex-wrap gap-2">
          {options.map((co) => {
            const selected = value.includes(co.id);
            return (
              <button
                key={co.id}
                type="button"
                aria-pressed={selected}
                disabled={disabled}
                title={co.description || co.code}
                onClick={() => toggle(co.id)}
                className={cn(
                  "inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold transition-colors cursor-pointer disabled:cursor-not-allowed disabled:opacity-60",
                  selected
                    ? "border-primary bg-primary/10 text-primary"
                    : "border-border bg-white text-muted-foreground hover:bg-muted"
                )}
              >
                {selected && <Check className="h-3.5 w-3.5" />}
                {co.code}
              </button>
            );
          })}
        </div>
      )}
      {hint && <p className="text-xs text-muted-foreground">{hint}</p>}
    </div>
  );
}
