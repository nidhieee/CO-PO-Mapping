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
        className="group flex w-full items-start gap-3 rounded-lg py-2 text-left transition-colors hover:bg-secondary-bg/50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary cursor-pointer px-1"
        aria-expanded={expanded}
      >
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-[#890000]/10 text-[#890000] mt-0.5">
          <CalendarDays className="h-5 w-5" />
        </div>
        <div className="flex flex-col flex-1">
          <div className="flex items-center gap-1.5">
            <h3 className="text-lg font-semibold text-foreground font-heading">
              Academic Year {year}
            </h3>
            <ChevronDown
              className={cn(
                "h-4 w-4 text-[#890000] group-hover:text-[#6a0000] transition-all duration-300 mt-0.5",
                expanded && "rotate-180"
              )}
            />
          </div>
          <span className="text-sm font-medium text-gray-500 font-body">
            {count} {count === 1 ? "class" : "classes"}
          </span>
        </div>
      </button>

      <div
        className={cn(
          "transition-all duration-300 ease-in-out",
          expanded ? "max-h-[2000px] opacity-100 mt-3" : "max-h-0 opacity-0 overflow-hidden"
        )}
      >
        {children}
      </div>
    </section>
  );
}
