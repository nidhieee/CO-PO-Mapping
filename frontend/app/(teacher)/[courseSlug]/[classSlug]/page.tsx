"use client";

import { use, useState, useEffect } from "react";
import { Header } from "@/components/class-dashboard/Header";
import { BackButton } from "@/components/class-dashboard/BackButton";
import { ClassInfo } from "@/components/class-dashboard/ClassInfo";
import { StatsGrid } from "@/components/class-dashboard/StatsGrid";
import { ChartsSection } from "@/components/class-dashboard/ChartsSection";
import { AssessmentGrid, Assessment } from "@/components/class-dashboard/AssessmentGrid";
import { Loader } from "@/components/class-dashboard/Loader";

// Realistic mock data
const mockClassInfo = {
  className: "Computer Networks",
  division: "Division A",
  semester: "Semester 6",
  academicYear: "2023-2024",
};

const mockStats = {
  coAttainment: 82.5,
  poAttainment: 78.4,
  assessmentsCompleted: 12,
  totalStudents: 64,
};

const mockAssessments: Assessment[] = [
  {
    id: "a1",
    name: "Mid Term Examination",
    type: "Mid Semester",
    totalMarks: 50,
    coAttainment: 85,
    questionCount: 10,
    studentCount: 64,
    lastUpdated: "2024-03-10",
  },
  {
    id: "a2",
    name: "Internal Assessment 1",
    type: "Internal Assessment",
    totalMarks: 20,
    coAttainment: 92,
    questionCount: 4,
    studentCount: 64,
    lastUpdated: "2024-02-15",
  },
  {
    id: "a3",
    name: "Lab Evaluation 1",
    type: "Lab Evaluation",
    totalMarks: 30,
    coAttainment: 78,
    questionCount: 6,
    studentCount: 62,
    lastUpdated: "2024-03-01",
  },
  {
    id: "a4",
    name: "Final Project Presentation",
    type: "Other",
    totalMarks: 100,
    coAttainment: 88,
    questionCount: 1,
    studentCount: 64,
    lastUpdated: "2024-04-20",
  }
];

export default function ClassDashboardPage({
  params,
}: {
  params: Promise<{ courseSlug: string; classSlug: string }>;
}) {
  const resolvedParams = use(params);
  const [loading, setLoading] = useState(true);

  // Simulate network loading
  useEffect(() => {
    const timer = setTimeout(() => {
      setLoading(false);
    }, 800); // 800ms loading simulation
    return () => clearTimeout(timer);
  }, []);

  if (loading) {
    return (
      <div className="max-w-7xl mx-auto p-4 sm:p-6 lg:p-8 space-y-8">
        <Loader />
      </div>
    );
  }

  return (
    <div className="max-w-7xl mx-auto p-4 sm:p-6 lg:p-8 space-y-8 animate-in fade-in duration-500">
      <div className="space-y-4">
        <BackButton fallbackHref={`/${resolvedParams.courseSlug}`} />
        <Header
          title={`${mockClassInfo.className} Dashboard`}
          description="View overall class performance, analytics, and manage assessments."
        />
      </div>

      <ClassInfo {...mockClassInfo} />

      <StatsGrid {...mockStats} />

      <ChartsSection />

      <AssessmentGrid 
        assessments={mockAssessments} 
        courseSlug={resolvedParams.courseSlug}
        classSlug={resolvedParams.classSlug}
      />
    </div>
  );
}
