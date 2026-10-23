import type { ReactNode } from "react";
import { AlertCircle, CheckCircle2, Clock, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";
import type { JobRead } from "@/services/jobs";

/** Shown while a background extraction job runs: the worker keeps going
 * when the page is left (T1.3), so leaving is safe (NEW-12). */
export const BACKGROUND_EXTRACTION_NOTICE =
  "You can leave this page. Extraction continues in the background.";

interface ExtractionProgressProps {
  /** Icon shown inside the spinner, e.g. <FileText className="h-7 w-7 text-primary absolute" /> */
  icon: ReactNode;
  title: string;
  notice: string;
  steps: string[];
  /** Index of the step running now; -1 when none has started yet. */
  currentStep: number;
  elapsedSeconds: number;
  /** Extra line under the notice, e.g. that the job is still queued. */
  hint?: string;
}

/** The progress screen of every extraction / validation dialog: spinner,
 * a notice, the steps (done / current / pending) and an elapsed timer. */
export function ExtractionProgress({
  icon,
  title,
  notice,
  steps,
  currentStep,
  elapsedSeconds,
  hint,
}: ExtractionProgressProps) {
  return (
    <div className="py-2 flex flex-col items-center text-center space-y-6">
      <div className="relative flex items-center justify-center">
        <div className="h-16 w-16 rounded-full border-4 border-primary/20 border-t-primary animate-spin motion-reduce:animate-none" />
        {icon}
      </div>

      <div className="space-y-2">
        <h3 className="text-base font-semibold text-foreground">{title}</h3>
        <p className="text-xs font-medium text-amber-600 bg-amber-50 px-3 py-1.5 rounded-lg border border-amber-200 inline-block">
          {notice}
        </p>
        {hint && <p className="text-xs text-gray-500">{hint}</p>}
      </div>

      <div className="w-full bg-slate-50 border border-slate-200 rounded-xl p-4 text-left space-y-2 text-sm">
        {steps.map((stepName, idx) => {
          const isDone = idx < currentStep;
          const isCurrent = idx === currentStep;
          return (
            <div
              key={stepName}
              className={cn(
                "flex items-center gap-3 py-1 px-2 rounded-lg transition-colors",
                isCurrent && "bg-primary/10 text-primary font-medium",
                isDone && "text-emerald-700",
                !isDone && !isCurrent && "text-slate-400"
              )}
            >
              {isDone ? (
                <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
              ) : isCurrent ? (
                <Loader2 className="h-4 w-4 text-primary animate-spin motion-reduce:animate-none shrink-0" />
              ) : (
                <Clock className="h-4 w-4 text-slate-300 shrink-0" />
              )}
              <span>{stepName}</span>
            </div>
          );
        })}
      </div>

      <div className="flex items-center gap-2 text-xs font-mono text-gray-500 bg-slate-100 px-3 py-1.5 rounded-full">
        <Clock className="h-3.5 w-3.5" />
        <span>
          Elapsed: {Math.floor(elapsedSeconds / 60)}:{(elapsedSeconds % 60).toString().padStart(2, "0")}
        </span>
      </div>
    </div>
  );
}

interface JobProgressProps {
  icon: ReactNode;
  title: string;
  /** The job being followed (hooks/useJob.ts); null until it has been read once. */
  job: JobRead | null;
  /** Steps to list before the job has been read. */
  fallbackSteps: string[];
  elapsedSeconds: number;
}

/** The progress screen of a background extraction job: the job's real
 * steps — done, running, pending — and the time since the upload. */
export function JobProgress({ icon, title, job, fallbackSteps, elapsedSeconds }: JobProgressProps) {
  const queued = !job || job.status === "queued";
  return (
    <ExtractionProgress
      icon={icon}
      title={title}
      notice={BACKGROUND_EXTRACTION_NOTICE}
      hint={queued ? "Queued — waiting for its turn to start." : undefined}
      steps={job?.steps.length ? job.steps : fallbackSteps}
      currentStep={queued ? -1 : job.step_index}
      elapsedSeconds={elapsedSeconds}
    />
  );
}

interface ExtractionFailureProps {
  title: string;
  message: string;
  /** Reassurance shown under the message, e.g. that nothing was deleted. */
  note?: ReactNode;
}

/** The failure box of every extraction / validation dialog. */
export function ExtractionFailure({ title, message, note }: ExtractionFailureProps) {
  return (
    <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-red-800 space-y-2">
      <div className="flex items-center gap-2 text-sm font-semibold">
        <AlertCircle className="h-4 w-4 text-red-600 shrink-0" />
        <span>{title}</span>
      </div>
      <p className="text-sm text-red-700">{message}</p>
      {note && <p className="text-xs text-red-700">{note}</p>}
    </div>
  );
}
