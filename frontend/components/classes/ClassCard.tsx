import Link from "next/link";
import {
  Users,
  Calendar,
  GitBranch,
  BookMarked,
  ChevronRight,
} from "lucide-react";
import { Card } from "@/components/shared/Card";
import { formatDate } from "@/lib/utils";
import type { ClassEntry } from "@/types/classes";

interface ClassCardProps {
  classEntry: ClassEntry;
  courseSlug: string;
}

export function ClassCard({ classEntry, courseSlug }: ClassCardProps) {
  const {
    class_name,
    class_slug,
    division,
    branch,
    semester,
    student_strength,
    last_updated,
  } = classEntry;

  return (
    <Card hoverable className="group relative">
      <Link
        href={`/courses/${courseSlug}/classes/${class_slug}`}
        className="block p-5 focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-primary rounded-xl"
        aria-label={`View class ${class_name}, Division ${division}`}
      >
        {/* Top row: name + arrow */}
        <div className="flex items-start justify-between gap-2">
          <h4 className="text-base font-semibold text-foreground leading-snug group-hover:text-primary transition-colors duration-200">
            {class_name}
          </h4>
          <ChevronRight className="h-4 w-4 shrink-0 text-border transition-transform duration-200 group-hover:translate-x-0.5 group-hover:text-primary mt-0.5" />
        </div>

        {/* Division badge */}
        <div className="mt-2 flex items-center gap-1.5">
          <span className="inline-flex items-center rounded-md bg-primary/8 px-2 py-0.5 text-xs font-semibold text-primary">
            Div {division}
          </span>
          <span className="inline-flex items-center rounded-md bg-secondary-bg border border-border/20 px-2 py-0.5 text-xs font-medium text-border">
            Sem {semester}
          </span>
        </div>

        {/* Details */}
        <div className="mt-3.5 space-y-2">
          <div className="flex items-center gap-2 text-xs text-border">
            <GitBranch className="h-3.5 w-3.5 shrink-0" />
            <span className="truncate">{branch}</span>
          </div>
          <div className="flex items-center gap-2 text-xs text-border">
            <Users className="h-3.5 w-3.5 shrink-0" />
            <span>
              {student_strength} {student_strength === 1 ? "Student" : "Students"}
            </span>
          </div>
        </div>

        {/* Footer meta */}
        <div className="mt-4 flex items-center gap-1.5 border-t border-border/15 pt-3 text-xs text-border/80">
          <Calendar className="h-3 w-3 shrink-0" />
          <span>{formatDate(last_updated)}</span>
        </div>
      </Link>
    </Card>
  );
}
