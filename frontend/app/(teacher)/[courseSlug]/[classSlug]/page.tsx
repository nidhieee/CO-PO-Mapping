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

  const courseInfo = courses.find((c) => c.course_slug === resolvedParams.courseSlug);
  const classInfo = classes[resolvedParams.courseSlug]?.classes.find((c) => c.class_slug === resolvedParams.classSlug);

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

  // Format slugs into readable names
  const courseName = resolvedParams.courseSlug
    .split('-')
    .filter(word => word !== '')
    .map(word => word.charAt(0).toUpperCase() + word.slice(1))
    .join(' ');
    
  const className = resolvedParams.classSlug
    .split('-')
    .filter(word => word !== '')
    .map(word => word.charAt(0).toUpperCase() + word.slice(1))
    .join(' ');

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
          title={className}
          breadcrumbs={[
            { label: "Dashboard", href: "/dashboard" },
            { label: courseInfo?.course_name || courseName, href: `/${resolvedParams.courseSlug}` },
            { label: className }
          ]}
          backButton={{
            href: `/${resolvedParams.courseSlug}`,
            label: "Back to Classes"
          }}
        />

        <ClassInfo 
          courseName={courseInfo?.course_name || courseName} 
          division={classInfo?.division ? `Division ${classInfo.division}` : "Division -"}
          semester={classInfo?.semester ? `Semester ${classInfo.semester}` : "Semester -"}
          academicYear={classInfo?.academic_year || "-"}
          totalStudents={classInfo?.student_strength || 0}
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
