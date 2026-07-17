"use client";

import { use, useState, useEffect } from "react";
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
  const { courses, classes, assessments: globalAssessments, addAssessment, updateAssessment, deleteAssessment } = useData();

  const [loading, setLoading] = useState(true);

  const courseInfo = courses.find((c) => c.course_slug === resolvedParams.courseSlug);
  const classInfo = classes[resolvedParams.courseSlug]?.classes.find((c) => c.class_slug === resolvedParams.classSlug);
  
  const assessments = globalAssessments[resolvedParams.classSlug] || [];

  // Simulate network loading
  useEffect(() => {
    const timer = setTimeout(() => {
      setLoading(false);
    }, 800); // 800ms loading simulation
    return () => clearTimeout(timer);
  }, []);

  const handleAddAssessment = (newAssessment: Assessment) => {
    addAssessment(resolvedParams.classSlug, newAssessment);
  };

  const handleEditAssessment = (updatedAssessment: Assessment) => {
    updateAssessment(resolvedParams.classSlug, updatedAssessment);
  };

  const handleDeleteAssessment = (assessmentId: string) => {
    deleteAssessment(resolvedParams.classSlug, assessmentId);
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
