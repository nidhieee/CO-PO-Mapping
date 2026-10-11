import { AlertTriangle, CheckCircle2 } from "lucide-react";
import { AssessmentTypeBadge } from "./AssessmentTypeBadge";
import type { CreateFromPolicyOutcome } from "./AssessmentGrid";

/** Shown after a Course Policy is extracted: the assessment cards created
 * from its assessment scheme, or the warning when none could be created. */
export function CreatedAssessmentsList({ created, warning }: CreateFromPolicyOutcome) {
  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm font-semibold text-emerald-800">
        <CheckCircle2 className="h-5 w-5 text-emerald-600 shrink-0" />
        <span>Course Policy extracted successfully</span>
      </div>

      {warning && (
        <div className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">
          <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5 text-amber-600" />
          <span>{warning}</span>
        </div>
      )}

      {created.length > 0 && (
        <div className="space-y-2">
          <p className="text-sm font-medium text-foreground">
            {created.length} assessment{created.length === 1 ? "" : "s"} created from the course policy
          </p>
          <ul className="rounded-xl border border-border/40 divide-y divide-border/20 bg-white">
            {created.map((a) => (
              <li key={a.id} className="flex items-center justify-between gap-3 px-4 py-2.5">
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium text-foreground">{a.name}</p>
                  {a.sourceNote && (
                    <p className="text-xs text-muted-foreground">{a.sourceNote}</p>
                  )}
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  <AssessmentTypeBadge type={a.type} />
                  <span className="text-xs text-muted-foreground whitespace-nowrap">
                    {a.totalMarks} marks
                  </span>
                </div>
              </li>
            ))}
          </ul>
          <p className="text-xs text-muted-foreground">
            You can edit or delete any of these on the class page.
          </p>
        </div>
      )}
    </div>
  );
}
