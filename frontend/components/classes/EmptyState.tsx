import { SearchX } from "lucide-react";

interface EmptyStateProps {
  query?: string;
  onReset?: () => void;
}

export function EmptyState({ query, onReset }: EmptyStateProps) {
  return (
    <div className="flex flex-col items-center justify-center rounded-2xl border-2 border-dashed border-border/30 bg-secondary-bg/50 px-6 py-16 text-center">
      <div className="mb-4 flex h-16 w-16 items-center justify-center rounded-full bg-border/10">
        <SearchX className="h-7 w-7 text-border" />
      </div>
      <h3 className="text-lg font-semibold text-foreground">
        No classes found
      </h3>
      <p className="mt-2 max-w-sm text-sm text-border">
        {query
          ? `No results match "${query}". Try adjusting your search or filters.`
          : "No classes have been added to this course yet."}
      </p>
      {onReset && query && (
        <button
          onClick={onReset}
          className="mt-4 inline-flex items-center gap-1 rounded-lg px-4 py-2 text-sm font-medium text-primary transition-colors hover:bg-primary/5 focus-visible:outline-2 focus-visible:outline-primary cursor-pointer"
        >
          Clear search
        </button>
      )}
    </div>
  );
}
