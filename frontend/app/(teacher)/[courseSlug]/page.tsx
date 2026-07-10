"use client";

import { use, useState, useMemo } from "react";
import { Plus } from "lucide-react";
import { Button } from "@/components/shared/Button";
import { BackButton } from "@/components/classes/BackButton";
import { ClassesHeader } from "@/components/classes/ClassesHeader";
import { AcademicYearSection } from "@/components/classes/AcademicYearSection";
import { ClassGrid } from "@/components/classes/ClassGrid";
import { EmptyState } from "@/components/classes/EmptyState";
import { AddClassModal } from "@/components/classes/AddClassModal";
import { UnifiedFilters } from "@/components/classes/UnifiedFilters";
import { DeleteConfirmationModal } from "@/components/shared/DeleteConfirmationModal";
import { useClassFilters } from "@/hooks/useClassFilters";
import { SearchBar } from "@/components/dashboard/SearchBar";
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
  const [editingClass, setEditingClass] = useState<ClassEntry | null>(null);
  const [classToDelete, setClassToDelete] = useState<ClassEntry | null>(null);

  const {
    query,
    setQuery,
    yearFilter,
    setYearFilter,
    streamFilter,
    setStreamFilter,
    groupedByYear,
    resetFilters,
    totalFiltered,
    currentAcademicYear,
  } = useClassFilters(localClasses);

  const totalStudents = useMemo(
    () => localClasses.reduce((sum, c) => sum + c.student_strength, 0),
    [localClasses]
  );

  const handleAddClass = (newClass: ClassEntry) => {
    if (editingClass) {
      setLocalClasses((prev) =>
        prev.map((c) => (c.class_slug === editingClass.class_slug ? newClass : c))
      );
    } else {
      setLocalClasses((prev) => [newClass, ...prev]);
    }
  };

  const handleEditClass = (cls: ClassEntry) => {
    setEditingClass(cls);
    setModalOpen(true);
  };

  const handleDeleteClass = (classSlug: string) => {
    setLocalClasses((prev) => prev.filter((c) => c.class_slug !== classSlug));
    setClassToDelete(null);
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
    <div className="min-h-[calc(100vh-64px)] bg-[#F3F4F6] font-body">
      <div className="mx-auto max-w-7xl px-2 pb-6 pt-2 sm:px-3 sm:pb-8 sm:pt-4 lg:px-4 lg:pb-10 lg:pt-5">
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
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between w-full">
          <SearchBar value={query} onChange={setQuery} className="flex-1 w-full" placeholder="Search classes..." />
          <div className="flex items-center gap-3">
            <UnifiedFilters
              yearFilter={yearFilter}
              setYearFilter={setYearFilter}
              streamFilter={streamFilter}
              setStreamFilter={setStreamFilter}
            />
            <Button
              variant="primary"
              size="md"
              onClick={() => {
                setEditingClass(null);
                setModalOpen(true);
              }}
              aria-label="Add a new class"
              className="transition-all duration-300 transform hover:-translate-y-0.5 hover:shadow-md bg-[#890000] hover:bg-[#890000]/90 text-white whitespace-nowrap"
            >
              <Plus className="h-4 w-4" />
              <span className="hidden sm:inline">Add Class</span>
            </Button>
          </div>
        </div>
      </section>

      {/* Academic Year Sections */}
      <section aria-label="Classes by academic year">
        {totalFiltered === 0 ? (
          <EmptyState query={query} onReset={resetFilters} />
        ) : (
          <div className="space-y-10">
            {groupedByYear.map(({ year, classes }, index) => (
              <AcademicYearSection
                key={year}
                year={year}
                count={classes.length}
                defaultExpanded={year === currentAcademicYear}
              >
                <ClassGrid 
                  classes={classes} 
                  courseSlug={courseSlug} 
                  onEdit={handleEditClass}
                  onDelete={(cls) => setClassToDelete(cls)}
                />
              </AcademicYearSection>
            ))}
          </div>
        )}
      </section>

      {/* Add Class Modal */}
      <AddClassModal
        isOpen={modalOpen}
        onClose={() => {
          setModalOpen(false);
          setEditingClass(null);
        }}
        onAdd={handleAddClass}
        courseSlug={courseSlug}
        initialData={editingClass}
      />
      <DeleteConfirmationModal
        isOpen={!!classToDelete}
        onClose={() => setClassToDelete(null)}
        onConfirm={() => {
          if (classToDelete) {
            handleDeleteClass(classToDelete.class_slug);
          }
        }}
        title="Delete Class"
        itemName={classToDelete?.class_name || ""}
        warningMessage="This action cannot be undone."
      />

      </div>
    </div>
  );
}
