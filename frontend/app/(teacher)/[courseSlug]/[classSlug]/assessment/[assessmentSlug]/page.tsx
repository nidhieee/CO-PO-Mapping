"use client";

import { use, useState, useEffect } from "react";
import { useData } from "@/components/providers/DataProvider";
import { LayoutContainer } from "@/components/shared/LayoutContainer";
import { Skeleton } from "@/components/shared/Skeleton";
import { WorkspaceHeader } from "@/components/assessment-workspace/WorkspaceHeader";
import { AssessmentInfo } from "@/components/assessment-workspace/AssessmentInfo";
import { UploadSection } from "@/components/assessment-workspace/UploadSection";
import { GenerationSection } from "@/components/assessment-workspace/GenerationSection";
import { DownloadSection } from "@/components/assessment-workspace/DownloadSection";
import { StatisticsSection } from "@/components/assessment-workspace/StatisticsSection";
import { WorkspaceChartsSection } from "@/components/assessment-workspace/WorkspaceChartsSection";
import { WorkspaceTablesSection } from "@/components/assessment-workspace/WorkspaceTablesSection";

export default function AssessmentWorkspacePage({
  params,
}: {
  params: Promise<{ courseSlug: string; classSlug: string; assessmentSlug: string }>;
}) {
  const resolvedParams = use(params);
  const { courses, classes, assessments: globalAssessments } = useData();

  const [loading, setLoading] = useState(true);
  const [generationStatus, setGenerationStatus] = useState<"waiting" | "processing" | "completed" | "failed">("waiting");

  const courseInfo = courses.find((c) => c.course_slug === resolvedParams.courseSlug);
  const classInfo = classes[resolvedParams.courseSlug]?.classes.find((c) => c.class_slug === resolvedParams.classSlug);
  const assessments = globalAssessments[resolvedParams.classSlug] || [];
  const assessment = assessments.find(a => a.id === resolvedParams.assessmentSlug);

  // Format slugs into readable names
  const courseName = courseInfo?.course_name || resolvedParams.courseSlug
    .split('-')
    .filter(word => word !== '')
    .map(word => word.charAt(0).toUpperCase() + word.slice(1))
    .join(' ');
    
  const className = classInfo?.class_name || resolvedParams.classSlug
    .split('-')
    .filter(word => word !== '')
    .map(word => word.charAt(0).toUpperCase() + word.slice(1))
    .join(' ');

  const assessmentName = assessment?.name || resolvedParams.assessmentSlug;
  const assessmentType = assessment?.type || "Assessment";

  // Simulate network loading
  useEffect(() => {
    const timer = setTimeout(() => {
      setLoading(false);
    }, 800); // 800ms loading simulation
    return () => clearTimeout(timer);
  }, []);

  const handleGenerate = () => {
    setGenerationStatus("processing");
    // Simulate generation taking some time
    setTimeout(() => {
      setGenerationStatus("completed");
    }, 2500);
  };

  if (loading) {
    return (
      <LayoutContainer className="font-body">
        <div className="w-full space-y-8 animate-pulse">
          <div className="space-y-4">
            <Skeleton className="h-6 w-64 rounded-md" />
            <div className="flex gap-4">
              <Skeleton className="h-11 w-11 rounded-full" />
              <Skeleton className="h-11 w-48 rounded-md" />
            </div>
          </div>
          <Skeleton className="h-[200px] w-full rounded-xl" />
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <Skeleton className="h-[250px] w-full rounded-xl" />
            <Skeleton className="h-[250px] w-full rounded-xl" />
          </div>
          <Skeleton className="h-[200px] w-full rounded-xl" />
        </div>
      </LayoutContainer>
    );
  }

  const isCompleted = generationStatus === "completed";

  return (
    <LayoutContainer className="font-body animate-in fade-in duration-500 pb-16">
      <div className="w-full space-y-8">
        
        <WorkspaceHeader 
          courseName={courseName}
          courseSlug={resolvedParams.courseSlug}
          className={className}
          classSlug={resolvedParams.classSlug}
          assessmentName={assessmentName}
          assessmentType={assessmentType}
        />

        <AssessmentInfo 
          maxMarks={assessment?.totalMarks || 100}
          status={isCompleted ? "Completed" : "Pending"}
          createdDate={assessment?.lastUpdated || new Date().toISOString().split("T")[0]}
          lastGenerated={isCompleted ? "Just now" : "Never"}
          semester={classInfo?.semester ? `Semester ${classInfo.semester}` : "Semester -"}
          division={classInfo?.division ? `Division ${classInfo.division}` : "Division -"}
          type={assessmentType}
        />

        <UploadSection />

        <GenerationSection 
          status={generationStatus} 
          onGenerate={handleGenerate} 
        />

        <DownloadSection enabled={isCompleted} />

        {isCompleted && (
          <div className="animate-in fade-in slide-in-from-bottom-4 duration-700">
            <StatisticsSection 
              attainment={`${assessment?.coAttainment || 78}%`}
              questions={assessment?.questionCount?.toString() || "18"}
              students={assessment?.studentCount?.toString() || classInfo?.student_strength?.toString() || "62"}
              status="Completed"
            />
            
            <WorkspaceChartsSection />
            
            <WorkspaceTablesSection />
          </div>
        )}
      </div>
    </LayoutContainer>
  );
}
