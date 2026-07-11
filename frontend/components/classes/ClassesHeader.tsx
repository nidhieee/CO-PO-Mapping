import { BackButton } from "@/components/classes/BackButton";

interface ClassesHeaderProps {
  courseName: string;
  courseCode: string;
}

export function ClassesHeader({
  courseName,
  courseCode,
}: ClassesHeaderProps) {
  return (
    <section aria-label="Course details header">
      <div className="flex items-center gap-6 w-full">
        <BackButton />
        <div className="min-w-0 flex-shrink-0">
          <h1 className="text-2xl font-bold text-[#1e293b] sm:text-3xl leading-tight">
            {courseName}
          </h1>
        </div>
      </div>
    </section>
  );
}
