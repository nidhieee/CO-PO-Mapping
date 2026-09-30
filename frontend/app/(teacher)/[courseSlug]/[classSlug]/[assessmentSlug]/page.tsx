"use client";

import { use, useState } from "react";
import { useData } from "@/components/providers/DataProvider";
import { Skeleton } from "@/components/shared/Skeleton";
import { PageHeader } from "@/components/shared/PageHeader";
import { AssessmentInfo } from "@/components/assessment-workspace/AssessmentInfo";
import { DownloadSection } from "@/components/assessment-workspace/DownloadSection";
import { StatisticsSection } from "@/components/assessment-workspace/StatisticsSection";
import { WorkspaceChartsSection } from "@/components/assessment-workspace/WorkspaceChartsSection";
import { WorkspaceTablesSection, type COSummaryRow, type QuestionSummaryRow } from "@/components/assessment-workspace/WorkspaceTablesSection";
import { MidtermAssessmentTemplate } from "@/components/assessment-workspace/templates/MidtermAssessmentTemplate";
import { QuizAssessmentTemplate } from "@/components/assessment-workspace/templates/QuizAssessmentTemplate";
import { MarksOnlyAssessmentTemplate } from "@/components/assessment-workspace/templates/MarksOnlyAssessmentTemplate";
import { Button } from "@/components/shared/Button";
import { Loader2 } from "lucide-react";

import * as classesApi from "@/services/classes";
import * as questionsApi from "@/services/questions";
import * as marksUploadsApi from "@/services/marksUploads";
import * as attainmentApi from "@/services/attainment";
import * as coursePoliciesApi from "@/services/coursePolicies";
import { ApiError } from "@/services/apiClient";
import type { AttainmentCalculationRead } from "@/services/attainment";

const MARKS_ONLY_TYPES = ["Project", "Research", "Presentation", "Tutorial", "Practical", "Class Participation"];

export default function AssessmentWorkspacePage({
  params,
}: {
  params: Promise<{ courseSlug: string; classSlug: string; assessmentSlug: string }>;
}) {
  const resolvedParams = use(params);
  const { courses, classes, assessments: globalAssessments, loading: dataLoading } = useData();

  const [generationStatus, setGenerationStatus] = useState<"waiting" | "processing" | "completed">("waiting");
  const [generationError, setGenerationError] = useState<string | null>(null);

  const [qpFile, setQpFile] = useState<File | null>(null);
  const [marksFile, setMarksFile] = useState<File | null>(null);
  const [isMappingSaved, setIsMappingSaved] = useState(false);
  const [showToast, setShowToast] = useState(false);

  // Populated once a real attainment calculation has run — see handleGenerate.
  const [attainmentCalc, setAttainmentCalc] = useState<AttainmentCalculationRead | null>(null);
  const [coursePolicyId, setCoursePolicyId] = useState<string | null>(null);
  const [coCodeById, setCoCodeById] = useState<Record<string, string>>({});
  const [questionNoById, setQuestionNoById] = useState<Record<string, string>>({});

  const courseInfo = courses.find((c) => c.course_slug === resolvedParams.courseSlug);
  const classInfo = classes[resolvedParams.courseSlug]?.classes.find((c) => c.class_slug === resolvedParams.classSlug);
  const assessments = globalAssessments[resolvedParams.classSlug] || [];

  // Uses the real backend id (see AssessmentCard's link) — no name-slug
  // fallback needed since every link into this page now uses the id.
  const assessment = assessments.find((a) => a.id === resolvedParams.assessmentSlug);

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
  const assessmentType = assessment?.type || "Mid-Term";

  const isMarksOnly = MARKS_ONLY_TYPES.includes(assessmentType);
  const isQuiz = assessmentType === "Quiz";
  const isMidterm = !isMarksOnly && !isQuiz;

  const canGenerate = isMarksOnly
    ? marksFile !== null
    : isQuiz
      ? qpFile !== null && marksFile !== null && isMappingSaved
      : qpFile !== null && marksFile !== null;

  const isCompleted = generationStatus === "completed";

  const handleGenerate = async () => {
    if (!assessment || !classInfo) return;
    setGenerationStatus("processing");
    setGenerationError(null);
    try {
      // The workspace has no Course Policy picker — resolve the class's
      // most recently uploaded one (the list endpoint already returns
      // most-recent-first).
      const policies = await classesApi.listCoursePoliciesForClass(classInfo.id);
      const latestPolicy = policies[0];
      if (!latestPolicy) {
        throw new Error(
          "No Course Policy has been uploaded for this class yet — upload one from the class's Add/Edit Class form before generating attainment."
        );
      }

      // Marks-only assessment types (Project, Research, ...) have no
      // Question Paper in this UI at all, so no Questions get persisted for
      // them — whether/how attainment should be computed for that case is
      // genuinely undefined (see docs/backend code needed.md). We still
      // attempt the real calculation below and surface whatever the
      // backend's own validation says, rather than guessing a rule.
      if (!isMarksOnly && qpFile) {
        await questionsApi.uploadQuestions(assessment.id, latestPolicy.id, qpFile);
      }

      if (!marksFile) {
        throw new Error("A Student Marks file is required.");
      }
      const marksResult = await marksUploadsApi.uploadMarks(assessment.id, marksFile);

      const calculation = await attainmentApi.runAttainmentCalculation(
        assessment.id,
        marksResult.marks_upload.id
      );

      const [fullPolicy, questions] = await Promise.all([
        coursePoliciesApi.getCoursePolicy(latestPolicy.id),
        questionsApi.listQuestionsForAssessment(assessment.id),
      ]);

      setCoCodeById(Object.fromEntries(fullPolicy.course_outcomes.map((co) => [co.id, co.code])));
      setQuestionNoById(Object.fromEntries(questions.map((q) => [q.id, q.question_no])));
      setCoursePolicyId(latestPolicy.id);
      setAttainmentCalc(calculation);

      setGenerationStatus("completed");
      setShowToast(true);
      setTimeout(() => setShowToast(false), 3000);
    } catch (err) {
      setGenerationStatus("waiting");
      setGenerationError(
        err instanceof ApiError ? err.message : err instanceof Error ? err.message : "Failed to generate attainment. Please try again."
      );
    }
  };

  const overallAttainment = attainmentCalc ? attainmentApi.overallAttainmentPercentage(attainmentCalc) : 0;

  const coRows: COSummaryRow[] = attainmentCalc
    ? attainmentCalc.co_attainments.map((co) => ({
        co: coCodeById[co.co_id] || co.co_id,
        mappedQuestions: attainmentCalc.question_attainments
          .filter((qa) => qa.co_id === co.co_id)
          .map((qa) => questionNoById[qa.question_id] || qa.question_id)
          .join(", "),
        attainmentPct: co.attainment_percentage,
      }))
    : [];

  const questionRows: QuestionSummaryRow[] = attainmentCalc
    ? attainmentCalc.question_attainments.map((qa) => ({
        question: questionNoById[qa.question_id] || qa.question_id,
        co: coCodeById[qa.co_id] || qa.co_id,
        maxMarks: qa.max_marks,
        attainmentPct: qa.attainment_percentage,
      }))
    : [];

  if (dataLoading) {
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

  if (!assessment) {
    return (
      <div className="w-full font-body overflow-visible">
        <div className="w-full space-y-6 sm:space-y-8">
          <PageHeader
            title="Assessment Not Found"
            breadcrumbs={[
              { label: "Dashboard", href: "/dashboard" },
              { label: courseName, href: `/${resolvedParams.courseSlug}` },
              { label: className, href: `/${resolvedParams.courseSlug}/${resolvedParams.classSlug}` },
            ]}
            backButton={{
              href: `/${resolvedParams.courseSlug}/${resolvedParams.classSlug}`,
              label: `Back to ${className}`,
            }}
          />
          <p className="text-sm text-border">
            The assessment <code className="font-mono text-primary">{resolvedParams.assessmentSlug}</code> could not be found.
          </p>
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
          {generationError && (
            <p className="text-sm text-red-600 font-medium mt-3 text-center max-w-lg">
              {generationError}
            </p>
          )}
        </div>

        <DownloadSection
          enabled={isCompleted}
          calculationId={attainmentCalc?.id ?? null}
          coursePolicyId={coursePolicyId}
        />

        {isCompleted && (
          <div className="animate-in fade-in slide-in-from-bottom-4 duration-700 space-y-8">
            <StatisticsSection
              attainment={`${overallAttainment}%`}
              questions={`${questionRows.length}`}
              students={`${attainmentCalc?.question_attainments[0]?.valid_student_count ?? 0}`}
              status="Completed"
            />

            <WorkspaceTablesSection coRows={coRows} questionRows={questionRows} />

            <WorkspaceChartsSection
              coData={coRows.map((r) => ({ name: r.co, attainment: r.attainmentPct }))}
              questionData={questionRows.map((r) => ({ name: r.question, attainment: r.attainmentPct }))}
            />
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
