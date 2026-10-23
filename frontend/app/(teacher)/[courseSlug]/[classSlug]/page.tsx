"use client";

import { use, useEffect } from "react";
import { useRouter } from "next/navigation";
import { PageHeader } from "@/components/shared/PageHeader";
import { ClassInfo } from "@/components/class-dashboard/ClassInfo";
import { CoursePolicyPanel } from "@/components/class-dashboard/CoursePolicyPanel";
import { AttainmentSection } from "@/components/class-dashboard/AttainmentSection";
import { AssessmentGrid, Assessment } from "@/components/class-dashboard/AssessmentGrid";
import { Loader } from "@/components/class-dashboard/Loader";
import { LoadErrorBanner } from "@/components/shared/LoadErrorBanner";

import { useData } from "@/components/providers/DataProvider";
import { classLabel, courseLabel } from "@/lib/displayName";
import { coursePath, resumeDraftPath } from "@/lib/routes";
import { useRouteRecords } from "@/hooks/useRouteRecords";
import { NotFoundState } from "@/components/shared/NotFoundState";
import { HistoryPanel } from "@/components/shared/HistoryPanel";

export default function ClassDashboardPage({
  params,
}: {
  params: Promise<{ courseSlug: string; classSlug: string }>;
}) {
  const resolvedParams = use(params);
  const router = useRouter();
  const {
    error,
    reload,
    addAssessment,
    updateAssessment,
    deleteAssessment,
    createAssessmentsFromPolicy,
  } = useData();

  // The URL holds slugs; `classId` is what every API call uses
  const { courseSlug, classSlug } = resolvedParams;
  const {
    course: courseInfo,
    classInfo,
    classAssessments: assessments,
    notFound,
    resolving,
  } = useRouteRecords({ courseSlug, classSlug });
  const classId = classInfo?.id ?? "";

  // If opening a draft class URL directly, redirect to its setup step on the course page
  useEffect(() => {
    if (classInfo && classInfo.setup_status === "draft") {
      router.replace(resumeDraftPath(courseSlug, classInfo.class_slug));
    }
  }, [classInfo, courseSlug, router]);

  const handleAddAssessment = async (newAssessment: Assessment) => {
    await addAssessment(classId, newAssessment);
  };

  const handleEditAssessment = async (updatedAssessment: Assessment) => {
    await updateAssessment(classId, updatedAssessment);
  };

  const handleDeleteAssessment = async (assessmentId: string) => {
    await deleteAssessment(classId, assessmentId);
  };

  const hasDivisionOrSem = Boolean(classInfo && (classInfo.division || classInfo.semester));
  // The name the teacher chose to show (full name or abbreviation)
  const classNames = classInfo ? classLabel(classInfo) : { primary: "", secondary: "" };
  const classDisplayName = classNames.primary
    ? classNames.primary
    : hasDivisionOrSem
      ? `Division ${classInfo?.division || "—"} · Semester ${classInfo?.semester ?? "—"}`
      : "Class";

  const courseDisplayName = (courseInfo && courseLabel(courseInfo).primary) || "Course";

  if (resolving) {
    return (
      <div className="w-full font-body overflow-visible">
        <div className="w-full space-y-8">
          <Loader />
        </div>
      </div>
    );
  }

  // Unknown slug in the URL (when the backend is unreachable the error banner below explains it)
  if ((notFound || !classInfo) && !error) {
    return <NotFoundState what="Class" backHref={coursePath(courseSlug)} backLabel="Back to Classes" />;
  }

  return (
    <div className="w-full font-body animate-in fade-in duration-500 overflow-visible">
      <div className="w-full space-y-8">
        {error && <LoadErrorBanner message={error} onRetry={reload} />}
        <PageHeader
          title={classDisplayName}
          subtitle={classNames.secondary || undefined}
          breadcrumbs={[
            { label: "Dashboard", href: "/dashboard" },
            { label: courseDisplayName, href: coursePath(courseSlug) },
            { label: classDisplayName }
          ]}
          backButton={{
            href: coursePath(courseSlug),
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

        {/* Course Policy Panel */}
        <CoursePolicyPanel
          classId={classId}
          className={classDisplayName}
          courseSlug={courseSlug}
          classSlug={classInfo?.class_slug ?? classSlug}
        />

        <AssessmentGrid 
          assessments={assessments} 
          courseSlug={courseSlug}
          classSlug={classSlug}
          onAdd={handleAddAssessment}
          onEdit={handleEditAssessment}
          onDelete={handleDeleteAssessment}
          // A class is only active once its course policy has been extracted
          onCreateFromPolicy={
            classInfo?.setup_status === "active"
              ? () => createAssessmentsFromPolicy(classId)
              : undefined
          }
        />

        {classId && (
          <AttainmentSection
            classId={classId}
            reportFileName={`AttainX_${courseInfo?.course_code || "Course"}_${classInfo?.abbreviation || "Class"}_Class_Report.xlsx`}
          />
        )}

        {classId && <HistoryPanel scope="class" id={classId} />}
      </div>
    </div>
  );
}
