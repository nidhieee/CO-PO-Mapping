import { SearchIcon } from "@/components/icons";
import {
  EMPTY_SEARCH_TITLE,
  EMPTY_SEARCH_DESCRIPTION,
} from "@/constants/dashboard";

interface EmptyStateProps {
  query?: string;
}

export function EmptyState({ query }: EmptyStateProps) {
  return (
    <div className="flex flex-col items-center justify-center rounded-2xl border-2 border-dashed border-border/30 bg-secondary-bg/50 px-6 py-16 text-center">
      <div className="mb-4 flex h-16 w-16 items-center justify-center rounded-full bg-border/10">
        <SearchIcon className="h-7 w-7 text-border" />
      </div>
      <h3 className="text-lg font-semibold text-foreground">
        {EMPTY_SEARCH_TITLE}
      </h3>
      <p className="mt-2 max-w-sm text-sm text-border">
        {query
          ? `No results for "${query}". ${EMPTY_SEARCH_DESCRIPTION}`
          : EMPTY_SEARCH_DESCRIPTION}
      </p>
    </div>
  );
}
