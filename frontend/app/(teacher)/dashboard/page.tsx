"use client";

import { Greeting } from "@/components/dashboard/Greeting";
import { StatsGrid } from "@/components/dashboard/StatsGrid";
import { SearchBar } from "@/components/dashboard/SearchBar";
import { CourseGrid } from "@/components/dashboard/CourseGrid";
import { EmptyState } from "@/components/dashboard/EmptyState";
import { useSearch } from "@/hooks/useSearch";
import dashboardData from "@/mock/dashboard.json";
import type { DashboardData } from "@/types/dashboard";

const data = dashboardData as DashboardData;

export default function DashboardPage() {
  const { query, setQuery, filteredCourses } = useSearch(data.courses);

  return (
    <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 sm:py-8 lg:px-8 lg:py-10">
      {/* Greeting */}
      <section className="mb-8">
        <Greeting teacherName={data.teacher_profile.name} />
      </section>

      {/* Statistics */}
      <section className="mb-8">
        <StatsGrid stats={data.stats} />
      </section>

      {/* Course Header + Search */}
      <section className="mb-6">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <h2 className="text-xl font-bold text-foreground">Your Courses</h2>
          <SearchBar value={query} onChange={setQuery} />
        </div>
      </section>

      {/* Course Grid or Empty State */}
      <section aria-label="Course list">
        {filteredCourses.length > 0 ? (
          <CourseGrid courses={filteredCourses} />
        ) : (
          <EmptyState query={query} />
        )}
      </section>
    </div>
  );
}
