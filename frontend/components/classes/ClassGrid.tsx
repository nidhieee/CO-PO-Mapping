import type { ClassEntry } from "@/types/classes";
import { ClassCard } from "./ClassCard";

interface ClassGridProps {
  classes: ClassEntry[];
  courseSlug: string;
  onEdit?: (classEntry: ClassEntry) => void;
  onDelete?: (classEntry: ClassEntry) => void;
}

export function ClassGrid({ classes, courseSlug, onEdit, onDelete }: ClassGridProps) {
  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 p-4 sm:p-6">
      {classes.map((cls) => (
        <ClassCard
          key={cls.class_slug}
          classEntry={cls}
          courseSlug={courseSlug}
          onEdit={onEdit}
          onDelete={onDelete}
        />
      ))}
    </div>
  );
}
