import Link from "next/link";
import { Card } from "@/components/shared/Card";
import { InfoBadge } from "@/components/shared/InfoBadge";
import { CardContextMenu } from "@/components/shared/CardContextMenu";
import { Users, Edit2, Trash2 } from "lucide-react";
import type { Course } from "@/types/dashboard";
import { courseLabel } from "@/lib/displayName";
import { coursePath } from "@/lib/routes";

interface CourseCardProps {
  course: Course;
  onEdit?: (course: Course) => void;
  onDelete?: (course: Course) => void;
}

export function CourseCard({ course, onEdit, onDelete }: CourseCardProps) {
  const handleEdit = (e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (onEdit) onEdit(course);
  };

  const handleDelete = (e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (onDelete) onDelete(course);
  };

  const { primary, secondary } = courseLabel(course);

  return (
    <Card 
      className="group relative h-full flex flex-col transition-all duration-300 shadow-md hover:-translate-y-1 hover:border-accent-blue hover:shadow-xl border border-transparent bg-white"
    >
      <Link
        href={coursePath(course.course_slug)}
        className="flex flex-col flex-1 p-5 sm:p-6 focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-primary rounded-xl"
        aria-label={`View course ${course.course_name} (${course.course_code})`}
        title={secondary || undefined}
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-2">
          <InfoBadge>{course.course_code}</InfoBadge>
          
          <CardContextMenu>
            <button
              onClick={handleEdit}
              className="w-full flex items-center gap-2 px-3 py-2 text-sm text-gray-700 hover:bg-gray-100 hover:text-foreground transition-colors cursor-pointer text-left"
            >
              <Edit2 className="h-4 w-4" /> Edit
            </button>
            <button
              onClick={handleDelete}
              className="w-full flex items-center gap-2 px-3 py-2 text-sm text-primary hover:bg-primary/10 transition-colors cursor-pointer text-left"
            >
              <Trash2 className="h-4 w-4" /> Delete
            </button>
          </CardContextMenu>
        </div>

        {/* Title */}
        <h3 className="mt-4 text-lg font-bold text-[#1e293b] leading-snug line-clamp-2 transition-colors duration-300 font-heading group-hover:text-primary">
          {primary}
        </h3>
        {secondary && (
          <p className="mt-1 text-sm text-gray-500 line-clamp-1 font-body">{secondary}</p>
        )}

        {/* Meta row */}
        <div className="mt-auto pt-5 flex items-center gap-3 text-sm font-medium text-gray-600 font-body">
          <div className="flex items-center gap-1.5">
            <span>
              {course.number_of_classes}{" "}
              {course.number_of_classes === 1 ? "Class" : "Classes"}
            </span>
          </div>
          <span className="text-gray-300">•</span>
          <div className="flex items-center gap-1.5">
            <Users className="h-4 w-4 text-gray-400" />
            <span>
              {course.student_count ?? 0}{" "}
              {(course.student_count ?? 0) === 1 ? "Student" : "Students"}
            </span>
          </div>
        </div>
      </Link>
    </Card>
  );
}
