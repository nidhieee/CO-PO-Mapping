import { Skeleton } from "@/components/shared/Skeleton";
import { Card } from "@/components/shared/Card";

export function Loader() {
  return (
    <div className="space-y-8 animate-pulse">
      {/* Back Button Skeleton */}
      <Skeleton className="h-4 w-24 rounded" />

      {/* Header Skeleton */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <Skeleton className="h-10 w-64 rounded mb-2" />
          <Skeleton className="h-4 w-48 rounded" />
        </div>
      </div>

      {/* Class Info Skeleton */}
      <Card className="p-6">
        <div className="grid grid-cols-2 md:grid-cols-4 gap-6">
          {[1, 2, 3, 4].map((i) => (
            <div key={i}>
              <Skeleton className="h-4 w-20 rounded mb-2" />
              <Skeleton className="h-6 w-32 rounded" />
            </div>
          ))}
        </div>
      </Card>

      {/* Stats Grid Skeleton */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
        {[1, 2, 3, 4].map((i) => (
          <Card key={i} className="p-6">
            <div className="flex items-center justify-between">
              <div>
                <Skeleton className="h-4 w-24 rounded mb-2" />
                <Skeleton className="h-8 w-16 rounded" />
              </div>
              <Skeleton className="h-12 w-12 rounded-full" />
            </div>
          </Card>
        ))}
      </div>

      {/* Charts Skeleton */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {[1, 2, 3, 4].map((i) => (
          <Card key={i} className="p-6">
            <Skeleton className="h-6 w-40 rounded mb-6" />
            <Skeleton className="h-[300px] w-full rounded" />
          </Card>
        ))}
      </div>

      {/* Assessment Grid Header Skeleton */}
      <div className="flex items-center justify-between">
        <Skeleton className="h-8 w-32 rounded" />
        <Skeleton className="h-10 w-40 rounded-lg" />
      </div>

      {/* Assessment Cards Skeleton */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-6">
        {[1, 2, 3].map((i) => (
          <Card key={i} className="p-6">
            <div className="flex items-start justify-between mb-4">
              <div className="w-full">
                <Skeleton className="h-6 w-3/4 rounded mb-2" />
                <Skeleton className="h-4 w-24 rounded-full" />
              </div>
              <Skeleton className="h-8 w-8 rounded" />
            </div>
            
            <div className="grid grid-cols-2 gap-y-3 gap-x-4 mb-4">
              {[1, 2, 3, 4].map((j) => (
                <Skeleton key={j} className="h-4 w-full rounded" />
              ))}
            </div>

            <div className="pt-4 border-t border-border/40 mt-4">
              <Skeleton className="h-4 w-32 rounded" />
            </div>
          </Card>
        ))}
      </div>
    </div>
  );
}
