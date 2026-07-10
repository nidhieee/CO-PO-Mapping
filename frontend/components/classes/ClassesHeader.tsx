import { BookOpen, Users, GraduationCap } from "lucide-react";
import { StatCard } from "@/components/dashboard/StatCard";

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
      <div className="flex flex-col gap-6 lg:flex-row lg:items-center lg:justify-between w-full">
        <div className="min-w-0 flex-shrink-0 w-full lg:w-auto lg:min-w-[30%]">
          <div className="flex items-center gap-2.5 mb-2">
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
        </div>

        {/* Summary Stats */}
        <div className="flex gap-4 sm:gap-6 mt-4 lg:mt-0 shrink-0">
          <div className="w-[150px] sm:w-[180px]">
            <StatCard
              title="Classes"
              value={totalClasses}
              description="Total classes"
              icon={<GraduationCap className="h-6 w-6" />}
              className="p-4 sm:p-4"
            />
          </div>
          <div className="w-[150px] sm:w-[180px]">
            <StatCard
              title="Students"
              value={totalStudents}
              description="Total enrolled"
              icon={<Users className="h-6 w-6" />}
              className="p-4 sm:p-4"
            />
          </div>
        </div>
      </div>
    </section>
  );
}
