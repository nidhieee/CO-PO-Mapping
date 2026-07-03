"use client";

import { useState, useEffect } from "react";
import { League_Spartan, Poppins } from "next/font/google";
import { Greeting } from "@/components/dashboard/Greeting";
import { StatsGrid } from "@/components/dashboard/StatsGrid";
import { SearchBar } from "@/components/dashboard/SearchBar";
import { CourseGrid } from "@/components/dashboard/CourseGrid";
import { EmptyState } from "@/components/dashboard/EmptyState";
import { CourseModal } from "@/components/dashboard/CourseModal";
import { Button } from "@/components/shared/Button";
import { PlusCircleIcon } from "@/components/icons";
import { useSearch } from "@/hooks/useSearch";
import dashboardData from "@/mock/dashboard.json";
import type { DashboardData, Course } from "@/types/dashboard";
import { cn } from "@/lib/utils";
import "./dashboard.css";

const leagueSpartan = League_Spartan({
  subsets: ["latin"],
  variable: "--font-league-spartan",
});

const poppins = Poppins({
  weight: ["400", "500", "600", "700"],
  subsets: ["latin"],
  variable: "--font-poppins",
});

const data = dashboardData as DashboardData;

export default function DashboardPage() {
  const [courses, setCourses] = useState<Course[]>(data.courses);
  const { query, setQuery, filteredCourses } = useSearch(courses);
  
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [editingCourse, setEditingCourse] = useState<Course | null>(null);
  const [courseToDelete, setCourseToDelete] = useState<Course | null>(null);

  useEffect(() => {
    const handleOpenAddModal = () => {
      setEditingCourse(null);
      setIsModalOpen(true);
    };
    
    window.addEventListener("openAddCourseModal", handleOpenAddModal);
    
    // Hide all scrollbars globally while on dashboard
    document.documentElement.style.scrollbarWidth = 'none';
    const style = document.createElement('style');
    style.id = 'hide-scrollbars-global';
    style.innerHTML = `
      ::-webkit-scrollbar { display: none !important; }
      * { scrollbar-width: none !important; -ms-overflow-style: none !important; }
    `;
    document.head.appendChild(style);

    return () => {
      window.removeEventListener("openAddCourseModal", handleOpenAddModal);
      document.documentElement.style.scrollbarWidth = '';
      const styleEl = document.getElementById('hide-scrollbars-global');
      if (styleEl) styleEl.remove();
    };
  }, []);

  const handleAddOrUpdateCourse = (courseData: { course_name: string; course_code: string }) => {
    if (editingCourse) {
      setCourses((prev) =>
        prev.map((c) =>
          c.course_slug === editingCourse.course_slug
            ? { ...c, course_name: courseData.course_name, course_code: courseData.course_code }
            : c
        )
      );
    } else {
      const newCourse: Course = {
        course_slug: courseData.course_name.toLowerCase().replace(/\s+/g, '-') + '-' + Date.now(),
        course_name: courseData.course_name,
        course_code: courseData.course_code,
        semester: "Current Semester",
        number_of_classes: 0,
        last_updated: new Date().toISOString().split('T')[0],
      };
      setCourses((prev) => [newCourse, ...prev]);
    }
  };

  const handleDeleteCourse = (courseSlug: string) => {
    setCourses((prev) => prev.filter((c) => c.course_slug !== courseSlug));
    setCourseToDelete(null);
  };

  return (
    <div className={cn(
      "min-h-[calc(100vh-64px)] bg-[#F3F4F6] hide-scrollbar font-body",
      leagueSpartan.variable,
      poppins.variable
    )}>
      <div className="mx-auto max-w-7xl px-2 pb-6 pt-2 sm:px-3 sm:pb-8 sm:pt-4 lg:px-4 lg:pb-10 lg:pt-5">
        {/* Greeting */}
        <section className="mb-8">
          <Greeting teacherName={data.teacher_profile.name} />
        </section>

        {/* Statistics */}
        <section className="mb-8">
          <StatsGrid stats={data.stats} />
        </section>

        {/* Course Header + Search */}
        <section className="mb-6 space-y-4">
          <h2 className="text-2xl font-normal text-foreground font-body">Your Courses</h2>
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between w-full">
            <SearchBar value={query} onChange={setQuery} className="flex-1 w-full" />
            <Button 
              variant="primary" 
              size="sm" 
              aria-label="Add a new course"
              onClick={() => {
                setEditingCourse(null);
                setIsModalOpen(true);
              }}
              className="transition-all duration-300 transform hover:-translate-y-0.5 hover:shadow-md bg-[#890000] text-white"
            >
              <PlusCircleIcon className="h-4 w-4" />
              Add Course
            </Button>
          </div>
        </section>

        {/* Course Grid or Empty State */}
        <section aria-label="Course list">
          {filteredCourses.length > 0 ? (
            <CourseGrid 
              courses={filteredCourses} 
              onEdit={(course) => {
                setEditingCourse(course);
                setIsModalOpen(true);
              }}
              onDelete={(course) => setCourseToDelete(course)}
            />
          ) : (
            <EmptyState query={query} />
          )}
        </section>
      </div>

      <CourseModal
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        onSubmit={handleAddOrUpdateCourse}
        initialData={editingCourse}
      />
      
      {/* Delete Confirmation Dialog */}
      {courseToDelete && (
        <div 
          className="fixed inset-0 z-[100] flex items-center justify-center bg-black/50 p-4 font-body animate-fade-in backdrop-blur-sm"
          onClick={() => setCourseToDelete(null)}
        >
          <div 
            className="w-full max-w-sm bg-white rounded-2xl shadow-xl animate-modal-in overflow-hidden border border-border/20 p-6"
            onClick={(e) => e.stopPropagation()}
          >
            <h3 className="text-xl font-bold font-heading text-foreground mb-3">Delete Course</h3>
            <p className="text-gray-600 mb-6">
              Are you sure you want to delete <span className="font-semibold text-foreground">{courseToDelete.course_name}</span>? This action cannot be undone.
            </p>
            <div className="flex justify-end gap-3">
              <button 
                onClick={() => setCourseToDelete(null)}
                className="px-4 py-2 rounded-lg font-medium text-gray-700 hover:bg-gray-100 transition-colors cursor-pointer"
              >
                Cancel
              </button>
              <button 
                onClick={() => handleDeleteCourse(courseToDelete.course_slug)}
                className="px-4 py-2 rounded-lg font-medium bg-[#890000] text-white hover:bg-[#700000] transition-colors cursor-pointer"
              >
                Delete Course
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
