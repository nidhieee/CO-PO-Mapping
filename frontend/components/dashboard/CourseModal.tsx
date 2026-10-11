"use client";

import { useState } from "react";
import { Button } from "@/components/shared/Button";
import { Input } from "@/components/shared/Input";
import { ModalCloseButton } from "@/components/shared/ModalCloseButton";
import { Loader2 } from "lucide-react";
import { DisplayNameChoice } from "@/components/shared/DisplayNameChoice";
import { useData, type CourseFormData } from "@/components/providers/DataProvider";
import { ABBREVIATION_MAX_LENGTH, type DisplayNameChoice as DisplayChoice } from "@/lib/displayName";
import { ApiError } from "@/services/apiClient";
import type { Course } from "@/types/dashboard";

interface CourseModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSubmit: (data: CourseFormData) => Promise<void>;
  initialData?: Course | null;
}

export function CourseModal({ isOpen, onClose, onSubmit, initialData }: CourseModalProps) {
  if (!isOpen) return null;

  return (
    <CourseModalContent
      key={initialData?.id ?? "new"}
      onClose={onClose}
      onSubmit={onSubmit}
      initialData={initialData}
    />
  );
}

function CourseModalContent({
  onClose,
  onSubmit,
  initialData,
}: Omit<CourseModalProps, "isOpen">) {
  const { courses } = useData();
  const [courseName, setCourseName] = useState(initialData?.course_name ?? "");
  const [abbreviation, setAbbreviation] = useState(initialData?.abbreviation ?? "");
  const [displayName, setDisplayName] = useState<DisplayChoice>(initialData?.display_name ?? "full");
  const [courseId, setCourseId] = useState(initialData?.course_code ?? "");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!courseName.trim() || !abbreviation.trim() || !courseId.trim()) {
      setError("Full name, Abbreviation and Course ID are required.");
      return;
    }

    const isDuplicate = courses.some(c => 
      c.course_name.trim().toLowerCase() === courseName.trim().toLowerCase() && 
      c.id !== initialData?.id
    );

    if (isDuplicate) {
      setError("A course with this name already exists.");
      return;
    }

    setSubmitting(true);
    try {
      await onSubmit({
        course_name: courseName.trim(),
        course_code: courseId.trim(),
        abbreviation: abbreviation.trim(),
        display_name: displayName,
      });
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
        className="w-full max-w-md max-h-[90vh] overflow-y-auto custom-scrollbar bg-white rounded-2xl shadow-xl animate-modal-in border border-border/20"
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
                label="Full name"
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
                id="courseAbbreviation"
                label="Abbreviation"
                required
                maxLength={ABBREVIATION_MAX_LENGTH}
                value={abbreviation}
                onChange={(e) => {
                  setAbbreviation(e.target.value);
                  if (error) setError("");
                }}
                placeholder="e.g. ICS"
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
            <DisplayNameChoice name="course-display-name" value={displayName} onChange={setDisplayName} />
            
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
