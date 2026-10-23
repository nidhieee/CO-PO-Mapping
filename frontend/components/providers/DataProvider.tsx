"use client";

import React, { createContext, useContext, useState, useMemo, useEffect, useCallback, useRef, ReactNode } from "react";
import type { Course, DashboardStats } from "@/types/dashboard";
import type { CourseClassesData, ClassEntry } from "@/types/classes";
import type { Assessment, CreateFromPolicyOutcome } from "@/components/class-dashboard/AssessmentGrid";

import * as coursesApi from "@/services/courses";
import * as classesApi from "@/services/classes";
import * as assessmentsApi from "@/services/assessments";
import * as dashboardApi from "@/services/dashboard";
import { ApiError, isPasswordChangeRequired } from "@/services/apiClient";
import type { CourseRead } from "@/services/courses";
import type { ClassRead } from "@/services/classes";
import type { AssessmentRead } from "@/services/assessments";
import { cpJobResult, isJobFinished, type CpJobResult } from "@/services/jobs";
import { getJobSnapshot, watchJob } from "@/hooks/useJob";
import { isMarksOnlyType } from "@/constants/assessmentTypes";

function isoDatePart(iso: string | null | undefined): string {
  return iso ? iso.slice(0, 10) : "";
}

/** `course_slug` / `class_slug` are the readable URL segments from the
 * backend (UX-04). They are only for building links; every API call and
 * every key in the state below uses the UUID in `id`. */
function mapCourse(c: CourseRead): Course {
  return {
    id: c.id,
    course_code: c.code,
    course_name: c.name,
    abbreviation: c.abbreviation || "",
    course_slug: c.slug,
    semester: "",
    number_of_classes: c.class_count,
    student_count: c.student_count,
    draft_class_count: c.draft_class_count,
    last_updated: isoDatePart(c.updated_at),
  };
}

function mapClass(c: ClassRead): ClassEntry {
  return {
    id: c.id,
    course_id: c.course_id,
    class_name: c.class_name,
    abbreviation: c.abbreviation || "",
    class_slug: c.slug,
    division: c.division || "",
    branch: c.branch || "",
    semester: c.semester ? Number(c.semester) || 0 : 0,
    student_strength: (c.student_count !== undefined && c.student_count !== null) ? c.student_count : (c.strength ?? 0),
    academic_year: c.academic_year,
    setup_status: c.setup_status || "active",
    last_updated: isoDatePart(c.updated_at),
  };
}

/** Map backend assessment to frontend model (T4.2: student_count and co_percentage). */
function mapAssessment(a: AssessmentRead): Assessment {
  return {
    id: a.id,
    slug: a.slug,
    class_id: a.class_id,
    name: a.name,
    type: a.type || "Mid-Term",
    totalMarks: a.total_marks ?? 0,
    coAttainment: a.co_percentage != null ? Number(a.co_percentage) : null,
    studentCount: a.student_count ?? 0,
    lastUpdated: isoDatePart(a.updated_at),
    date: a.date,
    status: a.status,
    source: a.source,
    scaledMarks: a.scaled_marks,
    sourceNote: a.source_note,
    coIds: a.co_ids ?? [],
    coCodes: a.co_codes ?? [],
    coSource: a.co_source ?? null,
  };
}

/** What a finished Course Policy job created, in the shape the UI lists it. */
export function outcomeFromCpResult(result: CpJobResult): CreateFromPolicyOutcome {
  return {
    created: result.created_assessments.map(mapAssessment),
    warning: result.assessment_warning,
  };
}

const EMPTY_STATS: DashboardStats = {
  total_courses: 0,
  total_classes: 0,
  total_students: 0,
  total_assessments: 0,
};

function errorMessage(err: unknown, fallback: string): string {
  return err instanceof ApiError ? err.message : fallback;
}

export interface CourseFormData {
  course_name: string;
  course_code: string;
  abbreviation: string;
}

export interface DataContextType {
  courses: Course[];
  classes: Record<string, CourseClassesData>;
  assessments: Record<string, Assessment[]>;
  stats: DashboardStats;
  loading: boolean;
  error: string | null;

  // Course actions
  addCourse: (data: CourseFormData) => Promise<void>;
  updateCourse: (courseId: string, data: CourseFormData) => Promise<void>;
  deleteCourse: (courseId: string) => Promise<void>;

  // Class actions
  addClass: (courseId: string, cls: ClassEntry, policyFile?: File | null) => Promise<ClassEntry>;
  createDraftClass: (courseId: string, cls: Partial<ClassEntry>) => Promise<ClassEntry>;
  /** Class id -> the Course Policy extraction job last started for it (running
   * or finished). Follow one with hooks/useClassPolicyJob.ts. */
  classPolicyJobs: Record<string, string>;
  /** Starts following a class's CP job; its result is applied here when it
   * succeeds, whichever page the user is on by then. */
  trackClassPolicyJob: (classId: string, jobId: string) => void;
  /** Forgets a class's CP job (it keeps running if it has not finished). */
  clearClassPolicyJob: (classId: string) => void;
  /** Creates the CP's assessment cards for a class that doesn't have them yet. */
  createAssessmentsFromPolicy: (classId: string) => Promise<CreateFromPolicyOutcome>;
  /** Resolves with the saved class — its slug changes when the abbreviation does. */
  updateClass: (courseId: string, cls: ClassEntry) => Promise<ClassEntry>;
  deleteClass: (courseId: string, classId: string) => Promise<void>;

  // Assessment actions
  addAssessment: (classId: string, assessment: Assessment) => Promise<Assessment>;
  updateAssessment: (classId: string, assessment: Assessment) => Promise<void>;
  deleteAssessment: (classId: string, assessmentId: string) => Promise<void>;
  resetClassData: (classId: string) => void;
  /** Loads one course again — its name, code and slug, its classes, the
   * given class's assessments — plus the totals. Call after a change made
   * elsewhere (e.g. a course policy edit that renamed the course, T2.2b),
   * so cards, titles and breadcrumbs show it without a reload. */
  refreshCourse: (courseId: string, classId?: string) => Promise<void>;
  /** Loads everything from the backend again. */
  reload: () => void;
  /** Bumped whenever an attainment result may have changed (Generate,
   * replace, unlock, COs tested): the class attainment reloads (T4.1). */
  attainmentVersion: number;
  refreshAttainment: () => void;
}

const DataContext = createContext<DataContextType | null>(null);

export function useData() {
  const context = useContext(DataContext);
  if (!context) {
    throw new Error("useData must be used within a DataProvider");
  }
  return context;
}

/**
 * Everything the signed-in user has loaded: courses, classes, assessments
 * and totals. It holds one user's data only — AuthProvider mounts it per
 * user and unmounts it on sign-out, so nothing here outlives a session.
 */
export function DataProvider({ children }: { children: ReactNode }) {
  const [courses, setCourses] = useState<Course[]>([]);
  const [classes, setClasses] = useState<Record<string, CourseClassesData>>({});
  const [assessments, setAssessments] = useState<Record<string, Assessment[]>>({});
  const [stats, setStats] = useState<DashboardStats>(EMPTY_STATS);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadToken, setReloadToken] = useState(0);
  const reload = useCallback(() => setReloadToken((token) => token + 1), []);
  const [attainmentVersion, setAttainmentVersion] = useState(0);
  const refreshAttainment = useCallback(() => setAttainmentVersion((v) => v + 1), []);

  // Initial load (and every reload()): courses -> classes per course (parallel) -> assessments
  // per class (parallel). Eager/all-at-once, mirroring the previous mock
  // architecture's simplicity — acceptable at this app's expected scale;
  // see the plan's documented scope boundary for why this isn't optimized
  // further (no backend summary/rollup endpoint to do it in fewer calls).
  useEffect(() => {
    let cancelled = false;

    async function load() {
      setLoading(true);
      setError(null);
      try {
        const [courseRows, statsRow] = await Promise.all([
          coursesApi.listCourses(),
          dashboardApi.getDashboardStats(),
        ]);

        const perCourse = await Promise.all(
          courseRows.map(async (c) => {
            try {
              const classRows = await classesApi.listClassesForCourse(c.id, { includeDrafts: true });
              return { course: c, classRows };
            } catch (err) {
              console.error(`Failed to load classes for course ${c.id}:`, err);
              return { course: c, classRows: [] };
            }
          })
        );

        const classesRecord: Record<string, CourseClassesData> = {};
        const allClassRows: ClassRead[] = [];
        for (const { course, classRows } of perCourse) {
          const mappedClasses = classRows.map(mapClass);
          classesRecord[course.id] = {
            course_code: course.code,
            course_name: course.name,
            course_slug: course.slug,
            total_classes: course.class_count,
            total_students: course.student_count,
            classes: mappedClasses,
          };
          allClassRows.push(...classRows);
        }

        const perClassAssessments = await Promise.all(
          allClassRows.map(async (cls) => {
            try {
              const rows = await assessmentsApi.listAssessmentsForClass(cls.id);
              return { classId: cls.id, assessments: rows.map(mapAssessment) };
            } catch (err) {
              console.error(`Failed to load assessments for class ${cls.id}:`, err);
              return { classId: cls.id, assessments: [] };
            }
          })
        );
        const assessmentsRecord: Record<string, Assessment[]> = {};
        for (const { classId, assessments: list } of perClassAssessments) {
          assessmentsRecord[classId] = list;
        }

        if (!cancelled) {
          setCourses(courseRows.map(mapCourse));
          setStats(statsRow);
          setClasses(classesRecord);
          setAssessments(assessmentsRecord);
        }
      } catch (err) {
        // A user with a temporary password is on the profile page setting a
        // new one; the data loads once that is done (not an error to show)
        if (!cancelled && !isPasswordChangeRequired(err)) {
          setError(errorMessage(err, "Failed to load data from the server."));
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    load();
    return () => {
      cancelled = true;
    };
  }, [reloadToken]);

  // Dashboard totals and per-course counts always come from the backend
  // (never derived from client state). Call after anything that creates or
  // deletes a course, class or assessment.
  const refreshCounts = useCallback(async () => {
    try {
      const [courseRows, statsRow] = await Promise.all([
        coursesApi.listCourses(),
        dashboardApi.getDashboardStats(),
      ]);
      setCourses(courseRows.map(mapCourse));
      setStats(statsRow);
    } catch (err) {
      console.error("Failed to refresh counts:", err);
    }
  }, []);

  const sortedCourses = useMemo(
    () => [...courses].sort((a, b) => a.course_name.localeCompare(b.course_name)),
    [courses]
  );

  // Sort classes alphabetically within each course
  const sortedClasses = useMemo(() => {
    const sorted: Record<string, CourseClassesData> = {};
    for (const courseId in classes) {
      const course = courses.find((c) => c.id === courseId);
      sorted[courseId] = {
        ...classes[courseId],
        course_slug: course?.course_slug ?? classes[courseId].course_slug,
        // Backend counts (active classes only)
        total_classes: course?.number_of_classes ?? 0,
        total_students: course?.student_count ?? 0,
        classes: [...classes[courseId].classes].sort((a, b) =>
          a.class_name.localeCompare(b.class_name)
        ),
      };
    }
    return sorted;
  }, [classes, courses]);

  // ── Course actions ──────────────────────────────────────────────
  const addCourse = useCallback(async (data: CourseFormData) => {
    const created = await coursesApi.createCourse({
      code: data.course_code,
      name: data.course_name,
      abbreviation: data.abbreviation,
    });
    const mapped = mapCourse(created);
    setCourses((prev) => [mapped, ...prev]);
    setClasses((prev) => ({
      ...prev,
      [mapped.id]: {
        course_code: mapped.course_code,
        course_name: mapped.course_name,
        course_slug: mapped.course_slug,
        total_classes: 0,
        total_students: 0,
        classes: [],
      },
    }));
    await refreshCounts();
  }, [refreshCounts]);

  const updateCourse = useCallback(async (courseId: string, data: CourseFormData) => {
    const updated = await coursesApi.updateCourse(courseId, {
      code: data.course_code,
      name: data.course_name,
      abbreviation: data.abbreviation,
    });
    const mapped = mapCourse(updated);
    setCourses((prev) => prev.map((c) => (c.id === courseId ? mapped : c)));
    setClasses((prev) => {
      const existing = prev[courseId];
      if (!existing) return prev;
      return {
        ...prev,
        [courseId]: { ...existing, course_code: mapped.course_code, course_name: mapped.course_name },
      };
    });
  }, []);

  const deleteCourse = useCallback(async (courseId: string) => {
    try {
      setError(null);
      await coursesApi.deleteCourse(courseId);
      // The delete cascades: drop the course's classes and their assessments too
      const deletedClassIds = (classes[courseId]?.classes || []).map((cl) => cl.id);
      setCourses((prev) => prev.filter((c) => c.id !== courseId));
      setClasses((prev) => {
        const next = { ...prev };
        delete next[courseId];
        return next;
      });
      setAssessments((prev) => {
        const next = { ...prev };
        for (const classId of deletedClassIds) delete next[classId];
        return next;
      });
    } catch (err) {
      setError(errorMessage(err, "Failed to delete course."));
      throw err;
    }
    await refreshCounts();
  }, [classes, refreshCounts]);

  // ── Class actions ────────────────────────────────────────────────
  const addClass = useCallback(async (courseId: string, cls: ClassEntry, policyFile?: File | null) => {
    const created = await classesApi.createClass(courseId, {
      academic_year: cls.academic_year,
      class_name: cls.class_name,
      abbreviation: cls.abbreviation,
      division: cls.division || null,
      branch: cls.branch || null,
      semester: cls.semester ? String(cls.semester) : null,
      strength: Number.isFinite(cls.student_strength) ? cls.student_strength : null,
    });
    if (policyFile) {
      // Restores real functionality where the Course Policy PDF is
      // collected/required by the form but was previously discarded —
      // sequenced after class creation since the upload endpoint needs a
      // real class_id.
      await classesApi.uploadCoursePolicy(created.id, policyFile);
    }
    const mapped = mapClass(created);
    setClasses((prev) => {
      const courseData = prev[courseId];
      if (!courseData) return prev;
      return {
        ...prev,
        [courseId]: {
          ...courseData,
          classes: [mapped, ...courseData.classes],
        },
      };
    });
    setAssessments((prev) => ({ ...prev, [mapped.id]: [] }));
    await refreshCounts();
    return mapped;
  }, [refreshCounts]);

  const updateClass = useCallback(async (courseId: string, cls: ClassEntry) => {
    const updated = await classesApi.updateClass(cls.id, {
      class_name: cls.class_name,
      abbreviation: cls.abbreviation,
      division: cls.division || null,
      branch: cls.branch || null,
      semester: cls.semester ? String(cls.semester) : null,
      strength: Number.isFinite(cls.student_strength) ? cls.student_strength : null,
    });
    const mapped = mapClass(updated);
    setClasses((prev) => {
      const courseData = prev[courseId];
      if (!courseData) return prev;
      return {
        ...prev,
        [courseId]: {
          ...courseData,
          classes: courseData.classes.map((c) => (c.id === mapped.id ? mapped : c)),
        },
      };
    });
    // Strength feeds the student totals
    await refreshCounts();
    return mapped;
  }, [refreshCounts]);

  const deleteClass = useCallback(async (courseId: string, classId: string) => {
    try {
      setError(null);
      await classesApi.deleteClass(classId);
      setClasses((prev) => {
        const courseData = prev[courseId];
        if (!courseData) return prev;
        return {
          ...prev,
          [courseId]: {
            ...courseData,
            classes: courseData.classes.filter((c) => c.id !== classId),
          },
        };
      });
      setAssessments((prev) => {
        const next = { ...prev };
        delete next[classId];
        return next;
      });
    } catch (err) {
      setError(errorMessage(err, "Failed to delete class."));
      throw err;
    }
    await refreshCounts();
  }, [refreshCounts]);

  // ── Assessment actions ──────────────────────────────────────────
  const addAssessment = useCallback(async (classId: string, assessment: Assessment) => {
    const created = await assessmentsApi.createAssessment(classId, {
      name: assessment.name,
      type: assessment.type,
      totalMarks: assessment.totalMarks,
      date: assessment.date || null,
    });
    const mapped = mapAssessment(created);
    // A card added by hand comes after the others (the API's order)
    setAssessments((prev) => ({
      ...prev,
      [classId]: [...(prev[classId] || []), mapped],
    }));
    await refreshCounts();
    return mapped;
  }, [refreshCounts]);

  const updateAssessment = useCallback(async (classId: string, assessment: Assessment) => {
    const updated = await assessmentsApi.updateAssessment(assessment.id, {
      name: assessment.name,
      type: assessment.type,
      totalMarks: assessment.totalMarks,
      date: assessment.date || null,
      // Only a marks-only assessment takes its COs on the card (T4.1)
      ...(isMarksOnlyType(assessment.type) && assessment.coIds ? { coIds: assessment.coIds } : {}),
    });
    // Changing the COs tested drops that assessment's result: the class attainment follows
    setAttainmentVersion((v) => v + 1);
    // coAttainment/studentCount/questionCount have no backend field (see
    // the plan's documented scope boundary) — preserve whatever the caller
    // passed in `assessment` (EditAssessmentModal may have deliberately
    // reset them on a type change) rather than the authoritative-but-blind
    // backend response or the stale previous list entry.
    const mapped: Assessment = {
      ...mapAssessment(updated),
      coAttainment: assessment.coAttainment,
      studentCount: assessment.studentCount,
      questionCount: assessment.questionCount,
    };
    setAssessments((prev) => ({
      ...prev,
      [classId]: (prev[classId] || []).map((a) => (a.id === mapped.id ? mapped : a)),
    }));
  }, []);

  const deleteAssessment = useCallback(async (classId: string, assessmentId: string) => {
    try {
      setError(null);
      await assessmentsApi.deleteAssessment(assessmentId);
      setAssessments((prev) => ({
        ...prev,
        [classId]: (prev[classId] || []).filter((a) => a.id !== assessmentId),
      }));
    } catch (err) {
      setError(errorMessage(err, "Failed to delete assessment."));
      throw err;
    }
    await refreshCounts();
  }, [refreshCounts]);

  const createDraftClass = useCallback(async (courseId: string, cls: Partial<ClassEntry>) => {
    const created = await classesApi.createClass(courseId, {
      academic_year: cls.academic_year || "",
      class_name: cls.class_name || "",
      abbreviation: cls.abbreviation || "",
      division: cls.division || null,
      branch: cls.branch || null,
      semester: cls.semester ? String(cls.semester) : null,
      strength: Number.isFinite(cls.student_strength) ? cls.student_strength : null,
      setup_status: "draft",
    });
    const mapped = mapClass(created);
    setClasses((prev) => {
      const courseData = prev[courseId];
      if (!courseData) return prev;
      return {
        ...prev,
        [courseId]: {
          ...courseData,
          classes: [mapped, ...courseData.classes],
        },
      };
    });
    await refreshCounts();
    return mapped;
  }, [refreshCounts]);

  const createAssessmentsFromPolicy = useCallback(async (classId: string) => {
    const result = await assessmentsApi.createAssessmentsFromCoursePolicy(classId);
    const created = result.created.map(mapAssessment);
    if (created.length > 0) {
      // Cards made from the course policy go before those added by hand: read
      // the list again in the API's order (append them if that read fails)
      try {
        const rows = await assessmentsApi.listAssessmentsForClass(classId);
        setAssessments((prev) => ({ ...prev, [classId]: rows.map(mapAssessment) }));
      } catch {
        setAssessments((prev) => ({
          ...prev,
          [classId]: [...(prev[classId] || []), ...created],
        }));
      }
    }
    await refreshCounts();
    return { created, warning: result.warning };
  }, [refreshCounts]);

  // ── Course Policy extraction jobs ───────────────────────────────
  const [classPolicyJobs, setClassPolicyJobs] = useState<Record<string, string>>({});
  // Job ids whose result is already in the state below
  const appliedJobs = useRef<Set<string>>(new Set());

  const trackClassPolicyJob = useCallback((classId: string, jobId: string) => {
    setClassPolicyJobs((prev) => (prev[classId] === jobId ? prev : { ...prev, [classId]: jobId }));
  }, []);

  const clearClassPolicyJob = useCallback((classId: string) => {
    setClassPolicyJobs((prev) => {
      if (!(classId in prev)) return prev;
      const next = { ...prev };
      delete next[classId];
      return next;
    });
  }, []);

  const applyClassPolicyResult = useCallback((classId: string, result: CpJobResult) => {
    const { created } = outcomeFromCpResult(result);
    // A CP upload/replace wipes the class's assessments; only the cards
    // created from the new policy exist afterwards.
    setAssessments((prev) => ({ ...prev, [classId]: created }));
    setClasses((prev) => {
      const next = { ...prev };
      for (const cId in next) {
        next[cId] = {
          ...next[cId],
          classes: next[cId].classes.map((c) =>
            c.id === classId ? { ...c, setup_status: "active" as const } : c
          ),
        };
      }
      return next;
    });
    // The class may have just become active, and its assessments changed
    void refreshCounts();
  }, [refreshCounts]);

  // Extraction runs in the background: the job is watched here, not on a
  // page, so the class becomes active and gets its assessment cards even if
  // the user has moved elsewhere in the app by the time it finishes.
  useEffect(() => {
    const stops = Object.entries(classPolicyJobs).map(([classId, jobId]) => {
      const applyWhenFinished = () => {
        const { job } = getJobSnapshot(jobId);
        if (!isJobFinished(job) || appliedJobs.current.has(jobId)) return;
        appliedJobs.current.add(jobId);
        const result = cpJobResult(job);
        if (result) applyClassPolicyResult(classId, result);
      };
      const stop = watchJob(jobId, applyWhenFinished);
      // It may have finished before anything here was watching
      queueMicrotask(applyWhenFinished);
      return stop;
    });
    return () => stops.forEach((stop) => stop());
  }, [classPolicyJobs, applyClassPolicyResult]);

  const refreshCourse = useCallback(async (courseId: string, classId?: string) => {
    try {
      const [courseRows, statsRow, classRows, assessmentRows] = await Promise.all([
        coursesApi.listCourses(),
        dashboardApi.getDashboardStats(),
        classesApi.listClassesForCourse(courseId, { includeDrafts: true }),
        classId ? assessmentsApi.listAssessmentsForClass(classId) : Promise.resolve(null),
      ]);
      const course = courseRows.find((c) => c.id === courseId);
      // Set together, so a page following a new slug sees course and class at once
      setCourses(courseRows.map(mapCourse));
      setStats(statsRow);
      if (course) {
        setClasses((prev) => ({
          ...prev,
          [courseId]: {
            course_code: course.code,
            course_name: course.name,
            course_slug: course.slug,
            total_classes: course.class_count,
            total_students: course.student_count,
            classes: classRows.map(mapClass),
          },
        }));
      }
      if (classId && assessmentRows) {
        setAssessments((prev) => ({ ...prev, [classId]: assessmentRows.map(mapAssessment) }));
      }
    } catch (err) {
      console.error(`Failed to refresh course ${courseId}:`, err);
    }
  }, []);

  const resetClassData = useCallback((classId: string) => {
    setAssessments((prev) => ({
      ...prev,
      [classId]: [],
    }));
  }, []);

  return (
    <DataContext.Provider
      value={{
        courses: sortedCourses,
        classes: sortedClasses,
        // A class's cards in the API's order (course policy order, then cards
        // added by hand; services/card_order.py, NEW-27) — never re-sorted here
        assessments,
        stats,
        loading,
        error,
        addCourse,
        updateCourse,
        deleteCourse,
        addClass,
        createDraftClass,
        classPolicyJobs,
        trackClassPolicyJob,
        clearClassPolicyJob,
        createAssessmentsFromPolicy,
        updateClass,
        deleteClass,
        addAssessment,
        updateAssessment,
        deleteAssessment,
        resetClassData,
        refreshCourse,
        reload,
        attainmentVersion,
        refreshAttainment,
      }}
    >
      {children}
    </DataContext.Provider>
  );
}
