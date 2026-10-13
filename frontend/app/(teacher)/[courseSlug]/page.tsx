"use client";

import { use, useState, useMemo, useEffect } from "react";
import { useSearchParams } from "next/navigation";
import { Plus, GraduationCap, Users, Book, AlertCircle, RotateCcw, Clock, Trash2, ArrowRight, Loader2 } from "lucide-react";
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
import { useRouteRecords } from "@/hooks/useRouteRecords";
import { NotFoundState } from "@/components/shared/NotFoundState";
import { DASHBOARD_PATH } from "@/lib/routes";
import { classLabel, courseLabel } from "@/lib/displayName";
import { useClassPolicyJob } from "@/hooks/useClassPolicyJob";
import { isJobActive } from "@/services/jobs";

/** One class in the "Setup incomplete" list. Shows "Extracting…" while its
 * Course Policy is being extracted in the background (the class becomes
 * active, and leaves this list, when that succeeds). */
function DraftClassRow({
  draft,
  onContinue,
  onDiscard,
}: {
  draft: ClassEntry;
  onContinue: () => void;
  onDiscard: () => void;
}) {
  const cpJob = useClassPolicyJob(draft.id);
  const extracting = isJobActive(cpJob.job);
  const failed = cpJob.job?.status === "failed";
  const names = classLabel(draft);

  return (
    <div className="flex items-center justify-between gap-3 rounded-xl border border-amber-200/80 bg-white p-3.5 shadow-sm">
      <div className="min-w-0 flex-1">
        <p className="font-semibold text-sm text-foreground truncate" title={names.secondary || undefined}>
          {names.primary}
        </p>
        <p className="text-xs text-muted-foreground truncate">
          {draft.division ? `Div ${draft.division} · ` : ""}
          {draft.semester ? `Sem ${draft.semester} · ` : ""}
          {draft.academic_year}
        </p>
        {extracting ? (
          <p className="mt-1 flex items-center gap-1.5 text-xs font-medium text-amber-700">
            <Loader2 className="h-3 w-3 animate-spin motion-reduce:animate-none" />
            <span className="truncate">
              Extracting…{cpJob.job?.status === "running" && cpJob.job.step ? ` ${cpJob.job.step}` : ""}
            </span>
          </p>
        ) : failed ? (
          <p className="mt-1 flex items-center gap-1.5 text-xs font-medium text-red-600">
            <AlertCircle className="h-3 w-3" />
            <span className="truncate">Extraction failed</span>
          </p>
        ) : null}
      </div>
      <div className="flex items-center gap-1.5 shrink-0">
        <Button
          size="sm"
          variant="primary"
          onClick={onContinue}
          className="text-xs px-2.5 py-1 h-8 gap-1 bg-amber-600 hover:bg-amber-700 text-white"
        >
          <span>{extracting ? "View" : "Continue"}</span>
          <ArrowRight className="h-3 w-3" />
        </Button>
        <Button
          size="sm"
          variant="outline"
          onClick={onDiscard}
          disabled={extracting}
          className="text-xs px-2 py-1 h-8 text-slate-500 hover:text-red-600 hover:border-red-200"
          title={extracting ? "Wait for the extraction to finish" : "Discard draft"}
        >
          <Trash2 className="h-3.5 w-3.5" />
        </Button>
      </div>
    </div>
  );
}

export default function CourseClassesPage({
  params,
}: {
  params: Promise<{ courseSlug: string }>;
}) {
  // `courseSlug` is the readable URL segment; `courseId` is what every API call uses
  const { courseSlug } = use(params);
  const searchParams = useSearchParams();
  const { error, addClass, updateClass, deleteClass } = useData();
  const { course: courseInfo, courseData, notFound, resolving } = useRouteRecords({ courseSlug });
  const courseId = courseInfo?.id ?? "";
  // The name the teacher chose to show (full name or abbreviation), and the other one
  const courseNames = courseInfo
    ? courseLabel(courseInfo)
    : { primary: courseData?.course_name || "Course", secondary: "" };

  const localClasses = useMemo(() => courseData?.classes ?? [], [courseData?.classes]);
  const activeClasses = useMemo(
    () => localClasses.filter((c) => c.setup_status !== "draft"),
    [localClasses]
  );
  const draftClasses = useMemo(
    () => localClasses.filter((c) => c.setup_status === "draft"),
    [localClasses]
  );

  const [modalOpen, setModalOpen] = useState(false);
  const [modalStep, setModalStep] = useState<1 | 2>(1);
  const [editingClass, setEditingClass] = useState<ClassEntry | null>(null);
  const [classToDelete, setClassToDelete] = useState<ClassEntry | null>(null);

  // Resume draft from query param if provided
  useEffect(() => {
    const resumeId = searchParams.get("resumeDraft");
    if (!resumeId || draftClasses.length === 0) return;

    const targetDraft = draftClasses.find((c) => c.id === resumeId || c.class_slug === resumeId);
    if (!targetDraft) return;

    const timer = setTimeout(() => {
      setEditingClass(targetDraft);
      setModalStep(2);
      setModalOpen(true);
    }, 0);

    return () => clearTimeout(timer);
  }, [searchParams, draftClasses]);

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
  } = useClassFilters(activeClasses);

  const handleAddClass = async (newClass: ClassEntry, policyFile?: File | null) => {
    if (editingClass) {
      await updateClass(courseId, newClass);
    } else {
      await addClass(courseId, newClass, policyFile);
    }
  };

  const handleEditClass = (cls: ClassEntry) => {
    setEditingClass(cls);
    setModalOpen(true);
  };

  const handleConfirmDelete = async () => {
    if (!classToDelete) return;
    await deleteClass(courseId, classToDelete.id);
  };

  if (resolving) {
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

  // Unknown slug in the URL
  if (notFound || !courseInfo) {
    return <NotFoundState what="Course" backHref={DASHBOARD_PATH} backLabel="Back to Dashboard" />;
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
          title={courseNames.primary}
          subtitle={courseNames.secondary || undefined}
          breadcrumbs={[
            { label: "Dashboard", href: "/dashboard" },
            { label: courseNames.primary }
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
            value={courseInfo?.number_of_classes ?? courseData?.total_classes ?? 0}
            description="Number of classes"
            icon={<GraduationCap className="h-6 w-6" />}
          />
          <StatCard
            title="Total Students"
            value={courseInfo?.student_count ?? courseData?.total_students ?? 0}
            description="Total enrolled students"
            icon={<Users className="h-6 w-6" />}
          />
        </div>
      </section>

      {/* Setup Incomplete Section (Draft Classes) */}
      {draftClasses.length > 0 && (
        <section aria-label="Setup incomplete classes" className="mb-6">
          <div className="rounded-2xl border border-amber-200 bg-amber-50/60 p-4 sm:p-5 shadow-sm">
            <div className="flex items-center gap-2 mb-3">
              <Clock className="h-5 w-5 text-amber-600 shrink-0" />
              <h3 className="text-sm font-semibold text-amber-900">
                Setup incomplete ({draftClasses.length})
              </h3>
              <span className="text-xs text-amber-700 hidden sm:inline">
                These classes need a Course Policy before they can be used.
              </span>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
              {draftClasses.map((draft) => (
                <DraftClassRow
                  key={draft.id}
                  draft={draft}
                  onContinue={() => {
                    setEditingClass(draft);
                    setModalStep(2);
                    setModalOpen(true);
                  }}
                  onDiscard={() => setClassToDelete(draft)}
                />
              ))}
            </div>
          </div>
        </section>
      )}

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
                setModalStep(1);
                setModalOpen(true);
              }}
              aria-label="Add a new class"
              className="transition-all duration-300 transform hover:-translate-y-0.5 hover:shadow-md bg-primary hover:bg-primary/90 text-white whitespace-nowrap"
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
          setModalStep(1);
        }}
        onAdd={handleAddClass}
        courseId={courseId}
        courseSlug={courseSlug}
        initialData={editingClass}
        initialStep={modalStep}
      />
      <DeleteConfirmationModal
        isOpen={!!classToDelete}
        onClose={() => setClassToDelete(null)}
        onConfirm={handleConfirmDelete}
        kind="class"
        itemId={classToDelete?.id || ""}
        itemName={classToDelete ? classLabel(classToDelete).primary : ""}
      />

      </div>
    </div>
  );
}
