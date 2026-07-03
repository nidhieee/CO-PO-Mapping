import { BookOpen, Users, GraduationCap } from "lucide-react";

interface ClassesHeaderProps {
  courseName: string;
  courseCode: string;
  totalClasses: number;
  totalStudents: number;
}

export function ClassesHeader({
  courseName,
  courseCode,
  totalClasses,
  totalStudents,
}: ClassesHeaderProps) {
  return (
    <section aria-label="Course details header">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2.5 mb-1.5">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-primary/8 text-primary">
              <BookOpen className="h-5 w-5" />
            </div>
            <span className="inline-flex items-center rounded-md bg-primary/8 px-2.5 py-1 text-xs font-semibold text-primary">
              {courseCode}
            </span>
          </div>
          <h1 className="text-2xl font-bold text-foreground sm:text-3xl leading-tight">
            {courseName}
          </h1>
          <p className="mt-1.5 text-sm text-border">
            Manage classes, divisions, and student groups for this course.
          </p>
        </div>

        {/* Summary pills */}
        <div className="flex items-center gap-3 sm:gap-4 mt-2 sm:mt-1">
          <div className="flex items-center gap-2 rounded-lg border border-border/30 bg-secondary-bg/60 px-3 py-2">
            <GraduationCap className="h-4 w-4 text-primary" />
            <div className="text-center">
              <p className="text-lg font-bold text-foreground leading-none">{totalClasses}</p>
              <p className="text-[11px] text-border mt-0.5">Classes</p>
            </div>
          </div>
          <div className="flex items-center gap-2 rounded-lg border border-border/30 bg-secondary-bg/60 px-3 py-2">
            <Users className="h-4 w-4 text-primary" />
            <div className="text-center">
              <p className="text-lg font-bold text-foreground leading-none">{totalStudents}</p>
              <p className="text-[11px] text-border mt-0.5">Students</p>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
