"use client";

import { useState, useEffect } from "react";
import { Button } from "@/components/shared/Button";
import { Input } from "@/components/shared/Input";
import { ModalCloseButton } from "@/components/shared/ModalCloseButton";
import { Loader2 } from "lucide-react";
import { useData } from "@/components/providers/DataProvider";
import { ApiError } from "@/services/apiClient";
import type { Course } from "@/types/dashboard";

interface CourseModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSubmit: (data: { course_name: string; course_code: string }) => Promise<void>;
  initialData?: Course | null;
}

export function CourseModal({ isOpen, onClose, onSubmit, initialData }: CourseModalProps) {
  const { courses } = useData();
  const [courseName, setCourseName] = useState("");
  const [courseId, setCourseId] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (isOpen) {
      if (initialData) {
        setCourseName(initialData.course_name);
        setCourseId(initialData.course_code);
      } else {
        setCourseName("");
        setCourseId("");
      }
      setError("");
    }
  }, [isOpen, initialData]);

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!courseName.trim() || !courseId.trim()) {
      setError("Both Course Name and Course ID are required.");
      return;
    }

    const isDuplicate = courses.some(c => 
      c.course_name.trim().toLowerCase() === courseName.trim().toLowerCase() && 
      c.course_slug !== initialData?.course_slug
    );

    if (isDuplicate) {
      setError("A course with this name already exists.");
      return;
    }

    setSubmitting(true);
    try {
      await onSubmit({ course_name: courseName.trim(), course_code: courseId.trim() });
      setSubmitting(false);
      onClose();
    } catch (err) {
      setSubmitting(false);
      setError(err instanceof ApiError ? err.message : "Something went wrong. Please try again.");
    }
  };

  return (
    <div 
      className="fixed inset-0 z-[100] flex items-center justify-center bg-black/50 p-4 font-body animate-fade-in backdrop-blur-sm"
      onClick={onClose}
    >
      <div 
        className="w-full max-w-md bg-white rounded-2xl shadow-xl animate-modal-in overflow-hidden border border-border/20"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between px-6 py-4 border-b border-border/10 bg-secondary-bg">
          <h2 className="text-xl font-bold font-heading text-foreground">
            {initialData ? "Edit Course" : "Add New Course"}
          </h2>
          <ModalCloseButton onClick={onClose} />
        </div>
        
        <form onSubmit={handleSubmit} className="p-6">
          <div className="space-y-4">
            <div>
              <Input
                id="courseName"
                label="Course Name"
                required
                value={courseName}
                onChange={(e) => {
                  setCourseName(e.target.value);
                  if (error) setError("");
                }}
                placeholder="e.g. Introduction to Computer Science"
                className="w-full"
              />
            </div>
            <div>
              <Input
                id="courseId"
                label="Course ID"
                required
                value={courseId}
                onChange={(e) => setCourseId(e.target.value)}
                placeholder="e.g. CS101"
                className="w-full"
              />
            </div>
            
            {error && (
              <p className="text-sm text-primary font-medium">{error}</p>
            )}
          </div>
          
          <div className="mt-8 flex items-center justify-end gap-3">
            <Button type="button" variant="cancel" onClick={onClose} disabled={submitting}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" className="bg-[#890000] hover:bg-[#700000]" disabled={submitting}>
              {submitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin mr-2" />
                  {initialData ? "Saving Changes..." : "Adding..."}
                </>
              ) : (
                initialData ? "Save Changes" : "Create Course"
              )}
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}
