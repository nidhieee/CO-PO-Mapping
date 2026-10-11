"use client";

import { useState } from "react";
import { Button } from "@/components/shared/Button";
import { Input } from "@/components/shared/Input";
import { Modal, ModalError } from "@/components/shared/Modal";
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

  const isEdit = Boolean(initialData);

  return (
    <Modal
      isOpen
      onClose={onClose}
      title={isEdit ? "Edit Course" : "Add Course"}
      subtitle={isEdit ? "Update the course details" : "Enter the course details"}
      size="md"
      onSubmit={handleSubmit}
      disableClose={submitting}
      footer={
        <>
          <Button type="button" variant="outline" onClick={onClose} disabled={submitting}>
            Cancel
          </Button>
          <Button type="submit" variant="primary" disabled={submitting}>
            {submitting ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                {isEdit ? "Saving..." : "Adding..."}
              </>
            ) : isEdit ? (
              "Save Changes"
            ) : (
              "Add Course"
            )}
          </Button>
        </>
      }
    >
      {error && <ModalError>{error}</ModalError>}

      <Input
        id="course-name"
        label="Full name"
        required
        value={courseName}
        onChange={(e) => {
          setCourseName(e.target.value);
          if (error) setError("");
        }}
        placeholder="e.g. Introduction to Computer Science"
      />

      <Input
        id="course-abbreviation"
        label="Abbreviation"
        required
        maxLength={ABBREVIATION_MAX_LENGTH}
        value={abbreviation}
        onChange={(e) => {
          setAbbreviation(e.target.value);
          if (error) setError("");
        }}
        placeholder="e.g. ICS"
      />

      <Input
        id="course-code"
        label="Course ID"
        required
        value={courseId}
        onChange={(e) => {
          setCourseId(e.target.value);
          if (error) setError("");
        }}
        placeholder="e.g. CS101"
      />

      <DisplayNameChoice name="course-display-name" value={displayName} onChange={setDisplayName} />
    </Modal>
  );
}
