"use client";

import { use, useState, useMemo, useEffect } from "react";
import { useRouter } from "next/navigation";
import { Plus, GraduationCap, Users, Book, AlertCircle, RotateCcw } from "lucide-react";
import { Button } from "@/components/shared/Button";
import { StatCard } from "@/components/dashboard/StatCard";
import { PageHeader } from "@/components/shared/PageHeader";
import { AcademicYearSection } from "@/components/classes/AcademicYearSection";
import { ClassGrid } from "@/components/classes/ClassGrid";
import { EmptyState } from "@/components/classes/EmptyState";
import { AddClassModal } from "@/components/classes/AddClassModal";
import { UnifiedFilters } from "@/components/classes/UnifiedFilters";
import { DeleteConfirmationModal } from "@/components/shared/DeleteConfirmationModal";
import { useClassFilters } from "@/hooks/useClassFilters";
import { SearchBar } from "@/components/dashboard/SearchBar";
import type { ClassEntry } from "@/types/classes";
import { useData } from "@/components/providers/DataProvider";
import { ClassesLoader } from "@/components/classes/ClassesLoader";
import * as classesApi from "@/services/classes";

export default function CourseClassesPage({
  params,
}: {
  params: Promise<{ courseSlug: string }>;
}) {
  const { courseSlug } = use(params);
  const router = useRouter();
  const { courses, classes, loading, error, addClass, updateClass, deleteClass } = useData();

  const courseInfo = courses.find((c) => c.course_slug === courseSlug);
  const courseData = classes[courseSlug];

  // If a class UUID was entered as the route segment, detect and redirect to /<courseId>/<classId>
  useEffect(() => {
    if (!loading && !courseData && !courseInfo) {
      classesApi.getClass(courseSlug)
        .then((cls) => {
          if (cls && cls.course_id) {
            router.replace(`/${cls.course_id}/${cls.id}`);
          }
        })
        .catch(() => {
          // Not a class UUID, leave not-found UI
        });
    }
  }, [loading, courseData, courseInfo, courseSlug, router]);

  const localClasses = useMemo(() => courseData?.classes ?? [], [courseData?.classes]);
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

  const handleAddClass = async (newClass: ClassEntry, policyFile?: File | null) => {
    if (editingClass) {
      await updateClass(courseSlug, newClass);
    } else {
      await addClass(courseSlug, newClass, policyFile);
    }
  };

  const handleEditClass = (cls: ClassEntry) => {
    setEditingClass(cls);
    setModalOpen(true);
  };

  const handleDeleteClass = async (classSlug: string) => {
    try {
      await deleteClass(courseSlug, classSlug);
      setClassToDelete(null);
    } catch {
      setClassToDelete(null);
    }
  };

  if (loading) {
    return <ClassesLoader />;
  }

  // Error state if loading failed (backend unreachable / error)
  if (error && !courseData && !courseInfo) {
    return (
      <div className="w-full font-body overflow-visible">
        <div className="w-full space-y-6 sm:space-y-8">
          <section className="mb-8">
            <PageHeader 
              title="Course"
              breadcrumbs={[
                { label: "Dashboard", href: "/dashboard" },
                { label: "Course" }
              ]}
              backButton={{ href: "/dashboard", label: "Back to Dashboard" }}
            />
          </section>
          <div className="mt-12 flex flex-col items-center justify-center text-center space-y-4">
            <div className="flex h-16 w-16 items-center justify-center rounded-full bg-red-100 text-red-600">
              <AlertCircle className="h-8 w-8" />
            </div>
            <p className="text-base font-semibold text-gray-800">
              Could not load this course. Is the backend running?
            </p>
            <p className="text-sm text-gray-500 max-w-md">
              {error}
            </p>
            <Button variant="primary" size="md" onClick={() => window.location.reload()} className="gap-2">
              <RotateCcw className="h-4 w-4" />
              Retry
            </Button>
          </div>
        </div>
      </div>
    );
  }

  // Fallback if course not found
  if (!courseData && !courseInfo) {
    return (
      <div className="w-full font-body overflow-visible">
        <div className="w-full space-y-6 sm:space-y-8">
          <section className="mb-8">
            <PageHeader 
              title="Course Not Found"
              breadcrumbs={[
                { label: "Dashboard", href: "/dashboard" },
                { label: "Course Not Found" }
              ]}
              backButton={{ href: "/dashboard", label: "Back to Dashboard" }}
            />
          </section>
          <div className="mt-12 flex flex-col items-center justify-center text-center">
            <div className="mb-4 flex h-16 w-16 items-center justify-center rounded-full bg-border/10">
              <Book className="h-7 w-7 text-border" />
            </div>
            <p className="mt-2 max-w-sm text-sm text-border">
              The requested course could not be found.
            </p>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="w-full font-body overflow-visible">
      <div className="w-full space-y-6 sm:space-y-8">
      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}
      {/* Header */}
      <section className="mb-8">
        <PageHeader 
          title={courseInfo?.course_name || courseData?.course_name || "Course"}
          breadcrumbs={[
            { label: "Dashboard", href: "/dashboard" },
            { label: courseInfo?.course_name || courseData?.course_name || "Course" }
          ]}
          backButton={{
            href: "/dashboard",
            label: "Back to Dashboard"
          }}
        />
      </section>

      {/* Course Statistics */}
      <section className="mb-6">
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6 w-full">
          <StatCard
            title="Course ID"
            value={courseInfo?.course_code || courseData?.course_code || "-"}
            description="Course code"
            icon={<Book className="h-6 w-6" />}
          />
          <StatCard
            title="Total Classes"
            value={localClasses.length}
            description="Number of classes"
            icon={<GraduationCap className="h-6 w-6" />}
          />
          <StatCard
            title="Total Students"
            value={totalStudents}
            description="Total enrolled students"
            icon={<Users className="h-6 w-6" />}
          />
        </div>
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
            {groupedByYear.map(({ year, classes }) => (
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
            return handleDeleteClass(classToDelete.class_slug);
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
