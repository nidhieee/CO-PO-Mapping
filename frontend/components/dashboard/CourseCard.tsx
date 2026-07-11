import Link from "next/link";
import { Card } from "@/components/shared/Card";
import { InfoBadge } from "@/components/shared/InfoBadge";
import { CardContextMenu } from "@/components/shared/CardContextMenu";
import { UsersIcon, EditIcon, TrashIcon } from "@/components/icons";
import type { Course } from "@/types/dashboard";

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

  return (
    <Card 
      className="group relative h-full flex flex-col transition-all duration-300 shadow-md hover:-translate-y-1 hover:border-[#890000]/60 hover:shadow-xl border border-transparent bg-white"
    >
      <Link
        href={`/${course.course_slug}`}
        className="flex flex-col flex-1 p-5 sm:p-6 focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-primary rounded-xl"
        aria-label={`View course ${course.course_name} (${course.course_code})`}
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-2">
          <InfoBadge>{course.course_code}</InfoBadge>
          
          <CardContextMenu>
            <button
              onClick={(e) => {
                e.preventDefault();
                e.stopPropagation();
                if (onEdit) onEdit(course);
              }}
              className="w-full flex items-center gap-2 px-3 py-2 text-sm text-gray-700 hover:bg-gray-100 hover:text-foreground transition-colors cursor-pointer text-left"
            >
              <EditIcon className="h-4 w-4" /> Edit
            </button>
            <button
              onClick={(e) => {
                e.preventDefault();
                e.stopPropagation();
                if (onDelete) onDelete(course);
              }}
              className="w-full flex items-center gap-2 px-3 py-2 text-sm text-[#890000] hover:bg-[#890000]/10 transition-colors cursor-pointer text-left"
            >
              <TrashIcon className="h-4 w-4" /> Delete
            </button>
          </CardContextMenu>
        </div>

        {/* Title */}
        <h3 className="mt-4 text-lg font-bold text-[#1e293b] leading-snug line-clamp-2 transition-colors duration-300 font-heading group-hover:text-[#890000]">
          {course.course_name}
        </h3>

        {/* Meta row */}
        <div className="mt-auto pt-5 flex items-center gap-1.5 text-sm font-medium text-gray-700 font-body">
          <UsersIcon className="h-4 w-4 text-gray-500" />
          <span>
            {course.number_of_classes}{" "}
            {course.number_of_classes === 1 ? "Class" : "Classes"}
          </span>
        </div>
      </Link>
    </Card>
  );
}
