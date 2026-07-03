"use client";

import { useState, useMemo, useCallback } from "react";
import type { ClassEntry, SortOption } from "@/types/classes";

export function useClassFilters(classes: ClassEntry[]) {
  const [query, setQuery] = useState("");
  const [sortBy, setSortBy] = useState<SortOption>("updated-desc");

  const filteredAndSorted = useMemo(() => {
    const trimmed = query.trim().toLowerCase();

    let result = classes;

    // Filter
    if (trimmed) {
      result = result.filter(
        (cls) =>
          cls.class_name.toLowerCase().includes(trimmed) ||
          cls.division.toLowerCase().includes(trimmed) ||
          cls.branch.toLowerCase().includes(trimmed) ||
          cls.academic_year.includes(trimmed)
      );
    }

    // Sort
    result = [...result].sort((a, b) => {
      switch (sortBy) {
        case "name-asc":
          return a.class_name.localeCompare(b.class_name);
        case "name-desc":
          return b.class_name.localeCompare(a.class_name);
        case "strength-asc":
          return a.student_strength - b.student_strength;
        case "strength-desc":
          return b.student_strength - a.student_strength;
        case "updated-asc":
          return new Date(a.last_updated).getTime() - new Date(b.last_updated).getTime();
        case "updated-desc":
        default:
          return new Date(b.last_updated).getTime() - new Date(a.last_updated).getTime();
      }
    });

    return result;
  }, [classes, query, sortBy]);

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
    setSortBy("updated-desc");
  }, []);

  return {
    query,
    setQuery,
    sortBy,
    setSortBy,
    filteredAndSorted,
    groupedByYear,
    resetFilters,
    totalFiltered: filteredAndSorted.length,
  };
}
