"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { useData } from "@/components/providers/DataProvider";
import { ApiError } from "@/services/apiClient";
import * as coursesApi from "@/services/courses";
import * as classesApi from "@/services/classes";
import * as assessmentsApi from "@/services/assessments";
import { recordPath } from "@/lib/routes";

interface RouteSlugs {
  courseSlug: string;
  classSlug?: string;
  assessmentSlug?: string;
}

interface RouteOptions {
  /** A page below the record (e.g. "/course-policy"), kept when a rename is followed */
  subPath?: string;
}

/** Asks the backend whether the slugs in the URL exist (the by-slug lookups). */
async function existsOnServer({ courseSlug, classSlug, assessmentSlug }: RouteSlugs): Promise<boolean> {
  try {
    const course = await coursesApi.getCourseBySlug(courseSlug);
    if (!classSlug) return true;
    const cls = await classesApi.getClassBySlug(course.id, classSlug);
    if (!assessmentSlug) return true;
    await assessmentsApi.getAssessmentBySlug(cls.id, assessmentSlug);
    return true;
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) return false;
    throw err;
  }
}

/**
 * Resolves the slugs in the URL to the course / class / assessment records.
 * Pages use the returned records' ids for every API call; the slugs are only
 * for the address bar.
 *
 * - Found in the loaded data: returned straight away.
 * - Not found: the backend's by-slug lookups decide. If the record exists
 *   there the data is reloaded; otherwise `notFound` is set.
 * - Renamed while the page is open (its slug changed): the URL is replaced
 *   with the new slug (plus `subPath`, if the page is below the record).
 */
export function useRouteRecords(
  { courseSlug, classSlug, assessmentSlug }: RouteSlugs,
  { subPath = "" }: RouteOptions = {}
) {
  const router = useRouter();
  const { courses, classes, assessments, loading, reload } = useData();

  const course = courses.find((c) => c.course_slug === courseSlug);
  const classInfo =
    course && classSlug
      ? classes[course.id]?.classes.find((c) => c.class_slug === classSlug)
      : undefined;
  const classAssessments = classInfo ? assessments[classInfo.id] : undefined;
  const assessment = assessmentSlug
    ? classAssessments?.find((a) => a.slug === assessmentSlug)
    : undefined;

  const missing =
    !course || (Boolean(classSlug) && !classInfo) || (Boolean(assessmentSlug) && !assessment);
  const path = recordPath(courseSlug, classSlug, assessmentSlug);

  // What this page last showed, so a rename can be followed to its new slug
  const shown = useRef<{ path?: string; courseId?: string; classId?: string; assessmentId?: string }>({});
  const reloadedFor = useRef<string | null>(null);
  const [notFoundPath, setNotFoundPath] = useState<string | null>(null);

  useEffect(() => {
    if (missing || !course) return;
    shown.current = {
      path,
      courseId: course.id,
      classId: classInfo?.id,
      assessmentId: assessment?.id,
    };
  }, [missing, path, course, classInfo, assessment]);

  useEffect(() => {
    if (loading || !missing || notFoundPath === path) return;

    // 1. Renamed? This same URL resolved a moment ago, and the record is
    //    still loaded under the same id with a new slug.
    const { courseId, classId, assessmentId } = shown.current;
    const sameCourse =
      shown.current.path === path && courseId ? courses.find((c) => c.id === courseId) : undefined;
    if (sameCourse) {
      const sameClass = classId
        ? classes[sameCourse.id]?.classes.find((c) => c.id === classId)
        : undefined;
      const sameAssessment =
        sameClass && assessmentId
          ? assessments[sameClass.id]?.find((a) => a.id === assessmentId)
          : undefined;
      if ((!classSlug || sameClass) && (!assessmentSlug || sameAssessment)) {
        router.replace(
          recordPath(
            sameCourse.course_slug,
            classSlug ? sameClass?.class_slug : undefined,
            assessmentSlug ? sameAssessment?.slug : undefined
          ) + subPath
        );
        return;
      }
    }

    // 2. Otherwise the backend decides whether the URL points at anything.
    let ignore = false;
    existsOnServer({ courseSlug, classSlug, assessmentSlug })
      .then((exists) => {
        if (ignore) return;
        if (exists && reloadedFor.current !== path) {
          // The record exists but is not in the loaded data yet: load it
          reloadedFor.current = path;
          reload();
        } else {
          setNotFoundPath(path);
        }
      })
      .catch(() => {
        // Backend unreachable: the page's own error banner explains why
        if (!ignore) setNotFoundPath(path);
      });
    return () => {
      ignore = true;
    };
  }, [
    loading, missing, notFoundPath, path, courseSlug, classSlug, assessmentSlug,
    courses, classes, assessments, router, reload, subPath,
  ]);

  const notFound = !loading && missing && notFoundPath === path;

  return {
    course,
    classInfo,
    assessment,
    /** Every class of the course, drafts included. */
    courseData: course ? classes[course.id] : undefined,
    /** The class's assessments. */
    classAssessments: classAssessments ?? [],
    /** The URL points at nothing (confirmed by the backend). */
    notFound,
    /** Still loading, or still checking an unknown slug with the backend. */
    resolving: loading || (missing && !notFound),
  };
}
