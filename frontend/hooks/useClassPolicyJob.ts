"use client";

import { useCallback, useEffect } from "react";
import { useData } from "@/components/providers/DataProvider";
import { ApiError } from "@/services/apiClient";
import { uploadCoursePolicy } from "@/services/classes";
import { dismissJob, getActiveJobForClass } from "@/services/jobs";
import { primeJob, useJob, type UseJobResult } from "./useJob";

export interface ClassPolicyJob extends UseJobResult {
  /** The Course Policy job this class is known to have, running or finished. */
  jobId: string | null;
  /** Uploads the file and starts following its job. Rejects if the upload is refused. */
  start: (file: File) => Promise<void>;
  /** Stops showing a finished job here (e.g. before choosing another file). */
  forget: () => void;
  /** Dismisses a failed job for good: not shown again after a reload or elsewhere (T2.5). */
  dismiss: () => Promise<void>;
}

/**
 * The Course Policy extraction of one class: upload, live progress, and
 * re-attaching to a job that was already running when the page was opened.
 * Applying the result to the app's data is the DataProvider's job, so it
 * happens even when no page is showing the progress. Pass null for "no class".
 */
export function useClassPolicyJob(classId: string | null): ClassPolicyJob {
  const { classPolicyJobs, trackClassPolicyJob, clearClassPolicyJob } = useData();
  const jobId = classId ? classPolicyJobs[classId] ?? null : null;
  const followed = useJob(jobId);

  const attachToActiveJob = useCallback(
    async (id: string): Promise<boolean> => {
      const active = await getActiveJobForClass(id);
      if (!active) return false;
      primeJob(active);
      trackClassPolicyJob(id, active.id);
      return true;
    },
    [trackClassPolicyJob]
  );

  // A job may be running from before this page was opened (or reloaded)
  useEffect(() => {
    if (!classId) return;
    attachToActiveJob(classId).catch(() => {
      // Not reachable right now: the page simply shows no progress
    });
  }, [classId, attachToActiveJob]);

  const start = useCallback(
    async (file: File) => {
      if (!classId) return;
      try {
        const { job_id } = await uploadCoursePolicy(classId, file);
        trackClassPolicyJob(classId, job_id);
      } catch (err) {
        // Already being extracted (started in another tab): follow that one
        if (err instanceof ApiError && err.status === 409) {
          const attached = await attachToActiveJob(classId).catch(() => false);
          if (attached) return;
        }
        throw err;
      }
    },
    [classId, trackClassPolicyJob, attachToActiveJob]
  );

  const forget = useCallback(() => {
    if (classId) clearClassPolicyJob(classId);
  }, [classId, clearClassPolicyJob]);

  const dismiss = useCallback(async () => {
    if (jobId) {
      await dismissJob(jobId).catch(() => {
        // Could not reach the server: it is hidden here, and shows again after a reload
      });
    }
    forget();
  }, [jobId, forget]);

  return { ...followed, jobId, start, forget, dismiss };
}
