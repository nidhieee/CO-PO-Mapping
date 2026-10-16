"use client";

import { AlertCircle, RotateCcw } from "lucide-react";
import { Button } from "@/components/shared/Button";

/**
 * A page's data could not be loaded (e.g. 503 "Database unavailable, please
 * try again"): the message and a Retry button, instead of loading skeletons
 * that never end.
 */
export function LoadErrorBanner({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
    >
      <span className="flex items-center gap-2">
        <AlertCircle className="h-4 w-4 shrink-0" />
        {message}
      </span>
      <Button variant="outline" size="sm" className="gap-1.5 bg-white" onClick={onRetry}>
        <RotateCcw className="h-4 w-4" />
        Retry
      </Button>
    </div>
  );
}
