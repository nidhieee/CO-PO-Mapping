"use client";

import React, { createContext, useContext, useState, useMemo, ReactNode } from "react";
import dashboardDataRaw from "@/mock/dashboard.json";
import classesDataRaw from "@/mock/classes.json";
import type { DashboardData, Course, DashboardStats, TeacherProfile } from "@/types/dashboard";
import type { CourseClassesData, ClassEntry } from "@/types/classes";
import type { Assessment } from "@/components/class-dashboard/AssessmentGrid";

const initialDashboard = dashboardDataRaw as DashboardData;
const initialClasses = classesDataRaw as Record<string, CourseClassesData>;

const initialMockAssessments: Assessment[] = [
  {
    id: "a1",
    name: "Mid Term Examination",
    type: "Mid-Term",
    totalMarks: 50,
    coAttainment: 85,
    studentCount: 64,
    lastUpdated: "2024-03-10",
  },
  {
    id: "a2",
    name: "Module 1 Quiz",
    type: "Quiz",
    totalMarks: 20,
    coAttainment: 92,
    studentCount: 64,
    lastUpdated: "2024-02-15",
  },
  {
    id: "a3",
    name: "Final Project",
    type: "Project",
    totalMarks: 100,
    coAttainment: 88,
    studentCount: 64,
    lastUpdated: "2024-04-20",
  },
  {
    id: "a4",
    name: "Research Paper Submission",
    type: "Research",
    totalMarks: 30,
    coAttainment: 75,
    studentCount: 64,
    lastUpdated: "2024-03-25",
  },
  {
    id: "a5",
    name: "Group Presentation",
    type: "Presentation",
    totalMarks: 40,
    coAttainment: 82,
    studentCount: 62,
    lastUpdated: "2024-03-30",
  },
  {
    id: "a6",
    name: "Weekly Tutorial",
    type: "Tutorial",
    totalMarks: 10,
    coAttainment: 95,
    studentCount: 64,
    lastUpdated: "2024-02-28",
  },
  {
    id: "a7",
    name: "Lab Practical Exam",
    type: "Practical",
    totalMarks: 50,
    coAttainment: 78,
    studentCount: 62,
    lastUpdated: "2024-04-05",
  },
  {
    id: "a8",
    name: "Class Participation Marks",
    type: "Class Participation",
    totalMarks: 10,
    coAttainment: 90,
    studentCount: 64,
    lastUpdated: "2024-04-30",
  }
];

// Pre-populate mock assessments into existing classes
const initialAssessmentsState: Record<string, Assessment[]> = {};
Object.values(initialClasses).forEach(course => {
  course.classes.forEach(cls => {
    initialAssessmentsState[cls.class_slug] = [...initialMockAssessments];
  });
});

export interface DataContextType {
  teacherProfile: TeacherProfile;
  courses: Course[];
  classes: Record<string, CourseClassesData>;
  assessments: Record<string, Assessment[]>;
  stats: DashboardStats;

  // Profile actions
  updateTeacherProfile: (profile: Partial<TeacherProfile>) => void;

  // Course actions
  addCourse: (course: Course) => void;
  updateCourse: (course: Course) => void;
  deleteCourse: (courseSlug: string) => void;

  // Class actions
  addClass: (courseSlug: string, cls: ClassEntry) => void;
  updateClass: (courseSlug: string, cls: ClassEntry) => void;
  deleteClass: (courseSlug: string, classSlug: string) => void;

  // Assessment actions
  addAssessment: (classSlug: string, assessment: Assessment) => void;
  updateAssessment: (classSlug: string, assessment: Assessment) => void;
  deleteAssessment: (classSlug: string, assessmentId: string) => void;
}

const DataContext = createContext<DataContextType | null>(null);

export function useData() {
  const context = useContext(DataContext);
  if (!context) {
    throw new Error("useData must be used within a DataProvider");
  }
  return context;
}

export function DataProvider({ children }: { children: ReactNode }) {
  const [teacherProfile, setTeacherProfile] = useState<TeacherProfile>(initialDashboard.teacher_profile);
  const [courses, setCourses] = useState<Course[]>(initialDashboard.courses);
  const [classes, setClasses] = useState<Record<string, CourseClassesData>>(initialClasses);
  const [assessments, setAssessments] = useState<Record<string, Assessment[]>>(initialAssessmentsState);

  const updateTeacherProfile = (profileUpdate: Partial<TeacherProfile>) => {
    setTeacherProfile(prev => ({ ...prev, ...profileUpdate }));
  };

  // Compute stats reactively
  const stats = useMemo(() => {
    let totalClasses = 0;
    Object.values(classes).forEach(c => totalClasses += c.classes.length);

    let totalAssessments = 0;
    Object.values(assessments).forEach(list => totalAssessments += list.length);

    return {
      total_courses: courses.length,
      total_classes: totalClasses,
      total_assessments: totalAssessments,
    };
  }, [courses, classes, assessments]);

  // Dynamically attach computed classes and student counts to courses, and sort alphabetically
  const enrichedCourses = useMemo(() => {
    const enriched = courses.map(course => {
      const courseClasses = classes[course.course_slug]?.classes || [];
      return {
        ...course,
        number_of_classes: courseClasses.length,
        student_count: courseClasses.reduce((sum, cls) => sum + cls.student_strength, 0)
      };
    });
    return enriched.sort((a, b) => a.course_name.localeCompare(b.course_name));
  }, [courses, classes]);

  // Sort classes alphabetically within each course
  const sortedClasses = useMemo(() => {
    const sorted: Record<string, CourseClassesData> = {};
    for (const courseSlug in classes) {
      sorted[courseSlug] = {
        ...classes[courseSlug],
        classes: [...classes[courseSlug].classes].sort((a, b) => 
          a.class_name.localeCompare(b.class_name)
        )
      };
    }
    return sorted;
  }, [classes]);

  // Sort assessments alphabetically within each class
  const sortedAssessments = useMemo(() => {
    const sorted: Record<string, Assessment[]> = {};
    for (const classSlug in assessments) {
      sorted[classSlug] = [...assessments[classSlug]].sort((a, b) => 
        a.name.localeCompare(b.name)
      );
    }
    return sorted;
  }, [assessments]);

  // Actions
  const addCourse = (course: Course) => {
    setCourses(prev => [course, ...prev]);
    setClasses(prev => ({
      ...prev,
      [course.course_slug]: {
        course_code: course.course_code,
        course_name: course.course_name,
        course_slug: course.course_slug,
        total_classes: 0,
        total_students: 0,
        classes: []
      }
    }));
  };

  const updateCourse = (course: Course) => {
    setCourses(prev => prev.map(c => c.course_slug === course.course_slug ? course : c));
  };

  const deleteCourse = (courseSlug: string) => {
    setCourses(prev => prev.filter(c => c.course_slug !== courseSlug));
    setClasses(prev => {
      const next = { ...prev };
      delete next[courseSlug];
      return next;
    });
  };

  const addClass = (courseSlug: string, cls: ClassEntry) => {
    setClasses(prev => {
      const courseData = prev[courseSlug];
      if (!courseData) return prev;
      return {
        ...prev,
        [courseSlug]: {
          ...courseData,
          classes: [cls, ...courseData.classes]
        }
      };
    });
    setAssessments(prev => ({
      ...prev,
      [cls.class_slug]: [] // initialize empty assessments for new class
    }));
  };

  const updateClass = (courseSlug: string, updatedCls: ClassEntry) => {
    setClasses(prev => {
      const courseData = prev[courseSlug];
      if (!courseData) return prev;
      return {
        ...prev,
        [courseSlug]: {
          ...courseData,
          classes: courseData.classes.map(c => c.class_slug === updatedCls.class_slug ? updatedCls : c)
        }
      };
    });
  };

  const deleteClass = (courseSlug: string, classSlug: string) => {
    setClasses(prev => {
      const courseData = prev[courseSlug];
      if (!courseData) return prev;
      return {
        ...prev,
        [courseSlug]: {
          ...courseData,
          classes: courseData.classes.filter(c => c.class_slug !== classSlug)
        }
      };
    });
    setAssessments(prev => {
      const next = { ...prev };
      delete next[classSlug];
      return next;
    });
  };

  const addAssessment = (classSlug: string, assessment: Assessment) => {
    setAssessments(prev => ({
      ...prev,
      [classSlug]: [assessment, ...(prev[classSlug] || [])]
    }));
  };

  const updateAssessment = (classSlug: string, updatedAssessment: Assessment) => {
    setAssessments(prev => ({
      ...prev,
      [classSlug]: (prev[classSlug] || []).map(a => a.id === updatedAssessment.id ? updatedAssessment : a)
    }));
  };

  const deleteAssessment = (classSlug: string, assessmentId: string) => {
    setAssessments(prev => ({
      ...prev,
      [classSlug]: (prev[classSlug] || []).filter(a => a.id !== assessmentId)
    }));
  };

  return (
    <DataContext.Provider value={{
      teacherProfile,
      courses: enrichedCourses,
      classes: sortedClasses,
      assessments: sortedAssessments,
      stats,
      updateTeacherProfile,
      addCourse,
      updateCourse,
      deleteCourse,
      addClass,
      updateClass,
      deleteClass,
      addAssessment,
      updateAssessment,
      deleteAssessment
    }}>
      {children}
    </DataContext.Provider>
  );
}
