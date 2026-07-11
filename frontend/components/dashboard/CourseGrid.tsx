import { CourseCard } from "@/components/dashboard/CourseCard";
import type { Course } from "@/types/dashboard";

interface CourseGridProps {
  courses: Course[];
  onEdit?: (course: Course) => void;
  onDelete?: (course: Course) => void;
}

export function CourseGrid({ courses, onEdit, onDelete }: CourseGridProps) {
  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 p-4 -m-4 sm:p-6 sm:-m-6">
      {courses.map((course) => (
        <CourseCard 
          key={course.course_slug} 
          course={course} 
          onEdit={onEdit} 
          onDelete={onDelete} 
        />
      ))}
    </div>
  );
}
