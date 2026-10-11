"use client";

import { useState, useMemo } from "react";
import type { Course } from "@/types/dashboard";

export function useSearch(courses: Course[]) {
  const [query, setQuery] = useState("");

  const filteredCourses = useMemo(() => {
    const trimmed = query.trim().toLowerCase();
    if (!trimmed) return courses;

    return courses.filter(
      (course) =>
        course.course_name.toLowerCase().includes(trimmed) ||
        course.abbreviation.toLowerCase().includes(trimmed) ||
        course.course_code.toLowerCase().includes(trimmed) ||
        course.semester.toLowerCase().includes(trimmed)
    );
  }, [query, courses]);

  return {
    query,
    setQuery,
    filteredCourses,
  };
}
