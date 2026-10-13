"use client";

import { useCallback, useSyncExternalStore } from "react";
import { ApiError } from "@/services/apiClient";
import { getJob, isJobFinished, type JobRead } from "@/services/jobs";

/** How often a job that has not finished is read again. */
export const JOB_POLL_MS = 2000;

const JOB_GONE_MESSAGE = "This extraction no longer exists. Please upload the file again.";

export interface JobSnapshot {
  job: JobRead | null;
  /** Set when the job can no longer be read (e.g. its class was deleted). */
  error: string | null;
  /** Local time (ms) the job was last read — the base for the elapsed timer. */
  receivedAt: number;
}

const EMPTY: JobSnapshot = { job: null, error: null, receivedAt: 0 };

interface Entry {
  snapshot: JobSnapshot;
  listeners: Set<() => void>;
  timer: ReturnType<typeof setTimeout> | null;
  inFlight: boolean;
}

// One poller per job id, shared by everything on the page that watches it
// (the dialog showing the steps, the provider that applies the result, ...).
const entries = new Map<string, Entry>();

function entryFor(jobId: string): Entry {
  let entry = entries.get(jobId);
  if (!entry) {
    entry = { snapshot: EMPTY, listeners: new Set(), timer: null, inFlight: false };
    entries.set(jobId, entry);
  }
  return entry;
}

function isSettled(entry: Entry): boolean {
  return entry.snapshot.error !== null || isJobFinished(entry.snapshot.job);
}

async function poll(jobId: string): Promise<void> {
  const entry = entryFor(jobId);
  entry.timer = null;
  if (entry.inFlight || isSettled(entry) || entry.listeners.size === 0) return;

  entry.inFlight = true;
  try {
    const job = await getJob(jobId);
    entry.snapshot = { job, error: null, receivedAt: Date.now() };
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) {
      entry.snapshot = { job: null, error: JOB_GONE_MESSAGE, receivedAt: Date.now() };
    }
    // Anything else (server restarting, network blip): keep what we know and try again
  } finally {
    entry.inFlight = false;
  }

  for (const listener of [...entry.listeners]) listener();
  if (!isSettled(entry) && entry.listeners.size > 0) {
    entry.timer = setTimeout(() => void poll(jobId), JOB_POLL_MS);
  }
}

/** The last known state of a job (without subscribing). */
export function getJobSnapshot(jobId: string): JobSnapshot {
  return entries.get(jobId)?.snapshot ?? EMPTY;
}

/** Stores a job that was just read some other way (e.g. from a /jobs/active
 * endpoint), so watchers show it at once instead of waiting for a poll. */
export function primeJob(job: JobRead): void {
  const entry = entryFor(job.id);
  if (isSettled(entry)) return;
  entry.snapshot = { job, error: null, receivedAt: Date.now() };
  for (const listener of [...entry.listeners]) listener();
}

/** Calls `listener` whenever the job changes, polling every 2 s until it has
 * finished. Returns the function that stops watching. */
export function watchJob(jobId: string, listener: () => void): () => void {
  const entry = entryFor(jobId);
  entry.listeners.add(listener);
  if (entry.timer === null && !entry.inFlight) void poll(jobId);
  return () => {
    entry.listeners.delete(listener);
    if (entry.listeners.size === 0 && entry.timer !== null) {
      clearTimeout(entry.timer);
      entry.timer = null;
    }
  };
}

const noSubscription = () => () => {};

function subscribeToSeconds(callback: () => void) {
  const interval = setInterval(callback, 1000);
  return () => clearInterval(interval);
}

const nowSeconds = () => Math.floor(Date.now() / 1000);

export interface UseJobResult {
  /** null until the job has been read once */
  job: JobRead | null;
  /** Set when the job can no longer be read */
  error: string | null;
  /** Seconds since the upload; stops when the job finishes */
  elapsedSeconds: number;
}

/**
 * Follows a background extraction job: reads it every 2 s until it has
 * succeeded or failed. Pass null when there is no job to follow.
 */
export function useJob(jobId: string | null): UseJobResult {
  const subscribe = useCallback(
    (listener: () => void) => (jobId ? watchJob(jobId, listener) : () => {}),
    [jobId]
  );
  const getSnapshot = useCallback(() => (jobId ? getJobSnapshot(jobId) : EMPTY), [jobId]);
  const snapshot = useSyncExternalStore(subscribe, getSnapshot, () => EMPTY);

  // Tick once a second between polls, only while the job is still going
  const ticking = snapshot.job !== null && !isJobFinished(snapshot.job);
  const now = useSyncExternalStore(
    ticking ? subscribeToSeconds : noSubscription,
    nowSeconds,
    () => 0
  );

  let elapsedSeconds = snapshot.job?.elapsed_seconds ?? 0;
  if (ticking) {
    elapsedSeconds += Math.max(0, now - Math.floor(snapshot.receivedAt / 1000));
  }

  return { job: snapshot.job, error: snapshot.error, elapsedSeconds };
}
