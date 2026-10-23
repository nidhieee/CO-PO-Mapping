"use client";

import { use, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  BadgeCheck,
  Check,
  ClipboardList,
  Grid3x3,
  ListChecks,
  Loader2,
  Lock,
  LockOpen,
  Network,
  Target,
} from "lucide-react";
import { PageHeader } from "@/components/shared/PageHeader";
import { NotFoundState } from "@/components/shared/NotFoundState";
import { VerificationBadge } from "@/components/shared/VerificationBadge";
import { Button } from "@/components/shared/Button";
import { Modal } from "@/components/shared/Modal";
import { Loader } from "@/components/class-dashboard/Loader";
import {
  EditableTable,
  type EditableRow,
  type EditableTableHandle,
} from "@/components/review/EditableTable";
import {
  MappingGrid,
  type MappingGridHandle,
} from "@/components/review/MappingGrid";
import { ValidationPanel } from "@/components/review/ValidationPanel";
import { ReviewSteps, type ReviewStep } from "@/components/review/ReviewSteps";
import { UnlockConfirmModal, VerifyConfirmModal, useUnlockImpact } from "@/components/review/ReviewConfirmModals";
import {
  CoursePolicyDetailsForm,
  type CoursePolicyDetailsFormHandle,
} from "@/components/review/CoursePolicyDetailsForm";
import { ASSESSMENT_TYPE_OPTIONS } from "@/components/class-dashboard/AddAssessmentModal";
import { useAuth } from "@/components/providers/AuthProvider";
import { useData } from "@/components/providers/DataProvider";
import { useRouteRecords } from "@/hooks/useRouteRecords";
import { useUnsavedChangesGuard } from "@/hooks/useUnsavedChangesGuard";
import { classLabel, courseLabel } from "@/lib/displayName";
import { classPath, coursePath, DASHBOARD_PATH } from "@/lib/routes";
import { byOutcomeCode } from "@/lib/utils";
import { AssessmentCoGrid, type AssessmentCoGridHandle } from "@/components/review/AssessmentCoGrid";
import { ApiError } from "@/services/apiClient";
import * as classesApi from "@/services/classes";
import * as cpApi from "@/services/coursePolicies";
import type {
  CoursePolicyDetails,
  CoursePolicyRead,
  OutcomeKind,
  ValidationIssue,
  ValidationReport,
} from "@/services/coursePolicies";

type StepId = "details" | "cos" | "outcomes" | "mapping" | "scheme";

/** The review, in order (T2.2b, T2.2c): each step is confirmed before the next. */
const STEPS: ReviewStep<StepId>[] = [
  { id: "details", label: "Details", icon: ClipboardList },
  { id: "cos", label: "COs", icon: Target },
  { id: "outcomes", label: "POs & PSOs", icon: ListChecks },
  { id: "mapping", label: "CO-PO mapping", icon: Grid3x3 },
  { id: "scheme", label: "Assessment scheme", icon: Network },
];
const STEP_IDS = STEPS.map((s) => s.id);

const EDIT_SOURCES = ["details", "cos", "pos", "psos", "mapping", "scheme", "coMap"] as const;
type EditSource = (typeof EDIT_SOURCES)[number];

/** Where each step's unsaved edits live. */
const STEP_SOURCES: Record<StepId, EditSource[]> = {
  details: ["details"],
  cos: ["cos"],
  outcomes: ["pos", "psos"],
  mapping: ["mapping"],
  scheme: ["scheme", "coMap"],
};

/** Which step a validation message is about. */
function issueStep(issue: ValidationIssue): StepId {
  switch (issue.code) {
    case "NO_COURSE_OUTCOMES":
      return "cos";
    case "NONSTANDARD_PO_LIST":
    case "NO_PSOS":
    case "NO_PROGRAM_OUTCOMES":
      return "outcomes";
    case "NO_ASSESSMENT_SCHEME":
    case "ASSESSMENT_NOT_IN_CO_MAP":
    case "CO_MAP_ROW_UNMATCHED":
    case "CO_MAP_NOT_APPLIED":
      return "scheme";
    case "COURSE_CODE_MISMATCH":
      return "details";
    case "CO_WITHOUT_PO":
    case "STRENGTH_OUT_OF_RANGE":
    case "MAPPING_LEGEND_REVERSED":
    case "MAPPING_LEGEND_MISSING":
      return "mapping";
  }
  switch (issue.ref?.kind) {
    case "course_outcome":
      return "cos";
    case "program_outcome":
    case "program_specific_outcome":
      return "outcomes";
    case "mapping":
      return "mapping";
    default:
      return "details";
  }
}

function countIssues(report: ValidationReport | null) {
  const counts: Record<StepId, { errors: number; warnings: number }> = {
    details: { errors: 0, warnings: 0 },
    cos: { errors: 0, warnings: 0 },
    outcomes: { errors: 0, warnings: 0 },
    mapping: { errors: 0, warnings: 0 },
    scheme: { errors: 0, warnings: 0 },
  };
  for (const e of report?.errors ?? []) counts[issueStep(e)].errors += 1;
  for (const w of report?.warnings ?? []) counts[issueStep(w)].warnings += 1;
  return counts;
}

function formatMarks(value: number | null): string {
  if (value === null || value === undefined) return "—";
  return Number.isInteger(value) ? String(value) : String(Number(value.toFixed(2)));
}

// ── Review progress, per course policy, in this browser ──
interface StoredProgress {
  step: StepId;
  confirmed: StepId[];
}

const progressKey = (policyId: string) => `attainx.cp-review.${policyId}`;

function readProgress(policyId: string): StoredProgress | null {
  try {
    const raw = window.localStorage.getItem(progressKey(policyId));
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<StoredProgress>;
    return {
      step: STEP_IDS.includes(parsed.step as StepId) ? (parsed.step as StepId) : "details",
      confirmed: Array.isArray(parsed.confirmed)
        ? parsed.confirmed.filter((id): id is StepId => STEP_IDS.includes(id as StepId))
        : [],
    };
  } catch {
    return null;
  }
}

function writeProgress(policyId: string, progress: StoredProgress): void {
  try {
    window.localStorage.setItem(progressKey(policyId), JSON.stringify(progress));
  } catch {
    // Storage unavailable: progress lasts until the page is left
  }
}

export default function CoursePolicyReviewPage({
  params,
}: {
  params: Promise<{ courseSlug: string; classSlug: string }>;
}) {
  const { courseSlug, classSlug } = use(params);
  const router = useRouter();
  const { user } = useAuth();
  const isAdmin = user.role === "ADMIN";
  const { error: dataError, refreshCourse } = useData();
  // A renamed course or class (its slug changed) is followed to this same page
  const { course, classInfo, notFound, resolving } = useRouteRecords(
    { courseSlug, classSlug },
    { subPath: "/course-policy" }
  );
  const classId = classInfo?.id ?? "";
  const courseId = course?.id ?? "";

  const [policy, setPolicy] = useState<CoursePolicyRead | null>(null);
  const [report, setReport] = useState<ValidationReport | null>(null);
  const [loadState, setLoadState] = useState<"loading" | "ready" | "none" | "error">("loading");
  const [pageError, setPageError] = useState<string | null>(null);
  const [validating, setValidating] = useState(false);

  const [step, setStep] = useState<StepId>("details");
  const [confirmed, setConfirmed] = useState<StepId[]>([]);
  const [focusId, setFocusId] = useState<string | null>(null);

  const detailsRef = useRef<CoursePolicyDetailsFormHandle>(null);
  const cosRef = useRef<EditableTableHandle>(null);
  const posRef = useRef<EditableTableHandle>(null);
  const psosRef = useRef<EditableTableHandle>(null);
  const mappingRef = useRef<MappingGridHandle>(null);
  const schemeRef = useRef<EditableTableHandle>(null);
  const coMapRef = useRef<AssessmentCoGridHandle>(null);

  const [dirty, setDirty] = useState<Record<EditSource, boolean>>({
    details: false,
    cos: false,
    pos: false,
    psos: false,
    mapping: false,
    scheme: false,
    coMap: false,
  });
  // One stable callback per source, so the tables' effects don't re-run
  const dirtySetters = useMemo(
    () =>
      Object.fromEntries(
        EDIT_SOURCES.map((source) => [
          source,
          (value: boolean) => setDirty((d) => (d[source] === value ? d : { ...d, [source]: value })),
        ])
      ) as Record<EditSource, (value: boolean) => void>,
    []
  );
  const hasUnsaved = Object.values(dirty).some(Boolean);
  // The current step holds edits "Looks correct, next" would save
  const stepDirty = STEP_SOURCES[step].some((source) => dirty[source]);
  const guard = useUnsavedChangesGuard(hasUnsaved);

  const [verifying, setVerifying] = useState(false);
  const [verifyErrors, setVerifyErrors] = useState<ValidationIssue[]>([]);
  const [verifyMessage, setVerifyMessage] = useState<string | null>(null);
  const [confirmVerifyOpen, setConfirmVerifyOpen] = useState(false);
  const [confirmUnlockOpen, setConfirmUnlockOpen] = useState(false);
  const unlockImpact = useUnlockImpact();

  const policyId = policy?.id ?? null;

  /** Reloads the policy and its checks (after every save). */
  /** Reloads the policy and its checks; returns the new checks (null if that failed). */
  const refresh = useCallback(async (id: string): Promise<ValidationReport | null> => {
    setValidating(true);
    try {
      const [fresh, checks] = await Promise.all([cpApi.getCoursePolicy(id), cpApi.validateCoursePolicy(id)]);
      setPolicy(fresh);
      setReport(checks);
      setPageError(null);
      return checks;
    } catch (err) {
      setPageError(err instanceof ApiError ? err.message : "Could not reload the course policy.");
      return null;
    } finally {
      setValidating(false);
    }
  }, []);

  useEffect(() => {
    if (!classId) return;
    let ignore = false;
    classesApi
      .listCoursePoliciesForClass(classId)
      .then(async (list) => {
        if (ignore) return;
        if (list.length === 0) {
          setLoadState("none");
          return;
        }
        await refresh(list[0].id);
        if (!ignore) setLoadState("ready");
      })
      .catch((err) => {
        if (ignore) return;
        setPageError(err instanceof ApiError ? err.message : "Could not load the course policy.");
        setLoadState("error");
      });
    return () => {
      ignore = true;
    };
  }, [classId, refresh]);

  // Where this review had got to (kept per course policy in this browser),
  // taken over once the policy has loaded
  const [restoredFor, setRestoredFor] = useState<string | null>(null);
  if (policyId && restoredFor !== policyId) {
    setRestoredFor(policyId);
    const stored = readProgress(policyId);
    setStep(stored?.step ?? "details");
    setConfirmed(stored?.confirmed ?? []);
  }
  useEffect(() => {
    if (policyId && restoredFor === policyId) writeProgress(policyId, { step, confirmed });
  }, [policyId, restoredFor, step, confirmed]);

  const unconfirm = useCallback((id: StepId) => {
    setConfirmed((list) => (list.includes(id) ? list.filter((s) => s !== id) : list));
  }, []);

  /** Runs one save of `stepId`, then reloads the policy and everything that
   * shows the course (cards, titles, breadcrumbs); the save's own error goes
   * to the caller. An edit un-confirms its step. */
  const saved = useCallback(
    async (stepId: StepId, work: () => Promise<unknown>) => {
      if (!policyId) return;
      await work();
      unconfirm(stepId);
      setVerifyErrors([]);
      setVerifyMessage(null);
      await Promise.all([refresh(policyId), courseId ? refreshCourse(courseId, classId || undefined) : null]);
    },
    [policyId, refresh, unconfirm, refreshCourse, courseId, classId]
  );

  const selectIssue = (issue: ValidationIssue) => {
    setStep(issueStep(issue));
    setFocusId(issue.ref?.id ?? null);
  };

  const countsByStep = useMemo(() => countIssues(report), [report]);

  const errorCount = report?.errors.length ?? 0;
  const isVerified = policy?.review_status === "APPROVED";
  const stepIndex = STEP_IDS.indexOf(step);
  const isLastStep = stepIndex === STEPS.length - 1;
  const allConfirmed = STEP_IDS.every((id) => confirmed.includes(id));

  const goTo = (id: StepId) => {
    setStep(id);
    setFocusId(null);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  /** "Looks correct, next" (or on step 5 "Looks correct") saves all pending edits of that step, checks
   * it again, and moves on only if the step is then free of errors (T2.4, like the QP review). */
  const confirmStep = async () => {
    const hadEdits = stepDirty;
    let ok = true;
    if (step === "details") {
      ok = (await detailsRef.current?.save()) ?? true;
    } else if (step === "cos") {
      ok = (await cosRef.current?.savePending()) ?? true;
    } else if (step === "outcomes") {
      const okPos = (await posRef.current?.savePending()) ?? true;
      const okPsos = (await psosRef.current?.savePending()) ?? true;
      ok = okPos && okPsos;
    } else if (step === "mapping") {
      ok = (await mappingRef.current?.savePending()) ?? true;
    } else if (step === "scheme") {
      const okScheme = (await schemeRef.current?.savePending()) ?? true;
      // The scheme first: its cards are the grid's rows
      ok = okScheme && ((await coMapRef.current?.savePending()) ?? true);
    }

    if (!ok) {
      return;
    }
    // The saves reloaded the checks: read them fresh rather than from this render
    const checks = hadEdits && policyId ? await refresh(policyId) : report;
    if (countIssues(checks)[step].errors > 0) {
      unconfirm(step);
      return;
    }

    setConfirmed((list) => (list.includes(step) ? list : [...list, step]));
    if (!isLastStep) goTo(STEP_IDS[stepIndex + 1]);
  };

  const verify = async () => {
    if (!policyId) return;
    setVerifying(true);
    setVerifyErrors([]);
    setVerifyMessage(null);
    try {
      await cpApi.approveCoursePolicy(policyId);
      setConfirmVerifyOpen(false);
      // After verifying, redirect to the class dashboard (T2.2c)
      router.push(classPath(courseSlug, classSlug));
    } catch (err) {
      setConfirmVerifyOpen(false);
      const blocking = cpApi.verifyBlockingErrors(err);
      setVerifyErrors(blocking);
      setVerifyMessage(err instanceof ApiError ? err.message : "Could not mark the course policy as verified.");
      await refresh(policyId);
    } finally {
      setVerifying(false);
    }
  };

  const unlock = async () => {
    if (!policyId) return;
    setVerifying(true);
    setVerifyMessage(null);
    try {
      await cpApi.unlockCoursePolicy(policyId);
      setConfirmUnlockOpen(false);
      // A fresh review: every step is confirmed again
      setConfirmed([]);
      goTo("details");
      await refresh(policyId);
    } catch (err) {
      setConfirmUnlockOpen(false);
      setVerifyMessage(err instanceof ApiError ? err.message : "Could not unlock the course policy.");
    } finally {
      setVerifying(false);
    }
  };

  // ── Rows of the tables ──
  // POs / PSOs by number: PO1, PO2 … PO10 (NEW-17); COs keep their order
  const outcomeRows = (items: cpApi.OutcomeRead[], byNumber = false): EditableRow[] =>
    (byNumber ? [...items].sort(byOutcomeCode) : items).map((o) => ({ key: o.id, label: o.code, values: { code: o.code, description: o.description } }));

  const outcomeHandlers = (kind: OutcomeKind, stepId: StepId) => ({
    onCreate: (values: Record<string, string>) =>
      saved(stepId, () => cpApi.createOutcome(policyId!, kind, { code: values.code, description: values.description })),
    onUpdate: (key: string, values: Record<string, string>) =>
      saved(stepId, () => cpApi.updateOutcome(policyId!, kind, key, values)),
    onDelete: (key: string) => saved(stepId, () => cpApi.deleteOutcome(policyId!, kind, key)),
  });

  const schemeRows: EditableRow[] = (policy?.assessment_scheme ?? []).map((item, index) => {
    const view = policy?.assessment_scheme_rows?.[index];
    const marks =
      view?.total_marks !== null && view?.total_marks !== undefined
        ? `${formatMarks(view.total_marks)}${view.cards > 1 ? ` × ${view.cards} cards` : ""}`
        : "—";
    // The term-end exam (TEE) gets no card and is not in attainment (T4.1b);
    // a total row (ICA, Total) adds up the other rows and makes no card either (NEW-15)
    const marksText =
      view?.in_attainment === false ? `${marks} · no card` : view?.is_total ? `${marks} · Total · no card` : marks;
    const effectiveType = String(item.type || view?.type || "");
    return {
      key: String(index),
      label: item.assessment_type || `Item ${index + 1}`,
      values: {
        assessment_type: String(item.assessment_type ?? ""),
        type: effectiveType,
        weightage: String(item.weightage ?? ""),
        group: String(item.group ?? ""),
        rules: String(item.rules ?? ""),
      },
      extra: [marksText],
    };
  });

  // ── Page states ──
  const courseName = (course && courseLabel(course).primary) || "Course";
  const className = (classInfo && classLabel(classInfo).primary) || "Class";
  const backHref = classInfo ? classPath(courseSlug, classSlug) : coursePath(courseSlug);

  // Once loaded, the page stays up while a renamed course / class is followed
  if (!policy && (resolving || (classId && loadState === "loading"))) {
    return (
      <div className="w-full font-body">
        <Loader />
      </div>
    );
  }

  if (!policy && (notFound || !classInfo || loadState === "none") && !dataError) {
    return (
      <NotFoundState
        what={classInfo ? "Course Policy" : "Class"}
        backHref={backHref}
        backLabel={classInfo ? "Back to Class" : "Back to Classes"}
      />
    );
  }

  const stepErrors = countsByStep[step].errors;
  // Pending edits may be the fix: "Looks correct, next" saves them and checks again
  const nextBlockedReason = stepErrors && !stepDirty ? "Fix this step's errors first" : undefined;
  const verifyBlockedReason = !allConfirmed
    ? "Confirm every step first"
    : errorCount > 0
      ? "Fix the errors listed above first"
      : hasUnsaved
        ? "Save the open edits first"
        : undefined;

  return (
    <div className="w-full font-body animate-in fade-in duration-500 overflow-visible">
      <div className="w-full space-y-6">
        {(dataError || pageError) && (
          <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {pageError || dataError}
          </div>
        )}

        <PageHeader
          title={
            <span className="flex flex-wrap items-center gap-3">
              {policy?.course_name || "Course Policy"}
              {policy && (
                <VerificationBadge
                  verified={isVerified}
                  name={policy.reviewed_by_name}
                  date={policy.reviewed_at}
                />
              )}
            </span>
          }
          subtitle={`Course policy of ${className}${policy ? ` · ${policy.academic_year}` : ""}`}
          breadcrumbs={[
            { label: "Dashboard", href: DASHBOARD_PATH },
            { label: courseName, href: coursePath(courseSlug) },
            { label: className, href: classPath(courseSlug, classSlug) },
            { label: "Course policy" },
          ]}
          backButton={{ href: classPath(courseSlug, classSlug), label: "Back to Class" }}
        />

        {policy && (
          <>
            {isVerified ? (
              <p className="flex items-start gap-2 rounded-xl border border-border/40 bg-white px-4 py-3 text-sm text-slate-600">
                <Lock className="h-4 w-4 shrink-0 mt-0.5 text-slate-500" />
                This course policy is verified and locked: it can be read but not edited, replaced or
                verified again. Only an admin can unlock it.
              </p>
            ) : (
              <ValidationPanel report={report} loading={validating} onSelect={selectIssue} />
            )}

            <ReviewSteps
              steps={STEPS}
              current={step}
              confirmed={confirmed}
              counts={countsByStep}
              readOnly={isVerified}
              onSelect={goTo}
            />

            {/* Every step stays mounted, so unsaved row edits survive moving between steps */}
            <section aria-label="Details" hidden={step !== "details"}>
              <CoursePolicyDetailsForm
                ref={detailsRef}
                policy={policy}
                readOnly={isVerified}
                onSave={(fields: CoursePolicyDetails) =>
                  saved("details", () => cpApi.updateCoursePolicy(policy.id, fields))
                }
                onDirtyChange={dirtySetters.details}
                focusField={step === "details" && focusId === policy.id ? "course_code" : null}
              />
            </section>

            <section aria-label="Course outcomes" hidden={step !== "cos"}>
              <EditableTable
                ref={cosRef}
                title="Course outcomes"
                description="Code and description of each CO, as in the course policy."
                columns={[
                  { key: "code", label: "Code", placeholder: "CO1", widthClass: "w-28", mono: true },
                  { key: "description", label: "Description", multiline: true },
                ]}
                rows={outcomeRows(policy.course_outcomes)}
                noun="CO"
                emptyText="No course outcomes yet."
                readOnly={isVerified}
                onDirtyChange={dirtySetters.cos}
                focusKey={step === "cos" ? focusId : null}
                {...outcomeHandlers("course-outcomes", "cos")}
              />
            </section>

            <section aria-label="Program outcomes and program-specific outcomes" hidden={step !== "outcomes"} className="space-y-8">
              <EditableTable
                ref={posRef}
                title="Program outcomes"
                columns={[
                  { key: "code", label: "Code", placeholder: "PO1", widthClass: "w-28", mono: true },
                  { key: "description", label: "Description", multiline: true },
                ]}
                rows={outcomeRows(policy.program_outcomes, true)}
                noun="PO"
                emptyText="No program outcomes yet."
                readOnly={isVerified}
                onDirtyChange={dirtySetters.pos}
                focusKey={step === "outcomes" ? focusId : null}
                {...outcomeHandlers("program-outcomes", "outcomes")}
              />
              <EditableTable
                ref={psosRef}
                title="Program-specific outcomes"
                columns={[
                  { key: "code", label: "Code", placeholder: "PSO1", widthClass: "w-28", mono: true },
                  { key: "description", label: "Description", multiline: true },
                ]}
                rows={outcomeRows(policy.program_specific_outcomes, true)}
                noun="PSO"
                emptyText="No program-specific outcomes yet."
                readOnly={isVerified}
                onDirtyChange={dirtySetters.psos}
                focusKey={step === "outcomes" ? focusId : null}
                {...outcomeHandlers("program-specific-outcomes", "outcomes")}
              />
            </section>

            <section aria-label="CO-PO mapping" hidden={step !== "mapping"}>
              <MappingGrid
                ref={mappingRef}
                cos={policy.course_outcomes}
                pos={policy.program_outcomes}
                psos={policy.program_specific_outcomes}
                mappings={policy.co_po_mappings}
                readOnly={isVerified}
                onSet={(coId, target, strength) =>
                  saved("mapping", () => cpApi.setMappingCell(policy.id, { co_id: coId, ...target, strength }))
                }
                onDirtyChange={dirtySetters.mapping}
                focusId={step === "mapping" ? focusId : null}
              />
            </section>

            <section aria-label="Assessment scheme" hidden={step !== "scheme"}>
              {policy.assessment_warning && (
                <div role="alert" className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800 mb-3">
                  <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
                  <span>{policy.assessment_warning}</span>
                </div>
              )}
              <EditableTable
                ref={schemeRef}
                title="Assessment scheme"
                columns={[
                  { key: "assessment_type", label: "Name", placeholder: "Class Test" },
                  {
                    key: "type",
                    label: "Type",
                    options: ASSESSMENT_TYPE_OPTIONS,
                    widthClass: "w-44",
                  },
                  { key: "weightage", label: "Marks (as written)", placeholder: "20 Marks", widthClass: "w-40" },
                  // The group heading of the scheme table ("Class Tests", "Term-work"), M3.4
                  { key: "group", label: "Group", placeholder: "Term-work", widthClass: "w-36" },
                  { key: "rules", label: "Rules", multiline: true },
                ]}
                extraColumns={["Marks"]}
                rows={schemeRows}
                noun="item"
                emptyText="No assessment scheme in this course policy."
                positional
                readOnly={isVerified}
                onDirtyChange={dirtySetters.scheme}
                onCreate={(values) => saved("scheme", () => cpApi.addSchemeItem(policy.id, values))}
                onUpdate={(key, values) => saved("scheme", () => cpApi.updateSchemeItem(policy.id, Number(key), values))}
                onDelete={(key) => saved("scheme", () => cpApi.deleteSchemeItem(policy.id, Number(key)))}
              />
              <AssessmentCoGrid
                ref={coMapRef}
                cards={policy.assessment_cards ?? []}
                cos={policy.course_outcomes}
                map={policy.assessment_co_map ?? null}
                readOnly={isVerified}
                onDirtyChange={dirtySetters.coMap}
                onSave={(entries) => saved("scheme", () => cpApi.setAssessmentCoMap(policy.id, entries))}
              />
            </section>
          </>
        )}
      </div>

      {/* ── Step controls and verifying: sticky at bottom of main content, never below or over footer ── */}
      {policy && (
        <div className="sticky bottom-0 z-20 mt-8 pb-4">
          <div className="rounded-xl border border-border/40 bg-white/95 px-4 py-3 shadow-lg backdrop-blur-sm">
            {verifyMessage && (
              <div role="alert" className="mb-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
                <p className="flex items-start gap-2">
                  <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
                  <span>{verifyErrors.length ? "Fix these before verifying:" : verifyMessage}</span>
                </p>
                {verifyErrors.length > 0 && (
                  <ul className="mt-1 ml-6 list-disc space-y-0.5">
                    {verifyErrors.map((e, i) => (
                      <li key={`${e.code}-${e.ref?.id ?? i}`}>
                        <button type="button" className="text-left underline-offset-2 hover:underline cursor-pointer" onClick={() => selectIssue(e)}>
                          {e.message}
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}
            <div className="flex flex-wrap items-center justify-between gap-3">
              {isVerified ? (
                <VerificationBadge verified name={policy.reviewed_by_name} date={policy.reviewed_at} />
              ) : (
                <span className="text-sm text-muted-foreground">
                  Step {stepIndex + 1} of {STEPS.length}
                  {" · "}
                  {stepErrors > 0
                    ? stepDirty
                      ? "Save your changes to check this step again."
                      : `Fix ${stepErrors} error${stepErrors === 1 ? "" : "s"} in this step to continue.`
                    : isLastStep
                      ? allConfirmed
                        ? "Every step is confirmed."
                        : `${STEPS.length - confirmed.length} step${STEPS.length - confirmed.length === 1 ? "" : "s"} still to confirm.`
                      : "Check this step, then confirm it."}
                </span>
              )}

              <div className="flex flex-wrap items-center gap-2">
                <Button
                  variant="outline"
                  onClick={() => goTo(STEP_IDS[stepIndex - 1])}
                  disabled={stepIndex === 0}
                  className="bg-white"
                >
                  <ArrowLeft className="h-4 w-4" />
                  Back
                </Button>

                {isVerified ? (
                  <>
                    {!isLastStep && (
                      <Button variant="outline" onClick={() => goTo(STEP_IDS[stepIndex + 1])} className="bg-white">
                        Next
                        <ArrowRight className="h-4 w-4" />
                      </Button>
                    )}
                    {isAdmin && (
                      <Button
                        variant="outline"
                        onClick={() => {
                          unlockImpact.request(() => cpApi.getCoursePolicyUnlockImpact(policy.id));
                          setConfirmUnlockOpen(true);
                        }}
                        disabled={verifying}
                        className="bg-white"
                      >
                        <LockOpen className="h-4 w-4" />
                        Unlock
                      </Button>
                    )}
                  </>
                ) : (
                  <>
                    {!(isLastStep && confirmed.includes(step)) && (
                      // A disabled button gets no hover, so the tooltip sits on its wrapper
                      <span title={nextBlockedReason}>
                        <Button
                          variant={isLastStep ? "outline" : "primary"}
                          onClick={() => void confirmStep()}
                          disabled={Boolean(nextBlockedReason) || validating}
                          className={isLastStep ? "bg-white" : undefined}
                        >
                          <Check className="h-4 w-4" />
                          {isLastStep ? "Looks correct" : "Looks correct, next"}
                          {!isLastStep && <ArrowRight className="h-4 w-4" />}
                        </Button>
                      </span>
                    )}
                    {isLastStep && (
                      <span title={verifyBlockedReason}>
                        <Button
                          variant="primary"
                          onClick={() => setConfirmVerifyOpen(true)}
                          disabled={Boolean(verifyBlockedReason) || verifying || validating}
                        >
                          {verifying ? <Loader2 className="h-4 w-4 animate-spin" /> : <BadgeCheck className="h-4 w-4" />}
                          Mark as verified
                        </Button>
                      </span>
                    )}
                  </>
                )}
              </div>
            </div>
          </div>
        </div>
      )}

      <VerifyConfirmModal
        isOpen={confirmVerifyOpen}
        what="course policy"
        busy={verifying}
        onClose={() => setConfirmVerifyOpen(false)}
        onConfirm={() => void verify()}
      />

      <UnlockConfirmModal
        isOpen={confirmUnlockOpen}
        what="course policy"
        busy={verifying}
        impact={unlockImpact.impact}
        scope="every assessment of this class"
        onClose={() => setConfirmUnlockOpen(false)}
        onConfirm={() => void unlock()}
      />

      <Modal
        isOpen={guard.pendingHref !== null}
        onClose={guard.stay}
        title="Leave without saving?"
        size="sm"
        footer={
          <>
            <Button variant="outline" onClick={guard.stay}>
              Stay on this page
            </Button>
            <Button variant="danger" onClick={guard.leave}>
              Leave
            </Button>
          </>
        }
      >
        <p className="text-sm text-gray-600">
          Some rows have changes that are not saved yet. Leaving this page discards them.
        </p>
      </Modal>
    </div>
  );
}
