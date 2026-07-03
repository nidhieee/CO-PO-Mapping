"use client";

import { useState, useEffect } from "react";
import { Button } from "@/components/shared/Button";
import { Input } from "@/components/shared/Input";
import { XIcon } from "@/components/icons";

interface CourseModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSubmit: (data: { course_name: string; course_code: string }) => void;
  initialData?: { course_name: string; course_code: string } | null;
}

export function CourseModal({ isOpen, onClose, onSubmit, initialData }: CourseModalProps) {
  const [courseName, setCourseName] = useState("");
  const [courseId, setCourseId] = useState("");
  const [error, setError] = useState("");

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

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!courseName.trim() || !courseId.trim()) {
      setError("Both Course Name and Course ID are required.");
      return;
    }
    onSubmit({ course_name: courseName, course_code: courseId });
    onClose();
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
          <button
            onClick={onClose}
            className="text-border hover:text-foreground transition-colors p-1 rounded-md hover:bg-black/5 focus-visible:outline-2 focus-visible:outline-primary"
            aria-label="Close modal"
          >
            <XIcon className="w-5 h-5" />
          </button>
        </div>
        
        <form onSubmit={handleSubmit} className="p-6">
          <div className="space-y-4">
            <div>
              <label htmlFor="courseName" className="block text-sm font-medium text-foreground mb-1.5">
                Course Name <span className="text-primary">*</span>
              </label>
              <Input
                id="courseName"
                value={courseName}
                onChange={(e) => setCourseName(e.target.value)}
                placeholder="e.g. Introduction to Computer Science"
                className="w-full"
              />
            </div>
            <div>
              <label htmlFor="courseId" className="block text-sm font-medium text-foreground mb-1.5">
                Course ID <span className="text-primary">*</span>
              </label>
              <Input
                id="courseId"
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
            <Button type="button" variant="ghost" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" className="bg-[#890000] hover:bg-[#700000]">
              {initialData ? "Save Changes" : "Create Course"}
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}
