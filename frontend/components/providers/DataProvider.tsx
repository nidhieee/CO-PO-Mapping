"use client";

import React, { createContext, useContext, useState, useMemo, useEffect, useCallback, ReactNode } from "react";
import type { Course, DashboardStats, TeacherProfile } from "@/types/dashboard";
import type { CourseClassesData, ClassEntry } from "@/types/classes";
import type { Assessment } from "@/components/class-dashboard/AssessmentGrid";

import * as coursesApi from "@/services/courses";
import * as classesApi from "@/services/classes";
import * as assessmentsApi from "@/services/assessments";
import { ApiError } from "@/services/apiClient";
import type { CourseRead } from "@/services/courses";
import type { ClassRead } from "@/services/classes";
import type { AssessmentRead } from "@/services/assessments";

// No teacher/user/auth backend exists yet (see docs/backend code needed.md,
// BE item on auth/profile) — this stays a local-only default rather than
// fetched data.
const DEFAULT_TEACHER_PROFILE: TeacherProfile = {
  name: "Teacher",
  id: "local-teacher",
};

function isoDatePart(iso: string | null | undefined): string {
  return iso ? iso.slice(0, 10) : "";
}

/** The backend has no slug concept (see the plan's "Key architectural
 * decision" note) — `course_slug`/`class_slug` are populated with the
 * canonical backend UUID so every existing component that routes/links on
 * them keeps working unchanged. */
function mapCourse(c: CourseRead): Course {
  return {
    id: c.id,
    course_code: c.code,
    course_name: c.name,
    course_slug: c.id,
    semester: "",
    number_of_classes: 0,
    last_updated: isoDatePart(c.updated_at),
  };
}

function mapClass(c: ClassRead): ClassEntry {
  return {
    id: c.id,
    course_id: c.course_id,
    class_name: c.class_name,
    class_slug: c.id,
    division: c.division || "",
    branch: c.branch || "",
    semester: c.semester ? Number(c.semester) || 0 : 0,
    student_strength: c.strength ?? 0,
    academic_year: c.academic_year,
    last_updated: isoDatePart(c.updated_at),
  };
}

/** coAttainment/studentCount stay 0 ("not yet generated") here by design —
 * see the plan's "Documented scope boundary: dashboard/grid-level
 * attainment data". Real numbers are fetched once the assessment's own
 * workspace is opened. */
function mapAssessment(a: AssessmentRead): Assessment {
  return {
    id: a.id,
    class_id: a.class_id,
    name: a.name,
    type: a.type || "Mid-Term",
    totalMarks: a.total_marks ?? 0,
    coAttainment: 0,
    studentCount: 0,
    lastUpdated: isoDatePart(a.updated_at),
    date: a.date,
    status: a.status,
  };
}

function errorMessage(err: unknown, fallback: string): string {
  return err instanceof ApiError ? err.message : fallback;
}

export interface DataContextType {
  teacherProfile: TeacherProfile;
  courses: Course[];
  classes: Record<string, CourseClassesData>;
  assessments: Record<string, Assessment[]>;
  stats: DashboardStats;
  loading: boolean;
  error: string | null;

  // Profile actions (local-only — no backend, see DEFAULT_TEACHER_PROFILE above)
  updateTeacherProfile: (profile: Partial<TeacherProfile>) => void;

  // Course actions
  addCourse: (data: { course_name: string; course_code: string }) => Promise<void>;
  updateCourse: (courseId: string, data: { course_name: string; course_code: string }) => Promise<void>;
  deleteCourse: (courseId: string) => Promise<void>;

  // Class actions
  addClass: (courseId: string, cls: ClassEntry, policyFile?: File | null) => Promise<ClassEntry>;
  updateClass: (courseId: string, cls: ClassEntry) => Promise<void>;
  deleteClass: (courseId: string, classId: string) => Promise<void>;

  // Assessment actions
  addAssessment: (classId: string, assessment: Assessment) => Promise<Assessment>;
  updateAssessment: (classId: string, assessment: Assessment) => Promise<void>;
  deleteAssessment: (classId: string, assessmentId: string) => Promise<void>;
}

const DataContext = createContext<DataContextType | null>(null);

export function useData() {
  const context = useContext(DataContext);
  if (!context) {
    throw new Error("useData must be used within a DataProvider");
  }
  return context;
}

export function DataProvider({ children }: { children: ReactNode }) {
  const [teacherProfile, setTeacherProfile] = useState<TeacherProfile>(DEFAULT_TEACHER_PROFILE);
  const [courses, setCourses] = useState<Course[]>([]);
  const [classes, setClasses] = useState<Record<string, CourseClassesData>>({});
  const [assessments, setAssessments] = useState<Record<string, Assessment[]>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Initial load: courses -> classes per course (parallel) -> assessments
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
        const courseRows = await coursesApi.listCourses();

        const perCourse = await Promise.all(
          courseRows.map(async (c) => {
            try {
              const classRows = await classesApi.listClassesForCourse(c.id);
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
            course_slug: course.id,
            total_classes: mappedClasses.length,
            total_students: mappedClasses.reduce((sum, cl) => sum + cl.student_strength, 0),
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
          setClasses(classesRecord);
          setAssessments(assessmentsRecord);
        }
      } catch (err) {
        if (!cancelled) {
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
  }, []);

  const updateTeacherProfile = (profileUpdate: Partial<TeacherProfile>) => {
    setTeacherProfile((prev) => ({ ...prev, ...profileUpdate }));
  };

  // Compute stats reactively
  const stats = useMemo<DashboardStats>(() => {
    let totalClasses = 0;
    Object.values(classes).forEach((c) => (totalClasses += c.classes.length));

    let totalAssessments = 0;
    Object.values(assessments).forEach((list) => (totalAssessments += list.length));

    return {
      total_courses: courses.length,
      total_classes: totalClasses,
      total_assessments: totalAssessments,
    };
  }, [courses, classes, assessments]);

  // Dynamically attach computed classes and student counts to courses, and sort alphabetically
  const enrichedCourses = useMemo(() => {
    const enriched = courses.map((course) => {
      const courseClasses = classes[course.course_slug]?.classes || [];
      return {
        ...course,
        number_of_classes: courseClasses.length,
        student_count: courseClasses.reduce((sum, cls) => sum + cls.student_strength, 0),
      };
    });
    return enriched.sort((a, b) => a.course_name.localeCompare(b.course_name));
  }, [courses, classes]);

  // Sort classes alphabetically within each course
  const sortedClasses = useMemo(() => {
    const sorted: Record<string, CourseClassesData> = {};
    for (const courseSlug in classes) {
      sorted[courseSlug] = {
        ...classes[courseSlug],
        classes: [...classes[courseSlug].classes].sort((a, b) =>
          a.class_name.localeCompare(b.class_name)
        ),
      };
    }
    return sorted;
  }, [classes]);

  // Sort assessments alphabetically within each class
  const sortedAssessments = useMemo(() => {
    const sorted: Record<string, Assessment[]> = {};
    for (const classSlug in assessments) {
      sorted[classSlug] = [...assessments[classSlug]].sort((a, b) =>
        a.name.localeCompare(b.name)
      );
    }
    return sorted;
  }, [assessments]);

  // ── Course actions ──────────────────────────────────────────────
  const addCourse = useCallback(async (data: { course_name: string; course_code: string }) => {
    const created = await coursesApi.createCourse({ code: data.course_code, name: data.course_name });
    const mapped = mapCourse(created);
    setCourses((prev) => [mapped, ...prev]);
    setClasses((prev) => ({
      ...prev,
      [mapped.id]: {
        course_code: mapped.course_code,
        course_name: mapped.course_name,
        course_slug: mapped.id,
        total_classes: 0,
        total_students: 0,
        classes: [],
      },
    }));
  }, []);

  const updateCourse = useCallback(async (courseId: string, data: { course_name: string; course_code: string }) => {
    const updated = await coursesApi.updateCourse(courseId, { code: data.course_code, name: data.course_name });
    const mapped = mapCourse(updated);
    setCourses((prev) => prev.map((c) => (c.course_slug === courseId ? { ...mapped, number_of_classes: c.number_of_classes } : c)));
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
      setCourses((prev) => prev.filter((c) => c.course_slug !== courseId));
      setClasses((prev) => {
        const next = { ...prev };
        delete next[courseId];
        return next;
      });
    } catch (err) {
      setError(errorMessage(err, "Failed to delete course."));
      throw err;
    }
  }, []);

  // ── Class actions ────────────────────────────────────────────────
  const addClass = useCallback(async (courseId: string, cls: ClassEntry, policyFile?: File | null) => {
    const created = await classesApi.createClass(courseId, {
      academic_year: cls.academic_year,
      class_name: cls.class_name,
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
          total_classes: courseData.classes.length + 1,
          total_students: courseData.total_students + mapped.student_strength,
        },
      };
    });
    setAssessments((prev) => ({ ...prev, [mapped.id]: [] }));
    return mapped;
  }, []);

  const updateClass = useCallback(async (courseId: string, cls: ClassEntry) => {
    const updated = await classesApi.updateClass(cls.id, {
      class_name: cls.class_name,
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
  }, []);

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
  }, []);

  // ── Assessment actions ──────────────────────────────────────────
  const addAssessment = useCallback(async (classId: string, assessment: Assessment) => {
    const created = await assessmentsApi.createAssessment(classId, {
      name: assessment.name,
      type: assessment.type,
      totalMarks: assessment.totalMarks,
      date: assessment.date || null,
    });
    const mapped = mapAssessment(created);
    setAssessments((prev) => ({
      ...prev,
      [classId]: [mapped, ...(prev[classId] || [])],
    }));
    return mapped;
  }, []);

  const updateAssessment = useCallback(async (classId: string, assessment: Assessment) => {
    const updated = await assessmentsApi.updateAssessment(assessment.id, {
      name: assessment.name,
      type: assessment.type,
      totalMarks: assessment.totalMarks,
      date: assessment.date || null,
    });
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
  }, []);

  return (
    <DataContext.Provider
      value={{
        teacherProfile,
        courses: enrichedCourses,
        classes: sortedClasses,
        assessments: sortedAssessments,
        stats,
        loading,
        error,
        updateTeacherProfile,
        addCourse,
        updateCourse,
        deleteCourse,
        addClass,
        updateClass,
        deleteClass,
        addAssessment,
        updateAssessment,
        deleteAssessment,
      }}
    >
      {children}
    </DataContext.Provider>
  );
}
