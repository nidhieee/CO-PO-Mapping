"use client";

import { use } from "react";
import { PageHeader } from "@/components/shared/PageHeader";
import { ClassInfo } from "@/components/class-dashboard/ClassInfo";
import { ChartsSection } from "@/components/class-dashboard/ChartsSection";
import { AssessmentGrid, Assessment } from "@/components/class-dashboard/AssessmentGrid";
import { Loader } from "@/components/class-dashboard/Loader";

import { useData } from "@/components/providers/DataProvider";

export default function ClassDashboardPage({
  params,
}: {
  params: Promise<{ courseSlug: string; classSlug: string }>;
}) {
  const resolvedParams = use(params);
  const {
    courses,
    classes,
    assessments: globalAssessments,
    loading,
    error,
    addAssessment,
    updateAssessment,
    deleteAssessment,
  } = useData();

  const classInfoFromCourse = classes[resolvedParams.courseSlug]?.classes.find((c) => c.class_slug === resolvedParams.classSlug);
  const classInfo = classInfoFromCourse || Object.values(classes)
    .flatMap((c) => c.classes)
    .find((c) => c.class_slug === resolvedParams.classSlug);

  const courseInfo = courses.find((c) => c.course_slug === resolvedParams.courseSlug) ||
    (classInfo?.course_id ? courses.find((c) => c.id === classInfo.course_id) : undefined);

  const assessments = globalAssessments[resolvedParams.classSlug] || [];

  const handleAddAssessment = async (newAssessment: Assessment) => {
    await addAssessment(resolvedParams.classSlug, newAssessment);
  };

  const handleEditAssessment = async (updatedAssessment: Assessment) => {
    await updateAssessment(resolvedParams.classSlug, updatedAssessment);
  };

  const handleDeleteAssessment = async (assessmentId: string) => {
    await deleteAssessment(resolvedParams.classSlug, assessmentId);
  };

  const hasDivisionOrSem = Boolean(classInfo && (classInfo.division || classInfo.semester));
  const classDisplayName = classInfo?.class_name?.trim()
    ? classInfo.class_name.trim()
    : hasDivisionOrSem
      ? `Division ${classInfo?.division || "—"} · Semester ${classInfo?.semester ?? "—"}`
      : "Class";

  const courseDisplayName = courseInfo?.course_name || "Course";

  if (loading) {
    return (
      <div className="w-full font-body overflow-visible">
        <div className="w-full space-y-8">
          <Loader />
        </div>
      </div>
    );
  }

  return (
    <div className="w-full font-body animate-in fade-in duration-500 overflow-visible">
      <div className="w-full space-y-8">
        {error && (
          <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {error}
          </div>
        )}
        <PageHeader
          title={classDisplayName}
          breadcrumbs={[
            { label: "Dashboard", href: "/dashboard" },
            { label: courseDisplayName, href: `/${resolvedParams.courseSlug}` },
            { label: classDisplayName }
          ]}
          backButton={{
            href: `/${resolvedParams.courseSlug}`,
            label: "Back to Classes"
          }}
        />

        <ClassInfo 
          courseName={courseDisplayName} 
          division={classInfo?.division ? `Division ${classInfo.division}` : "Division —"}
          semester={classInfo?.semester ? `Semester ${classInfo.semester}` : "Semester —"}
          academicYear={classInfo?.academic_year || "—"}
          classStrength={classInfo?.student_strength}
        />

        <AssessmentGrid 
          assessments={assessments} 
          courseSlug={resolvedParams.courseSlug}
          classSlug={resolvedParams.classSlug}
          onAdd={handleAddAssessment}
          onEdit={handleEditAssessment}
          onDelete={handleDeleteAssessment}
        />

        <ChartsSection />
      </div>
    </div>
  );
}
