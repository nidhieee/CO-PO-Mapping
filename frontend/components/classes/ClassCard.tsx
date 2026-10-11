import Link from "next/link";
import { useState, useRef, useEffect } from "react";
import { Card } from "@/components/shared/Card";
import { InfoBadge } from "@/components/shared/InfoBadge";
import { CardContextMenu } from "@/components/shared/CardContextMenu";
import { UsersIcon, EditIcon, TrashIcon } from "@/components/icons";
import type { ClassEntry } from "@/types/classes";
import { cn } from "@/lib/utils";
import { classLabel } from "@/lib/displayName";
import { classPath } from "@/lib/routes";

interface ClassCardProps {
  classEntry: ClassEntry;
  courseSlug: string;
  onEdit?: (classEntry: ClassEntry) => void;
  onDelete?: (classEntry: ClassEntry) => void;
}

export function ClassCard({ classEntry, courseSlug, onEdit, onDelete }: ClassCardProps) {
  const {
    class_name,
    class_slug,
    division,
    branch,
    semester,
    student_strength,
    academic_year,
  } = classEntry;

  const handleEdit = (e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (onEdit) onEdit(classEntry);
  };

  const handleDelete = (e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (onDelete) onDelete(classEntry);
  };

  const { primary, secondary } = classLabel(classEntry);

  return (
    <Card 
      className="group relative h-full flex flex-col transition-all duration-300 shadow-md hover:-translate-y-1 hover:border-[#890000]/60 hover:shadow-xl border border-transparent bg-white"
    >
      <Link
        href={classPath(courseSlug, class_slug)}
        className="flex flex-col flex-1 p-5 sm:p-6 focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-primary rounded-xl"
        aria-label={`View class ${class_name}, Division ${division}`}
        title={secondary || undefined}
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-2">
          <div className="flex flex-wrap gap-1.5">
            <InfoBadge>Sem-{semester} | Div {division}</InfoBadge>
            {branch && (
              <InfoBadge>{branch}</InfoBadge>
            )}
          </div>
          
          <CardContextMenu>
            <button
              onClick={(e) => {
                e.preventDefault();
                e.stopPropagation();
                if (onEdit) onEdit(classEntry);
              }}
              className="w-full flex items-center gap-2 px-3 py-2 text-sm text-gray-700 hover:bg-gray-100 hover:text-foreground transition-colors cursor-pointer text-left"
            >
              <EditIcon className="h-4 w-4" /> Edit
            </button>
            <button
              onClick={(e) => {
                e.preventDefault();
                e.stopPropagation();
                if (onDelete) onDelete(classEntry);
              }}
              className="w-full flex items-center gap-2 px-3 py-2 text-sm text-[#890000] hover:bg-[#890000]/10 transition-colors cursor-pointer text-left"
            >
              <TrashIcon className="h-4 w-4" /> Delete
            </button>
          </CardContextMenu>
        </div>

        {/* Title */}
        <h3 className="mt-4 text-lg font-bold text-gray-800 leading-snug line-clamp-2 group-hover:text-primary transition-colors duration-300 font-heading">
          {primary}
        </h3>
        {secondary && (
          <p className="mt-1 text-sm text-gray-500 line-clamp-1 font-body">{secondary}</p>
        )}

        {/* Meta row */}
        <div className="mt-auto pt-5 flex items-center gap-1.5 text-sm font-medium text-gray-700 font-body">
          <UsersIcon className="h-4 w-4 text-gray-500" />
          <span>
            {student_strength} {student_strength === 1 ? "Student" : "Students"}
          </span>
        </div>
      </Link>
    </Card>
  );
}
