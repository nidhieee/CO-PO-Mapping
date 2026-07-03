"use client";

import { useState } from "react";
import { CalendarDays, ChevronDown } from "lucide-react";
import { cn } from "@/lib/utils";
import type { ClassEntry } from "@/types/classes";

interface AcademicYearSectionProps {
  year: string;
  count: number;
  defaultExpanded?: boolean;
  children: React.ReactNode;
}

export function AcademicYearSection({
  year,
  count,
  defaultExpanded = true,
  children,
}: AcademicYearSectionProps) {
  const [expanded, setExpanded] = useState(defaultExpanded);

  return (
    <section aria-label={`Academic Year ${year}`}>
      <button
        onClick={() => setExpanded(!expanded)}
        className="group flex w-full items-center gap-3 rounded-lg py-2 text-left transition-colors hover:bg-secondary-bg/50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary cursor-pointer px-1"
        aria-expanded={expanded}
      >
        <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-primary/8 text-primary">
          <CalendarDays className="h-4 w-4" />
        </div>
        <div className="flex flex-1 items-center gap-2">
          <h3 className="text-base font-semibold text-foreground">
            Academic Year {year}
          </h3>
          <span className="inline-flex items-center justify-center rounded-full bg-border/15 px-2 py-0.5 text-xs font-medium text-border">
            {count} {count === 1 ? "class" : "classes"}
          </span>
        </div>
        <ChevronDown
          className={cn(
            "h-4 w-4 text-border transition-transform duration-200",
            expanded && "rotate-180"
          )}
        />
      </button>

      <div
        className={cn(
          "overflow-hidden transition-all duration-300 ease-in-out",
          expanded ? "max-h-[2000px] opacity-100 mt-3" : "max-h-0 opacity-0"
        )}
      >
        {children}
      </div>
    </section>
  );
}
