"use client";

import { use, useState, useEffect } from "react";
import { useData } from "@/components/providers/DataProvider";
import { Skeleton } from "@/components/shared/Skeleton";
import { PageHeader } from "@/components/shared/PageHeader";
import { AssessmentInfo } from "@/components/assessment-workspace/AssessmentInfo";
import { UploadSection } from "@/components/assessment-workspace/UploadSection";
import { DownloadSection } from "@/components/assessment-workspace/DownloadSection";
import { StatisticsSection } from "@/components/assessment-workspace/StatisticsSection";
import { WorkspaceChartsSection } from "@/components/assessment-workspace/WorkspaceChartsSection";
import { WorkspaceTablesSection } from "@/components/assessment-workspace/WorkspaceTablesSection";
import { MidtermAssessmentTemplate } from "@/components/assessment-workspace/templates/MidtermAssessmentTemplate";
import { QuizAssessmentTemplate } from "@/components/assessment-workspace/templates/QuizAssessmentTemplate";
import { MarksOnlyAssessmentTemplate } from "@/components/assessment-workspace/templates/MarksOnlyAssessmentTemplate";
import { Button } from "@/components/shared/Button";
import { Loader2 } from "lucide-react";

export default function AssessmentWorkspacePage({
  params,
}: {
  params: Promise<{ courseSlug: string; classSlug: string; assessmentSlug: string }>;
}) {
  const resolvedParams = use(params);
  const { courses, classes, assessments: globalAssessments } = useData();

  const [loading, setLoading] = useState(true);
  const [generationStatus, setGenerationStatus] = useState<"waiting" | "processing" | "completed">("waiting");
  
  const [qpFile, setQpFile] = useState<File | null>(null);
  const [marksFile, setMarksFile] = useState<File | null>(null);
  const [isMappingSaved, setIsMappingSaved] = useState(false);
  const [showToast, setShowToast] = useState(false);

  const courseInfo = courses.find((c) => c.course_slug === resolvedParams.courseSlug);
  const classInfo = classes[resolvedParams.courseSlug]?.classes.find((c) => c.class_slug === resolvedParams.classSlug);
  const assessments = globalAssessments[resolvedParams.classSlug] || [];
  
  // Find assessment by generated slug or fallback to id
  const assessment = assessments.find(a => 
    a.name.toLowerCase().replace(/\s+/g, '-') === resolvedParams.assessmentSlug || 
    a.id === resolvedParams.assessmentSlug
  );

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

  // Simulate network loading
  useEffect(() => {
    const timer = setTimeout(() => {
      setLoading(false);
    }, 800);
    return () => clearTimeout(timer);
  }, []);

  const handleGenerate = () => {
    setGenerationStatus("processing");
    // Simulate generation taking some time
    setTimeout(() => {
      setGenerationStatus("completed");
      setShowToast(true);
      setTimeout(() => setShowToast(false), 3000);
    }, 1500);
  };

  const isCompleted = generationStatus === "completed";
  const assessmentType = assessment?.type || "Mid-Term";

  const isMarksOnly = ["Project", "Research", "Presentation", "Tutorial", "Practical", "Class Participation"].includes(assessmentType);
  const isQuiz = assessmentType === "Quiz";
  const isMidterm = !isMarksOnly && !isQuiz;

  const canGenerate = isMarksOnly 
    ? marksFile !== null 
    : isQuiz 
      ? qpFile !== null && marksFile !== null && isMappingSaved 
      : qpFile !== null && marksFile !== null;

  if (loading) {
    return (
      <div className="w-full font-body overflow-visible">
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
        </div>
      </div>
    );
  }

  return (
    <div className="w-full font-body animate-in fade-in duration-500 overflow-visible">
      <div className="w-full space-y-8 relative">
        
        <PageHeader 
          title={assessmentName}
          breadcrumbs={[
            { label: "Dashboard", href: "/dashboard" },
            { label: courseName, href: `/${resolvedParams.courseSlug}` },
            { label: className, href: `/${resolvedParams.courseSlug}/${resolvedParams.classSlug}` },
            { label: assessmentName }
          ]}
          backButton={{
            href: `/${resolvedParams.courseSlug}/${resolvedParams.classSlug}`,
            label: `Back to ${className}`
          }}
        />

        <AssessmentInfo 
          maxMarks={assessment?.totalMarks || 100}
          status={isCompleted ? "Completed" : "Pending"}
          lastGenerated={isCompleted ? "Just now" : "Never"}
          semester={classInfo?.semester ? `Semester ${classInfo.semester}` : "Semester -"}
          division={classInfo?.division ? `Division ${classInfo.division}` : "Division -"}
        />

        {isMidterm && (
          <MidtermAssessmentTemplate 
            qpFile={qpFile}
            marksFile={marksFile}
            onQpFileChange={setQpFile}
            onMarksFileChange={setMarksFile}
          />
        )}
        
        {isQuiz && (
          <QuizAssessmentTemplate 
            qpFile={qpFile}
            marksFile={marksFile}
            onQpFileChange={setQpFile}
            onMarksFileChange={setMarksFile}
            isMappingSaved={isMappingSaved}
            onMappingSavedChange={setIsMappingSaved}
          />
        )}
        
        {isMarksOnly && (
          <MarksOnlyAssessmentTemplate 
            marksFile={marksFile}
            onMarksFileChange={setMarksFile}
          />
        )}

        {/* Generate Attainment Button */}
        <div className="flex flex-col items-center mt-6">
          <Button 
            variant="primary"
            size="lg"
            className={`min-w-[250px] transition-all duration-300 ${!canGenerate ? 'opacity-50 grayscale cursor-not-allowed' : ''}`}
            onClick={handleGenerate}
            disabled={!canGenerate || generationStatus === "processing" || generationStatus === "completed"}
          >
            {generationStatus === "processing" ? (
              <>
                <Loader2 className="mr-2 h-5 w-5 animate-spin" />
                Processing...
              </>
            ) : generationStatus === "completed" ? (
              <>Generated</>
            ) : (
              <>Generate Attainment</>
            )}
          </Button>
          {!canGenerate && (
            <p className="text-sm text-muted-foreground mt-3 text-center">
              {isMarksOnly 
                ? "Upload Student Marks before generating attainment." 
                : isQuiz 
                  ? "Upload both files and save CO mapping before generating attainment."
                  : "Upload both the Question Paper and Student Marks before generating attainment."}
            </p>
          )}
        </div>

        <DownloadSection enabled={isCompleted} />

        {isCompleted && (
          <div className="animate-in fade-in slide-in-from-bottom-4 duration-700 space-y-8">
            <StatisticsSection 
              attainment={`${assessment?.coAttainment || 78}%`}
              questions={assessment?.questionCount?.toString() || "18"}
              students={assessment?.studentCount?.toString() || classInfo?.student_strength?.toString() || "62"}
              status="Completed"
            />
            
            <WorkspaceTablesSection />

            <WorkspaceChartsSection />
          </div>
        )}

        {/* Success Toast */}
        {showToast && (
          <div className="fixed bottom-6 right-6 z-50 bg-[#1e293b] text-white px-6 py-3 rounded-lg shadow-lg flex items-center gap-3 animate-in fade-in slide-in-from-bottom-4">
            <div className="w-2 h-2 rounded-full bg-green-400 animate-pulse" />
            <p className="text-sm font-medium">Attainment generated successfully.</p>
          </div>
        )}
      </div>
    </div>
  );
}
