"use client";

import { useEffect, useRef, useState } from "react";
import { AlertCircle, CheckCircle2, CopyPlus, Loader2, X } from "lucide-react";
import { Button } from "@/components/shared/Button";
import { ApiError } from "@/services/apiClient";
import * as questionsApi from "@/services/questions";
import { dismissJob, getActiveJobForAssessment } from "@/services/jobs";
import { primeJob, useJob } from "@/hooks/useJob";

const ADD_SET = "add_set";

interface AddQuestionSetProps {
  assessmentId: string;
  /** Another job of the paper is running (an upload or replace) */
  disabled?: boolean;
  /** A set was added: the review shows it */
  onAdded?: (labels: string[]) => void;
}

/**
 * "Add another set" (M2.5): uploads another set (A / B) of the question
 * paper; it is extracted in the background like the paper and saved for
 * comparison only. Follows its job, also when the page is opened while it runs.
 */
export function AddQuestionSet({ assessmentId, disabled = false, onAdded }: AddQuestionSetProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [jobId, setJobId] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  // The upload request's own error; the job's failure is read from the job
  const [uploadError, setUploadError] = useState<string | null>(null);
  const job = useJob(jobId);

  useEffect(() => {
    let ignore = false;
    getActiveJobForAssessment(assessmentId)
      .then((active) => {
        if (ignore || !active || active.mode !== ADD_SET) return;
        primeJob(active);
        setJobId(active.id);
      })
      .catch(() => {
        // Not reachable right now: no progress shown
      });
    return () => {
      ignore = true;
    };
  }, [assessmentId]);

  const onAddedRef = useRef(onAdded);
  useEffect(() => {
    onAddedRef.current = onAdded;
  });

  const status = job.job?.status;
  const added =
    status === "succeeded" ? ((job.job?.result?.set_labels as string[] | undefined) ?? []).filter(Boolean) : null;
  const error = uploadError ?? (status === "failed" ? job.job?.error || "Extracting the set failed." : null);
  const running = starting || (jobId !== null && status !== "failed" && status !== "succeeded");

  // Tell the page once per finished job
  const succeededJobId = status === "succeeded" ? jobId : null;
  useEffect(() => {
    if (succeededJobId) onAddedRef.current?.(added ?? []);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [succeededJobId]);

  const pick = async (file: File | undefined) => {
    if (!file) return;
    setUploadError(null);
    setJobId(null);
    setStarting(true);
    try {
      const { job_id } = await questionsApi.uploadQuestionSet(assessmentId, file);
      setJobId(job_id);
    } catch (err) {
      setUploadError(err instanceof ApiError ? err.message : "Could not upload the set.");
    } finally {
      setStarting(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  };

  const dismiss = async () => {
    if (jobId && status === "failed") await dismissJob(jobId).catch(() => null);
    setJobId(null);
    setUploadError(null);
  };

  return (
    <div className="space-y-2">
      <input
        ref={inputRef}
        type="file"
        accept="application/pdf,.pdf"
        className="hidden"
        onChange={(e) => void pick(e.target.files?.[0])}
      />
      <Button
        variant="outline"
        size="sm"
        className="gap-2"
        disabled={disabled || running}
        onClick={() => inputRef.current?.click()}
        title="Upload Set B (or another set) of this question paper to compare it with this one"
      >
        {running ? <Loader2 className="h-4 w-4 animate-spin motion-reduce:animate-none" /> : <CopyPlus className="h-4 w-4" />}
        Add another set
      </Button>

      {running && (
        <p className="flex items-center gap-2 text-xs text-muted-foreground">
          Extracting the set{job.job?.status === "running" && job.job.step ? ` — ${job.job.step}` : "…"}
        </p>
      )}
      {added && added.length > 0 && !running && (
        <p className="flex items-center gap-1.5 text-xs text-emerald-700">
          <CheckCircle2 className="h-3.5 w-3.5" />
          Set {added.join(", ")} added. Compare the sets in Review question paper.
        </p>
      )}
      {error && (
        <div role="alert" className="flex items-start justify-between gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
          <span className="flex items-start gap-1.5">
            <AlertCircle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
            {error}
          </span>
          <button type="button" aria-label="Dismiss" onClick={() => void dismiss()} className="cursor-pointer hover:text-red-900">
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}
    </div>
  );
}
