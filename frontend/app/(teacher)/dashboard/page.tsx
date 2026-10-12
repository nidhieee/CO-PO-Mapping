"use client";

import { useState, useEffect } from "react";
import { League_Spartan, Poppins } from "next/font/google";
import { Breadcrumbs } from "@/components/shared/Breadcrumbs";
import { PageHeader } from "@/components/shared/PageHeader";
import { useGreeting } from "@/hooks/useGreeting";
import { StatsGrid } from "@/components/dashboard/StatsGrid";
import { SearchBar } from "@/components/dashboard/SearchBar";
import { CourseGrid } from "@/components/dashboard/CourseGrid";
import { EmptyState } from "@/components/dashboard/EmptyState";
import { CourseModal } from "@/components/dashboard/CourseModal";
import { DeleteConfirmationModal } from "@/components/shared/DeleteConfirmationModal";
import { Button } from "@/components/shared/Button";
import { Plus } from "lucide-react";
import { useSearch } from "@/hooks/useSearch";
import type { Course } from "@/types/dashboard";
import { useData, type CourseFormData } from "@/components/providers/DataProvider";
import { useAuth } from "@/components/providers/AuthProvider";
import { courseLabel } from "@/lib/displayName";
import { DashboardLoader } from "@/components/dashboard/DashboardLoader";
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

export default function DashboardPage() {
  const greeting = useGreeting();
  const { user } = useAuth();
  const { courses, stats, loading, error, addCourse, updateCourse, deleteCourse } = useData();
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
    
    return () => {
      window.removeEventListener("openAddCourseModal", handleOpenAddModal);
    };
  }, []);

  const handleAddOrUpdateCourse = async (courseData: CourseFormData) => {
    if (editingCourse) {
      await updateCourse(editingCourse.id, courseData);
    } else {
      await addCourse(courseData);
    }
  };

  const handleDeleteCourse = async (courseId: string) => {
    await deleteCourse(courseId);
    setCourseToDelete(null);
  };

  if (loading) {
    return <DashboardLoader />;
  }

  return (
    <div className={cn(
      "w-full font-body overflow-visible",
      leagueSpartan.variable,
      poppins.variable
    )}>
      <div className="w-full space-y-6 sm:space-y-8">
        {error && (
          <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {error}
          </div>
        )}
        {/* Header */}
        <section className="mb-5">
          <PageHeader 
            title={
              <span className="uppercase text-3xl sm:text-4xl font-heading font-semibold text-foreground">
                {greeting},{" "}
                <span className="text-2xl sm:text-3xl text-primary font-body font-light normal-case tracking-normal">
                  {user.full_name}
                </span>
              </span>
            }
            subtitle="Here's an overview of your academic activity."
            breadcrumbs={[{ label: "Dashboard" }]} 
          />
        </section>

        {/* Statistics */}
        <section className="mb-8">
          <StatsGrid stats={stats} />
        </section>

        {/* Course Header + Search */}
        <section className="mb-6 space-y-4">
          <h2 className="text-2xl font-normal text-foreground font-body">Your Courses</h2>
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between w-full">
            <SearchBar value={query} onChange={setQuery} className="flex-1 w-full" />
            <Button 
              variant="primary" 
              size="md" 
              aria-label="Add a new course"
              onClick={() => {
                setEditingCourse(null);
                setIsModalOpen(true);
              }}
              className="transition-all duration-300 transform hover:-translate-y-0.5 hover:shadow-md bg-primary hover:bg-primary/90 text-white whitespace-nowrap"
            >
              <Plus className="h-4 w-4" />
              <span className="hidden sm:inline">Add Course</span>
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
      
      <DeleteConfirmationModal
        isOpen={!!courseToDelete}
        onClose={() => setCourseToDelete(null)}
        onConfirm={() => {
          if (courseToDelete) {
            return handleDeleteCourse(courseToDelete.id);
          }
        }}
        kind="course"
        itemId={courseToDelete?.id || ""}
        itemName={courseToDelete ? courseLabel(courseToDelete).primary : ""}
      />
    </div>
  );
}
