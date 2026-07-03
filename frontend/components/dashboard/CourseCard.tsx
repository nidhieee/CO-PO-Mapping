import Link from "next/link";
import { Card } from "@/components/shared/Card";
import { ChevronRightIcon, CalendarIcon, UsersIcon, FolderIcon } from "@/components/icons";
import { formatDate } from "@/lib/utils";
import type { Course } from "@/types/dashboard";

interface CourseCardProps {
  course: Course;
}

export function CourseCard({ course }: CourseCardProps) {
  return (
    <Card hoverable className="group relative">
      <Link
        href={`/courses/${course.course_slug}`}
        className="block p-5 sm:p-6 focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-primary rounded-xl"
        aria-label={`View course ${course.course_name} (${course.course_code})`}
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-2">
          <span className="inline-flex items-center rounded-md bg-primary/8 px-2.5 py-1 text-xs font-semibold text-primary">
            {course.course_code}
          </span>
          <ChevronRightIcon className="h-4 w-4 text-border transition-transform duration-200 group-hover:translate-x-0.5 group-hover:text-primary" />
        </div>

        {/* Title */}
        <h3 className="mt-3 text-base font-semibold text-foreground leading-snug line-clamp-2 group-hover:text-primary transition-colors duration-200">
          {course.course_name}
        </h3>

        {/* Semester */}
        <p className="mt-1.5 text-sm text-border">{course.semester}</p>

        {/* Meta row */}
        <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-border/20 pt-3">
          <div className="flex items-center gap-1.5 text-xs text-border">
            <UsersIcon className="h-3.5 w-3.5" />
            <span>
              {course.number_of_classes}{" "}
              {course.number_of_classes === 1 ? "Class" : "Classes"}
            </span>
          </div>
          <div className="flex items-center gap-1.5 text-xs text-border">
            <CalendarIcon className="h-3.5 w-3.5" />
            <span>{formatDate(course.last_updated)}</span>
          </div>
        </div>
      </Link>
    </Card>
  );
}
