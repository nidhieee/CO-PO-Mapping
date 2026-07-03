import { Skeleton } from "@/components/shared/Skeleton";

export function ClassesLoader() {
  return (
    <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 sm:py-8 lg:px-8 lg:py-10 animate-fade-in">
      {/* Back button skeleton */}
      <Skeleton className="mb-5 h-5 w-36" rounded="md" />

      {/* Header skeleton */}
      <div className="mb-8">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div className="flex-1 space-y-3">
            <div className="flex items-center gap-2.5">
              <Skeleton className="h-9 w-9" rounded="lg" />
              <Skeleton className="h-6 w-16" rounded="md" />
            </div>
            <Skeleton className="h-8 w-72" rounded="md" />
            <Skeleton className="h-4 w-56" rounded="md" />
          </div>
          <div className="flex gap-3 mt-2 sm:mt-0">
            <Skeleton className="h-14 w-24" rounded="lg" />
            <Skeleton className="h-14 w-24" rounded="lg" />
          </div>
        </div>
      </div>

      {/* Controls row skeleton */}
      <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <Skeleton className="h-11 w-full sm:max-w-xs" rounded="full" />
        <div className="flex gap-2">
          <Skeleton className="h-11 w-36" rounded="full" />
          <Skeleton className="h-11 w-32" rounded="lg" />
        </div>
      </div>

      {/* Separator */}
      <div className="mb-6 border-t border-border/15" />

      {/* Academic year skeleton */}
      <div className="space-y-6">
        {[1, 2].map((section) => (
          <div key={section}>
            <div className="flex items-center gap-3 mb-4">
              <Skeleton className="h-8 w-8" rounded="lg" />
              <Skeleton className="h-5 w-44" rounded="md" />
              <Skeleton className="h-5 w-16" rounded="full" />
            </div>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
              {Array.from({ length: section === 1 ? 3 : 2 }).map((_, i) => (
                <div
                  key={i}
                  className="rounded-xl border border-border/20 p-5"
                >
                  <div className="flex items-start justify-between mb-2">
                    <Skeleton className="h-5 w-28" rounded="md" />
                    <Skeleton className="h-4 w-4" rounded="sm" />
                  </div>
                  <div className="flex gap-1.5 mb-3.5">
                    <Skeleton className="h-5 w-14" rounded="md" />
                    <Skeleton className="h-5 w-14" rounded="md" />
                  </div>
                  <div className="space-y-2 mb-4">
                    <Skeleton className="h-3.5 w-40" rounded="md" />
                    <Skeleton className="h-3.5 w-24" rounded="md" />
                  </div>
                  <div className="border-t border-border/10 pt-3">
                    <Skeleton className="h-3 w-28" rounded="md" />
                  </div>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
