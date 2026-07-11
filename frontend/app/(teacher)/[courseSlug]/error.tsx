"use client";

import { AlertTriangle, RotateCcw } from "lucide-react";
import { Button } from "@/components/shared/Button";

export default function Error({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <div className="mx-auto flex min-h-[60vh] max-w-7xl flex-col items-center justify-center px-4 py-16 text-center sm:px-6 lg:px-8">
      <div className="mb-5 flex h-16 w-16 items-center justify-center rounded-full bg-red-50">
        <AlertTriangle className="h-7 w-7 text-red-500" />
      </div>
      <h2 className="text-xl font-bold text-foreground">
        Something went wrong
      </h2>
      <p className="mt-2 max-w-md text-sm text-border">
        An unexpected error occurred while loading this page. Please try again.
      </p>
      {error.digest && (
        <p className="mt-2 text-xs text-border/60">
          Error ID: <code className="font-mono">{error.digest}</code>
        </p>
      )}
      <Button
        variant="secondary"
        size="sm"
        onClick={reset}
        className="mt-6"
      >
        <RotateCcw className="h-4 w-4" />
        Try Again
      </Button>
    </div>
  );
}
