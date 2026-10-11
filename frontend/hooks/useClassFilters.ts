"use client";

import { useState, useMemo, useCallback } from "react";
import type { ClassEntry, SortOption } from "@/types/classes";

export function useClassFilters(classes: ClassEntry[]) {
  const [query, setQuery] = useState("");
  const [yearFilter, setYearFilter] = useState("All Years");
  const [streamFilter, setStreamFilter] = useState("All Streams");

  const filteredAndSorted = useMemo(() => {
    const trimmed = query.trim().toLowerCase();

    let result = classes;

    // Filter
    if (trimmed) {
      result = result.filter(
        (cls) =>
          cls.class_name.toLowerCase().includes(trimmed) ||
          cls.abbreviation.toLowerCase().includes(trimmed) ||
          cls.division.toLowerCase().includes(trimmed) ||
          cls.branch.toLowerCase().includes(trimmed) ||
          cls.academic_year.includes(trimmed)
      );
    }

    if (yearFilter && yearFilter !== "All Years") {
      result = result.filter((cls) => cls.academic_year === yearFilter);
    }

    if (streamFilter && streamFilter !== "All Streams") {
      result = result.filter((cls) => cls.branch === streamFilter);
    }

    return result;
  }, [classes, query, yearFilter, streamFilter]);

  // Group by academic year (chronologically descending)
  const groupedByYear = useMemo(() => {
    const groups: Record<string, ClassEntry[]> = {};
    for (const cls of filteredAndSorted) {
      if (!groups[cls.academic_year]) {
        groups[cls.academic_year] = [];
      }
      groups[cls.academic_year].push(cls);
    }

    // Sort year keys descending (e.g. "2024-25" before "2023-24")
    const sortedKeys = Object.keys(groups).sort((a, b) => b.localeCompare(a));
    return sortedKeys.map((year) => ({ year, classes: groups[year] }));
  }, [filteredAndSorted]);

  const resetFilters = useCallback(() => {
    setQuery("");
    setYearFilter("All Years");
    setStreamFilter("All Streams");
  }, []);

  const currentAcademicYear = useMemo(() => {
    if (classes.length === 0) return "";
    const years = classes.map((c) => c.academic_year);
    return years.sort((a, b) => b.localeCompare(a))[0];
  }, [classes]);

  return {
    query,
    setQuery,
    yearFilter,
    setYearFilter,
    streamFilter,
    setStreamFilter,
    filteredAndSorted,
    groupedByYear,
    resetFilters,
    totalFiltered: filteredAndSorted.length,
    currentAcademicYear,
  };
}
