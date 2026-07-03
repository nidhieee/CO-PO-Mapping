import { LogoIcon } from "@/components/icons";
import { Skeleton } from "@/components/shared/Skeleton";

export function DashboardLoader() {
  return (
    <div className="fixed inset-0 z-[100] flex flex-col bg-white animate-fade-in">
      {/* Skeleton Navbar */}
      <div className="border-b border-border/20 px-4 sm:px-6 lg:px-8">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between">
          <div className="flex items-center gap-2.5">
            <Skeleton className="h-8 w-8" rounded="lg" />
            <Skeleton className="hidden h-5 w-28 sm:block" rounded="md" />
          </div>
          <div className="flex items-center gap-3">
            <Skeleton className="h-9 w-28" rounded="lg" />
            <Skeleton className="h-10 w-10" rounded="full" />
          </div>
        </div>
      </div>

      {/* Main content skeleton */}
      <div className="flex-1 overflow-hidden">
        <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
          {/* Centered branding */}
          <div className="mb-10 flex flex-col items-center justify-center gap-3 pt-8">
            <div className="animate-pulse-slow">
              <LogoIcon width={56} height={56} />
            </div>
            <Skeleton className="h-4 w-32" rounded="md" />
          </div>

          {/* Greeting skeleton */}
          <div className="mb-8 space-y-2">
            <Skeleton className="h-8 w-72" rounded="md" />
            <Skeleton className="h-4 w-56" rounded="md" />
          </div>

          {/* Stats skeleton */}
          <div className="mb-8 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {[1, 2, 3].map((i) => (
              <div
                key={i}
                className="rounded-xl border border-border/20 p-5 sm:p-6"
              >
                <div className="flex items-start gap-4">
                  <Skeleton className="h-12 w-12 shrink-0" rounded="xl" />
                  <div className="flex-1 space-y-2">
                    <Skeleton className="h-3.5 w-24" rounded="md" />
                    <Skeleton className="h-8 w-16" rounded="md" />
                    <Skeleton className="h-3 w-36" rounded="md" />
                  </div>
                </div>
              </div>
            ))}
          </div>

          {/* Course header + search skeleton */}
          <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
            <Skeleton className="h-7 w-36" rounded="md" />
            <Skeleton className="h-11 w-full max-w-md" rounded="full" />
          </div>

          {/* Course cards skeleton */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {[1, 2, 3, 4].map((i) => (
              <div
                key={i}
                className="rounded-xl border border-border/20 p-5 sm:p-6"
              >
                <Skeleton className="h-6 w-16 mb-3" rounded="md" />
                <Skeleton className="h-5 w-full mb-1.5" rounded="md" />
                <Skeleton className="h-4 w-24 mb-4" rounded="md" />
                <div className="border-t border-border/10 pt-3 flex gap-4">
                  <Skeleton className="h-3.5 w-20" rounded="md" />
                  <Skeleton className="h-3.5 w-24" rounded="md" />
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
