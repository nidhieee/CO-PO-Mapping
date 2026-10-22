"use client";

import { use, useEffect, useState } from "react";
import { useData } from "@/components/providers/DataProvider";
import { classLabel, courseLabel } from "@/lib/displayName";
import { classPath, coursePath, coursePolicyReviewPath } from "@/lib/routes";
import { compareQuestionNo } from "@/lib/utils";
import { useRouteRecords } from "@/hooks/useRouteRecords";
import { NotFoundState } from "@/components/shared/NotFoundState";
import { HistoryPanel } from "@/components/shared/HistoryPanel";
import { Skeleton } from "@/components/shared/Skeleton";
import { PageHeader } from "@/components/shared/PageHeader";
import { AssessmentInfo } from "@/components/assessment-workspace/AssessmentInfo";
import { DownloadSection } from "@/components/assessment-workspace/DownloadSection";
import { StatisticsSection } from "@/components/assessment-workspace/StatisticsSection";
import { WorkspaceChartsSection } from "@/components/assessment-workspace/WorkspaceChartsSection";
import {
  WorkspaceTablesSection,
  type COSummaryRow,
  type QuestionSummaryRow,
} from "@/components/assessment-workspace/WorkspaceTablesSection";
import { MidtermAssessmentTemplate } from "@/components/assessment-workspace/templates/MidtermAssessmentTemplate";
import { QuizAssessmentTemplate } from "@/components/assessment-workspace/templates/QuizAssessmentTemplate";
import { MarksOnlyAssessmentTemplate } from "@/components/assessment-workspace/templates/MarksOnlyAssessmentTemplate";
import { Button } from "@/components/shared/Button";
import { verificationDetails } from "@/components/shared/VerificationBadge";
import type { UploadWorkflowProps } from "@/components/assessment-workspace/UploadSection";
import { isMarksOnlyType } from "@/constants/assessmentTypes";
import { AlertCircle, AlertTriangle, CheckCircle2, Loader2, RefreshCw } from "lucide-react";

import * as classesApi from "@/services/classes";
import * as questionsApi from "@/services/questions";
import * as marksUploadsApi from "@/services/marksUploads";
import * as attainmentApi from "@/services/attainment";
import * as coursePoliciesApi from "@/services/coursePolicies";
import * as assessmentsApi from "@/services/assessments";
import type { AssessmentRead } from "@/services/assessments";
import { ApiError } from "@/services/apiClient";
import type { AttainmentCalculationRead } from "@/services/attainment";
import type { QuestionRead } from "@/services/questions";
import type { CoursePolicyRead, CoursePolicySummary } from "@/services/coursePolicies";
import type { MarksUploadRead, MarksUploadResult } from "@/services/marksUploads";

export default function AssessmentWorkspacePage({
  params,
}: {
  params: Promise<{ courseSlug: string; classSlug: string; assessmentSlug: string }>;
}) {
  const resolvedParams = use(params);
  const { error: globalError, refreshAttainment, refreshCourse } = useData();

  const [generationStatus, setGenerationStatus] = useState<"idle" | "processing" | "completed">("idle");
  const [generationError, setGenerationError] = useState<string | null>(null);
  const [showToast, setShowToast] = useState(false);
  const [toastMessage, setToastMessage] = useState("Attainment generated successfully.");

  // Populated once a real attainment calculation has run or loaded from backend
  const [attainmentCalc, setAttainmentCalc] = useState<AttainmentCalculationRead | null>(null);
  const [coursePolicyId, setCoursePolicyId] = useState<string | null>(null);
  const [coursePolicy, setCoursePolicy] = useState<CoursePolicyRead | null>(null);
  const [coCodeById, setCoCodeById] = useState<Record<string, string>>({});
  const [questionNoById, setQuestionNoById] = useState<Record<string, string>>({});
  const [savedQuestions, setSavedQuestions] = useState<QuestionRead[]>([]);
  const [latestMarksUpload, setLatestMarksUpload] = useState<MarksUploadRead | null>(null);
  const [marksSummary, setMarksSummary] = useState<{
    studentCount: number;
    skippedRows: number;
    warnings: string[];
  } | null>(null);
  const [totalStudentsEvaluated, setTotalStudentsEvaluated] = useState<number | null>(null);
  // Sign-off of the question paper and marks (T2.4): gates the uploads and Generate
  const [review, setReview] = useState<AssessmentRead | null>(null);

  // Validation warnings from QP upload and Marks upload
  const [qpWarnings, setQpWarnings] = useState<string[]>([]);
  const [marksWarnings, setMarksWarnings] = useState<string[]>([]);
  const [untaggedCount, setUntaggedCount] = useState<number>(0);
  const [continueWithUntagged, setContinueWithUntagged] = useState<boolean>(false);

  // The URL holds slugs; the resolved records' ids are what every API call uses
  const { courseSlug, classSlug, assessmentSlug } = resolvedParams;
  const {
    course: courseInfo,
    classInfo,
    assessment,
    notFound,
    resolving,
  } = useRouteRecords({ courseSlug, classSlug, assessmentSlug });

  const hasDivisionOrSem = Boolean(classInfo && (classInfo.division || classInfo.semester));
  // The name the teacher chose to show (full name or abbreviation)
  const classNames = classInfo ? classLabel(classInfo) : { primary: "", secondary: "" };
  const classDisplayName = classNames.primary
    ? classNames.primary
    : hasDivisionOrSem
      ? `Division ${classInfo?.division || "—"} · Semester ${classInfo?.semester ?? "—"}`
      : "Class";

  const courseDisplayName = (courseInfo && courseLabel(courseInfo).primary) || "Course";
  const assessmentDisplayName = assessment?.name || "Assessment";
  const assessmentType = assessment?.type || "Mid-Term";

  const isMarksOnly = isMarksOnlyType(assessmentType);
  const isQuiz = assessmentType === "Quiz";
  const isMidterm = !isMarksOnly && !isQuiz;

  /** Shows a saved marks upload: its student count, ignored rows and import
   * warnings (worked out again after a correction in the review, T4.1). */
  const applyMarksUpload = (latestUpload: MarksUploadRead) => {
    setLatestMarksUpload(latestUpload);
    const val = (latestUpload.validation_result || {}) as Record<string, unknown>;
    // A template upload (T3.2) keeps {Marks: {warnings, skipped_row_count}}
    const sheet = (val.Marks || null) as { warnings?: string[]; skipped_row_count?: number } | null;
    const skipped = sheet
      ? Number(sheet.skipped_row_count || 0)
      : Array.isArray(val.skipped_rows) ? val.skipped_rows.length : 0;
    const collectedWarnings: string[] = sheet?.warnings ? [...sheet.warnings] : [];
    if (
      Array.isArray(val.unmatched_question_columns) &&
      val.unmatched_question_columns.length > 0
    ) {
      collectedWarnings.push(
        `Unmatched question columns in sheet: ${val.unmatched_question_columns.join(", ")}`
      );
    }
    if (Array.isArray(val.max_marks_warnings) && val.max_marks_warnings.length > 0) {
      collectedWarnings.push(...(val.max_marks_warnings as string[]));
    }
    setMarksSummary({
      studentCount: latestUpload.student_count,
      skippedRows: skipped,
      warnings: collectedWarnings,
    });
    setMarksWarnings(collectedWarnings);
  };

  // On mount or when assessment/class becomes available, load saved questions,
  // marks upload, and latest calculation so results survive a refresh.
  useEffect(() => {
    let cancelled = false;
    async function loadWorkspaceData() {
      if (!assessment || !classInfo) return;

      try {
        // 1. Fetch course policies for class to find the active policy
        const policies = await classesApi.listCoursePoliciesForClass(classInfo.id);
        const latestPolicySummary: CoursePolicySummary | undefined = policies[0];

        let policyDetails: CoursePolicyRead | null = null;
        let coMapping: Record<string, string> = {};
        if (latestPolicySummary) {
          setCoursePolicyId(latestPolicySummary.id);
          try {
            policyDetails = await coursePoliciesApi.getCoursePolicy(latestPolicySummary.id);
            if (!cancelled && policyDetails) {
              setCoursePolicy(policyDetails);
              coMapping = Object.fromEntries(
                policyDetails.course_outcomes.map((co) => [co.id, co.code])
              );
              setCoCodeById(coMapping);
            }
          } catch (e) {
            console.error("Failed to fetch course policy details:", e);
          }
        }

        // 2. Fetch saved questions for this assessment, and who verified what
        const [questions, reviewState] = await Promise.all([
          questionsApi.listQuestionsForAssessment(assessment.id),
          assessmentsApi.getAssessment(assessment.id).catch(() => null),
        ]);
        if (!cancelled) setReview(reviewState);
        if (!cancelled) {
          setSavedQuestions(questions);
          setQuestionNoById(Object.fromEntries(questions.map((q) => [q.id, q.question_no])));
          const untagged = questions.filter((q) => !q.co_codes || q.co_codes.length === 0).length;
          setUntaggedCount(untagged);
        }

        // 3. Fetch latest marks upload if any
        let studentCountFromMarks: number | null = null;
        try {
          const marksUploads = await marksUploadsApi.listMarksUploadsForAssessment(assessment.id);
          if (!cancelled && marksUploads.length > 0) {
            applyMarksUpload(marksUploads[0]);
            studentCountFromMarks = marksUploads[0].student_count;
          }
        } catch (e) {
          console.error("Failed to fetch marks uploads:", e);
        }

        // 4. Fetch existing calculations for this assessment
        const calculations = await attainmentApi.listAttainmentCalculations(assessment.id);
        if (!cancelled && calculations.length > 0) {
          const latestCalc = calculations[0];
          setAttainmentCalc(latestCalc);
          setGenerationStatus("completed");

          // Determine evaluated students count
          if (latestCalc.question_attainments.length > 0) {
            const maxValid = Math.max(
              ...latestCalc.question_attainments.map((qa) => qa.valid_student_count || 0)
            );
            setTotalStudentsEvaluated(maxValid > 0 ? maxValid : studentCountFromMarks);
          } else {
            setTotalStudentsEvaluated(studentCountFromMarks);
          }
        } else if (!cancelled) {
          setAttainmentCalc(null);
          setGenerationStatus("idle");
          if (studentCountFromMarks !== null) {
            setTotalStudentsEvaluated(studentCountFromMarks);
          }
        }
      } catch (err) {
        console.error("Failed to load initial workspace data:", err);
      }
    }

    loadWorkspaceData();
    return () => {
      cancelled = true;
    };
  }, [assessment, classInfo]);

  /** Reads the QP / marks sign-off again (an upload or replace starts them as "Not verified"). */
  const refreshReview = () => {
    if (!assessment) return;
    assessmentsApi
      .getAssessment(assessment.id)
      .then(setReview)
      .catch(() => {
        // The checklist keeps its last state until the page is reloaded
      });
  };

  // Handlers for Upload & Replace
  const handleQpUploaded = (
    questions: QuestionRead[],
    validation?: Record<string, unknown>
  ) => {
    setSavedQuestions(questions);
    setQuestionNoById(Object.fromEntries(questions.map((q) => [q.id, q.question_no])));
    const untagged = questions.filter((q) => !q.co_codes || q.co_codes.length === 0).length;
    setUntaggedCount(untagged);

    const collectedWarnings: string[] = [];
    if (validation && Array.isArray(validation.errors)) {
      collectedWarnings.push(...(validation.errors as string[]));
    }
    if (untagged > 0) {
      collectedWarnings.push(`${untagged} question(s) do not have Course Outcome tags.`);
    }
    setQpWarnings(collectedWarnings);
    setGenerationError(null);
    refreshReview();
  };

  const handleQpReplaced = (
    questions: QuestionRead[],
    validation?: Record<string, unknown>
  ) => {
    handleQpUploaded(questions, validation);
    // QP replacement wipes dependent marks, calculations, and reports
    setLatestMarksUpload(null);
    setMarksSummary(null);
    setMarksWarnings([]);
    setAttainmentCalc(null);
    setGenerationStatus("idle");
    setTotalStudentsEvaluated(null);
    refreshAttainment();
    if (courseInfo?.id) {
      void refreshCourse(courseInfo.id, classInfo?.id);
    }
    setToastMessage("Question paper replaced. Click Generate to calculate attainment.");
    setShowToast(true);
    setTimeout(() => setShowToast(false), 3500);
  };

  // Bumped after a review changes something: History reloads
  const [historyKey, setHistoryKey] = useState(0);

  /** A review modal saved, verified or unlocked: the statuses, the questions table and History follow. */
  const handleReviewChanged = (updated: AssessmentRead | null) => {
    if (updated) setReview(updated);
    else refreshReview();
    setHistoryKey((k) => k + 1);
    if (!assessment) return;
    // Corrected marks have their import warnings worked out again; an unlock deletes the calculation
    marksUploadsApi
      .listMarksUploadsForAssessment(assessment.id)
      .then((uploads) => {
        if (uploads.length > 0) applyMarksUpload(uploads[0]);
      })
      .catch(() => undefined);
    attainmentApi
      .listAttainmentCalculations(assessment.id)
      .then((calculations) => {
        if (calculations.length === 0) {
          setAttainmentCalc(null);
          setGenerationStatus("idle");
        }
      })
      .catch(() => undefined);
    refreshAttainment();
    questionsApi
      .listQuestionsForAssessment(assessment.id)
      .then((questions) => {
        setSavedQuestions(questions);
        setQuestionNoById(Object.fromEntries(questions.map((q) => [q.id, q.question_no])));
        setUntaggedCount(questions.filter((q) => !q.co_codes || q.co_codes.length === 0).length);
      })
      .catch(() => {
        // The table keeps its last values until the page is reloaded
      });
    if (courseInfo?.id) {
      void refreshCourse(courseInfo.id, classInfo?.id);
    }
  };

  const handleMarksUploaded = (result: MarksUploadResult) => {
    setLatestMarksUpload(result.marks_upload);
    const val = result.validation || {};
    // The template preview (T3.2): {warnings: [{cell, message}], ignored_rows}
    const skipped = typeof val.ignored_rows === "number"
      ? val.ignored_rows
      : Array.isArray(val.skipped_rows) ? val.skipped_rows.length : 0;
    const collectedWarnings: string[] = Array.isArray(val.warnings)
      ? (val.warnings as { message: string }[]).map((w) => w.message)
      : [];
    if (
      Array.isArray(val.unmatched_question_columns) &&
      val.unmatched_question_columns.length > 0
    ) {
      collectedWarnings.push(
        `Unmatched question columns in sheet: ${val.unmatched_question_columns.join(", ")}`
      );
    }
    if (Array.isArray(val.max_marks_warnings) && val.max_marks_warnings.length > 0) {
      collectedWarnings.push(...(val.max_marks_warnings as string[]));
    }
    setMarksSummary({
      studentCount: result.marks_upload.student_count,
      skippedRows: skipped,
      warnings: collectedWarnings,
    });
    setMarksWarnings(collectedWarnings);
    setTotalStudentsEvaluated(result.marks_upload.student_count);
    setGenerationError(null);
    refreshReview();
    if (courseInfo?.id) {
      void refreshCourse(courseInfo.id, classInfo?.id);
    }
  };

  const handleMarksReplaced = (result: MarksUploadResult) => {
    handleMarksUploaded(result);
    // Marks replacement wipes calculations and reports
    setAttainmentCalc(null);
    setGenerationStatus("idle");
    refreshAttainment();
    if (courseInfo?.id) {
      void refreshCourse(courseInfo.id, classInfo?.id);
    }
    setToastMessage("Student marks replaced. Click Generate to calculate attainment.");
    setShowToast(true);
    setTimeout(() => setShowToast(false), 3500);
  };

  // If there are untagged questions in QP, require user confirmation before generating
  const requiresUntaggedConfirmation = untaggedCount > 0 && !continueWithUntagged;

  const hasQp = isMarksOnly || savedQuestions.length > 0;
  const hasMarks = latestMarksUpload !== null;
  const canGenerate = hasQp && hasMarks;

  // Gates (T2.4, DEC-69): Generate needs the course policy, question paper and marks verified
  const cpVerified = coursePolicy?.review_status === "APPROVED";
  const notVerified = [
    !cpVerified ? "course policy" : null,
    !isMarksOnly && review?.qp_review_status !== "APPROVED" ? "question paper" : null,
    review?.marks_review_status !== "APPROVED" ? "marks" : null,
  ].filter((item): item is string => item !== null);
  const notVerifiedReason = notVerified.length
    ? `Verify the ${
        notVerified.length === 1
          ? notVerified[0]
          : `${notVerified.slice(0, -1).join(", ")} and ${notVerified[notVerified.length - 1]}`
      } first.`
    : undefined;

  const workflow: UploadWorkflowProps = {
    review,
    cpVerified,
    cpDetail: verificationDetails(coursePolicy?.reviewed_by_name, coursePolicy?.reviewed_at),
    cpReviewHref: coursePolicyReviewPath(courseSlug, classSlug),
    onReviewChanged: handleReviewChanged,
  };
  const isCompleted = generationStatus === "completed" && attainmentCalc !== null;

  const handleGenerate = async () => {
    if (!assessment || !classInfo || !latestMarksUpload) return;
    if (requiresUntaggedConfirmation) return;

    setGenerationStatus("processing");
    setGenerationError(null);

    try {
      const calculation = await attainmentApi.runAttainmentCalculation(
        assessment.id,
        latestMarksUpload.id
      );

      const [questions] = await Promise.all([
        questionsApi.listQuestionsForAssessment(assessment.id),
      ]);

      setQuestionNoById(Object.fromEntries(questions.map((q) => [q.id, q.question_no])));
      setSavedQuestions(questions);
      setAttainmentCalc(calculation);

      const maxValid =
        calculation.question_attainments.length > 0
          ? Math.max(...calculation.question_attainments.map((qa) => qa.valid_student_count || 0))
          : latestMarksUpload.student_count;
      setTotalStudentsEvaluated(maxValid > 0 ? maxValid : latestMarksUpload.student_count);

      setGenerationStatus("completed");
      refreshAttainment();
      setToastMessage("Attainment generated successfully.");
      setShowToast(true);
      setTimeout(() => setShowToast(false), 3000);
    } catch (err) {
      setGenerationStatus(attainmentCalc ? "completed" : "idle");
      setGenerationError(
        err instanceof ApiError
          ? err.message
          : err instanceof Error
            ? err.message
            : "Failed to generate attainment. Please try again."
      );
    }
  };

  const overallAttainment = attainmentCalc
    ? attainmentApi.overallAttainmentPercentage(attainmentCalc)
    : 0;

  const coLabel = (id: string, code: string | null) => code || coCodeById[id] || id;
  const byCode = (a: string, b: string) => a.length - b.length || a.localeCompare(b);
  const coRows: COSummaryRow[] = attainmentCalc
    ? attainmentCalc.co_attainments
        .map((co) => ({ co: coLabel(co.co_id, co.co_code), attainmentPct: co.attainment_percentage }))
        .sort((a, b) => byCode(a.co, b.co))
    : [];

  const questionRows: QuestionSummaryRow[] = (() => {
    if (!attainmentCalc) return [];
    const rows = new Map<string, QuestionSummaryRow & { order: number }>();
    for (const qa of attainmentCalc.question_attainments) {
      const code = coLabel(qa.co_id, qa.co_code);
      const row = rows.get(qa.question_id);
      if (row) {
        row.cos = [...row.cos.split(", "), code].sort(byCode).join(", ");
        continue;
      }
      rows.set(qa.question_id, {
        question: qa.question_no || questionNoById[qa.question_id] || qa.question_id,
        cos: code,
        maxMarks: qa.max_marks,
        attempted: qa.valid_student_count,
        attained: qa.students_above_threshold,
        attainmentPct: qa.attainment_percentage,
        order: qa.display_order ?? Number.MAX_SAFE_INTEGER,
      });
    }
    return [...rows.values()]
      // Question-number order (NEW-19), whatever order the paper was saved in
      .sort((a, b) => compareQuestionNo(a.question, b.question) || a.order - b.order)
      .map((row) => ({
        question: row.question,
        cos: row.cos,
        maxMarks: row.maxMarks,
        attempted: row.attempted,
        attained: row.attained,
        attainmentPct: row.attainmentPct,
      }));
  })();

  if (resolving) {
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

  if (globalError && !assessment) {
    return (
      <div className="w-full font-body overflow-visible">
        <div className="w-full space-y-6 sm:space-y-8">
          <PageHeader
            title="Assessment"
            breadcrumbs={[
              { label: "Dashboard", href: "/dashboard" },
              { label: courseDisplayName, href: coursePath(courseSlug) },
              {
                label: classDisplayName,
                href: classPath(courseSlug, classSlug),
              },
              { label: "Assessment" },
            ]}
            backButton={{
              href: classPath(courseSlug, classSlug),
              label: `Back to ${classDisplayName}`,
            }}
          />
          <div className="rounded-xl border border-red-500/20 bg-red-500/10 p-6 flex flex-col items-center justify-center text-center space-y-4">
            <AlertCircle className="w-10 h-10 text-red-500" />
            <div>
              <h3 className="text-lg font-semibold text-foreground">Could not load this assessment</h3>
              <p className="text-sm text-muted-foreground mt-1">
                Is the backend running? Please check your server connection and try again.
              </p>
            </div>
            <Button
              onClick={() => window.location.reload()}
              variant="outline"
              className="flex items-center gap-2"
            >
              <RefreshCw className="w-4 h-4" />
              Retry Connection
            </Button>
          </div>
        </div>
      </div>
    );
  }

  // Unknown slug in the URL
  if (notFound || !assessment) {
    return (
      <NotFoundState
        what="Assessment"
        backHref={classInfo ? classPath(courseSlug, classSlug) : coursePath(courseSlug)}
        backLabel={classInfo ? `Back to ${classDisplayName}` : "Back to Classes"}
      />
    );
  }

  return (
    <div className="w-full font-body overflow-visible">
      <div className="w-full space-y-6 sm:space-y-8">
        <PageHeader
          title={assessmentDisplayName}
          breadcrumbs={[
            { label: "Dashboard", href: "/dashboard" },
            { label: courseDisplayName, href: coursePath(courseSlug) },
            {
              label: classDisplayName,
              href: classPath(courseSlug, classSlug),
            },
            { label: assessmentDisplayName },
          ]}
          backButton={{
            href: classPath(courseSlug, classSlug),
            label: `Back to ${classDisplayName}`,
          }}
        />

        {/* Warning banner if Course Policy needs review */}
        {coursePolicy &&
          (coursePolicy.status.toLowerCase() === "needs_review" ||
            coursePolicy.status.toLowerCase() === "needs review") && (
            <div className="rounded-xl border border-amber-300 bg-amber-50 p-4 text-amber-900 flex items-start gap-3 shadow-sm">
              <AlertTriangle className="w-5 h-5 text-amber-600 shrink-0 mt-0.5" />
              <div className="flex-1 text-sm">
                <p className="font-semibold text-amber-900">
                  Course Policy needs review ({coursePolicy.academic_year || "Current Year"})
                </p>
                <p className="text-amber-700 mt-0.5">
                  The active Course Policy for this class is marked as needs review. Mappings and Course Outcomes should be reviewed for accuracy.
                </p>
              </div>
            </div>
          )}

        <AssessmentInfo
          maxMarks={assessment?.totalMarks ?? null}
          status={isCompleted ? "Completed" : "Pending"}
          lastGenerated={
            attainmentCalc?.completed_at
              ? new Date(attainmentCalc.completed_at).toLocaleDateString()
              : isCompleted
                ? "Generated"
                : "Never"
          }
          semester={classInfo?.semester ? `Semester ${classInfo.semester}` : "Semester —"}
          division={classInfo?.division ? `Division ${classInfo.division}` : "Division —"}
          coursePolicyName={coursePolicy?.course_name || (coursePolicyId ? "Active Policy" : "None")}
          coursePolicyStatus={coursePolicy?.status || null}
        />

        {/* Validation Warnings Panel (surfaces QP and marks validation warnings) */}
        {(qpWarnings.length > 0 || marksWarnings.length > 0) && (
          <div className="rounded-xl border border-amber-200 bg-amber-50/70 p-5 space-y-3">
            <div className="flex items-center gap-2 text-amber-900 font-semibold text-sm">
              <AlertTriangle className="h-5 w-5 text-amber-600" />
              <span>Validation Warnings</span>
            </div>
            {qpWarnings.length > 0 && (
              <div className="space-y-1">
                <p className="text-xs font-semibold uppercase tracking-wider text-amber-800">
                  Question Paper:
                </p>
                <ul className="list-disc list-inside text-sm text-amber-800 space-y-0.5">
                  {qpWarnings.map((w, idx) => (
                    <li key={`qp-w-${idx}`}>{w}</li>
                  ))}
                </ul>
              </div>
            )}
            {marksWarnings.length > 0 && (
              <div className="space-y-1">
                <p className="text-xs font-semibold uppercase tracking-wider text-amber-800">
                  Student Marks Sheet:
                </p>
                <ul className="list-disc list-inside text-sm text-amber-800 space-y-0.5">
                  {marksWarnings.map((w, idx) => (
                    <li key={`m-w-${idx}`}>{w}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}

        {isMidterm && assessment && (
          <MidtermAssessmentTemplate
            assessmentId={assessment.id}
            assessmentName={assessment.name}
            coursePolicyId={coursePolicyId}
            savedQuestions={savedQuestions}
            latestMarksUpload={latestMarksUpload}
            marksSummary={marksSummary}
            onQpUploaded={handleQpUploaded}
            onQpReplaced={handleQpReplaced}
            onMarksUploaded={handleMarksUploaded}
            onMarksReplaced={handleMarksReplaced}
            workflow={workflow}
          />
        )}

        {isQuiz && assessment && (
          <QuizAssessmentTemplate
            assessmentId={assessment.id}
            assessmentName={assessment.name}
            coursePolicyId={coursePolicyId}
            savedQuestions={savedQuestions}
            latestMarksUpload={latestMarksUpload}
            marksSummary={marksSummary}
            onQpUploaded={handleQpUploaded}
            onQpReplaced={handleQpReplaced}
            onMarksUploaded={handleMarksUploaded}
            onMarksReplaced={handleMarksReplaced}
            workflow={workflow}
          />
        )}

        {isMarksOnly && assessment && (
          <MarksOnlyAssessmentTemplate
            assessmentId={assessment.id}
            assessmentName={assessment.name}
            coCodes={assessment.coCodes ?? []}
            coSource={assessment.coSource ?? null}
            coursePolicyId={coursePolicyId}
            latestMarksUpload={latestMarksUpload}
            marksSummary={marksSummary}
            onMarksUploaded={handleMarksUploaded}
            onMarksReplaced={handleMarksReplaced}
            workflow={workflow}
          />
        )}

        {/* Untagged questions confirmation prompt if any */}
        {requiresUntaggedConfirmation && canGenerate && (
          <div className="rounded-xl border border-amber-300 bg-amber-50 p-4 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 mt-6">
            <div className="flex items-center gap-3">
              <AlertTriangle className="w-5 h-5 text-amber-600 shrink-0" />
              <div>
                <p className="text-sm font-semibold text-amber-900">
                  {untaggedCount} question(s) are untagged without Course Outcomes.
                </p>
                <p className="text-xs text-amber-700">
                  Untagged questions will not contribute to CO attainment. Do you want to proceed anyway?
                </p>
              </div>
            </div>
            <Button
              variant="outline"
              size="sm"
              onClick={() => setContinueWithUntagged(true)}
              className="border-amber-400 text-amber-900 hover:bg-amber-100 whitespace-nowrap"
            >
              Continue anyway
            </Button>
          </div>
        )}

        {/* Generate Attainment Button (appears only once marks are saved) */}
        {canGenerate ? (
          <div className="flex flex-col items-center mt-6">
            {/* A disabled button gets no hover, so the tooltip sits on its wrapper */}
            <span title={notVerifiedReason}>
            <Button
              variant="primary"
              size="lg"
              className={`min-w-[250px] transition-all duration-300 ${requiresUntaggedConfirmation ? "opacity-50 grayscale cursor-not-allowed" : ""}`}
              onClick={handleGenerate}
              disabled={Boolean(notVerifiedReason) || requiresUntaggedConfirmation || generationStatus === "processing"}
            >
              {generationStatus === "processing" ? (
                <>
                  <Loader2 className="mr-2 h-5 w-5 animate-spin" />
                  Processing...
                </>
              ) : isCompleted ? (
                <>Recalculate Attainment</>
              ) : (
                <>Generate Attainment</>
              )}
            </Button>
            </span>
            {notVerifiedReason && (
              <p className="text-sm text-muted-foreground font-medium mt-3 text-center">
                {notVerifiedReason} Use the checklist above.
              </p>
            )}
            {requiresUntaggedConfirmation && (
              <p className="text-sm text-amber-700 font-medium mt-3 text-center">
                Please click &quot;Continue anyway&quot; above to acknowledge untagged questions before generating.
              </p>
            )}
            {generationError && (
              <p className="text-sm text-red-600 font-medium mt-3 text-center max-w-lg">
                {generationError}
              </p>
            )}
          </div>
        ) : (
          <p className="text-sm text-muted-foreground mt-6 text-center">
            {hasQp
              ? "Extract the student marks to generate attainment."
              : "Extract the questions, then the student marks, to generate attainment."}
          </p>
        )}

        {/* Results Area */}
        {!attainmentCalc && canGenerate && !notVerifiedReason && (
          <div className="rounded-xl border border-blue-200 bg-blue-50/70 p-6 text-center space-y-2 mt-6">
            <CheckCircle2 className="w-8 h-8 text-blue-600 mx-auto" />
            <h3 className="text-base font-semibold text-blue-900 font-heading">
              Questions and marks saved — click Generate to calculate attainment
            </h3>
            <p className="text-sm text-blue-700">
              All required files have been verified. Click the Generate Attainment button above to run the CO attainment analysis.
            </p>
          </div>
        )}

        <DownloadSection
          enabled={isCompleted}
          calculationId={attainmentCalc?.id ?? null}
          coursePolicyId={coursePolicyId}
        />

        {isCompleted && (
          <div className="animate-in fade-in slide-in-from-bottom-4 duration-700 space-y-8">
            <StatisticsSection
              attainment={`${overallAttainment}%`}
              questions={`${questionRows.length > 0 ? questionRows.length : savedQuestions.length}`}
              students={`${totalStudentsEvaluated ?? "—"}`}
              status="Completed"
            />

            <WorkspaceTablesSection
              coRows={coRows}
              questionRows={questionRows}
              threshold={attainmentCalc?.threshold ?? 40}
            />

            <WorkspaceChartsSection
              coData={coRows.map((r) => ({ name: r.co, attainment: Math.round(r.attainmentPct * 100) / 100 }))}
              questionData={questionRows
                .filter((r) => r.attainmentPct !== null)
                .map((r) => ({ name: r.question, attainment: Math.round((r.attainmentPct ?? 0) * 100) / 100 }))}
            />
          </div>
        )}

        {assessment && <HistoryPanel scope="assessment" id={assessment.id} refreshKey={historyKey} />}

        {/* Success Toast */}
        {showToast && (
          <div className="fixed bottom-6 right-6 z-50 bg-[#1e293b] text-white px-6 py-3 rounded-lg shadow-lg flex items-center gap-3 animate-in fade-in slide-in-from-bottom-4">
            <div className="w-2 h-2 rounded-full bg-green-400 animate-pulse" />
            <p className="text-sm font-medium">{toastMessage}</p>
          </div>
        )}
      </div>
    </div>
  );
}
