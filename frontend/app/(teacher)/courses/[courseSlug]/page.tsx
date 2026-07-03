"use client";

import { use, useState, useMemo } from "react";
import { Plus } from "lucide-react";
import { Button } from "@/components/shared/Button";
import { BackButton } from "@/components/classes/BackButton";
import { ClassesHeader } from "@/components/classes/ClassesHeader";
import { SearchBar } from "@/components/classes/SearchBar";
import { FilterButton } from "@/components/classes/FilterButton";
import { AcademicYearSection } from "@/components/classes/AcademicYearSection";
import { ClassGrid } from "@/components/classes/ClassGrid";
import { EmptyState } from "@/components/classes/EmptyState";
import { AddClassModal } from "@/components/classes/AddClassModal";
import { useClassFilters } from "@/hooks/useClassFilters";
import classesDataRaw from "@/mock/classes.json";
import type { CourseClassesData, ClassEntry } from "@/types/classes";

const classesData = classesDataRaw as Record<string, CourseClassesData>;

export default function CourseClassesPage({
  params,
}: {
  params: Promise<{ courseSlug: string }>;
}) {
  const { courseSlug } = use(params);

  const courseData = classesData[courseSlug];

  const [localClasses, setLocalClasses] = useState<ClassEntry[]>(
    courseData?.classes ?? []
  );
  const [modalOpen, setModalOpen] = useState(false);

  const {
    query,
    setQuery,
    sortBy,
    setSortBy,
    groupedByYear,
    resetFilters,
    totalFiltered,
  } = useClassFilters(localClasses);

  const totalStudents = useMemo(
    () => localClasses.reduce((sum, c) => sum + c.student_strength, 0),
    [localClasses]
  );

  const handleAddClass = (newClass: ClassEntry) => {
    setLocalClasses((prev) => [newClass, ...prev]);
  };

  // Fallback if course not found
  if (!courseData) {
    return (
      <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 sm:py-8 lg:px-8 lg:py-10">
        <BackButton />
        <div className="mt-12 flex flex-col items-center justify-center text-center">
          <div className="mb-4 flex h-16 w-16 items-center justify-center rounded-full bg-border/10">
            <Plus className="h-7 w-7 text-border" />
          </div>
          <h1 className="text-xl font-bold text-foreground">
            Course Not Found
          </h1>
          <p className="mt-2 max-w-sm text-sm text-border">
            The course <code className="font-mono text-primary">{courseSlug}</code> could not be found.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 sm:py-8 lg:px-8 lg:py-10">
      {/* Back Navigation */}
      <div className="mb-5">
        <BackButton />
      </div>

      {/* Header */}
      <section className="mb-6">
        <ClassesHeader
          courseName={courseData.course_name}
          courseCode={courseData.course_code}
          totalClasses={localClasses.length}
          totalStudents={totalStudents}
        />
      </section>

      {/* Controls Row */}
      <section className="mb-6">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <SearchBar value={query} onChange={setQuery} />
          <div className="flex items-center gap-2">
            <FilterButton value={sortBy} onChange={setSortBy} />
            <Button
              variant="primary"
              size="sm"
              onClick={() => setModalOpen(true)}
              aria-label="Add a new class"
            >
              <Plus className="h-4 w-4" />
              <span className="hidden sm:inline">Add Class</span>
            </Button>
          </div>
        </div>
      </section>

      {/* Separator */}
      <div className="mb-6 border-t border-border/15" />

      {/* Academic Year Sections */}
      <section aria-label="Classes by academic year">
        {totalFiltered === 0 ? (
          <EmptyState query={query} onReset={resetFilters} />
        ) : (
          <div className="space-y-6">
            {groupedByYear.map(({ year, classes }, index) => (
              <AcademicYearSection
                key={year}
                year={year}
                count={classes.length}
                defaultExpanded={index === 0}
              >
                <ClassGrid classes={classes} courseSlug={courseSlug} />
              </AcademicYearSection>
            ))}
          </div>
        )}
      </section>

      {/* Add Class Modal */}
      <AddClassModal
        isOpen={modalOpen}
        onClose={() => setModalOpen(false)}
        onAdd={handleAddClass}
        courseSlug={courseSlug}
      />
    </div>
  );
}
