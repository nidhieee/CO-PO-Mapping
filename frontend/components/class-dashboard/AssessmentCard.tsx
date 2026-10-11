import { Card } from "@/components/shared/Card";
import { CardContextMenu } from "@/components/shared/CardContextMenu";
import { Assessment } from "./AssessmentGrid";
import {
  FileText, 
  Users, 
  Target, 
  Edit2,
  Trash2,
  FileCheck
} from "lucide-react";
import Link from "next/link";
import { AssessmentTypeBadge } from "./AssessmentTypeBadge";
import { assessmentPath } from "@/lib/routes";

interface AssessmentCardProps {
  assessment: Assessment;
  onEdit: (assessment: Assessment) => void;
  onDelete: (assessment: Assessment) => void;
  courseSlug: string;
  classSlug: string;
}

export function AssessmentCard({ 
  assessment, 
  onEdit, 
  onDelete,
  courseSlug,
  classSlug 
}: AssessmentCardProps) {
  // Readable URL built from slugs; the workspace resolves it back to the record
  const assessmentUrl = assessmentPath(courseSlug, classSlug, assessment.slug);

  return (
    <Card 
      className="group relative h-full flex flex-col transition-all duration-300 shadow-md hover:-translate-y-1 hover:border-[#890000]/60 hover:shadow-xl border border-transparent bg-white"
    >
      <Link href={assessmentUrl} className="flex flex-col flex-1 p-5 sm:p-6 focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-primary rounded-xl">
        <div className="flex items-start justify-between gap-2">
          <div className="flex flex-col gap-1.5">
            <h4 className="text-lg font-bold text-gray-800 line-clamp-1 group-hover:text-[#890000] transition-colors duration-300 font-heading">
              {assessment.name}
            </h4>
            <div className="flex flex-wrap items-center gap-1.5">
              <AssessmentTypeBadge type={assessment.type || "Other"} />
              {assessment.source === "course_policy" && (
                <span
                  className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold border uppercase tracking-wide bg-secondary-bg text-[#1e293b] border-border/40"
                  title={assessment.sourceNote || "Created from the course policy's assessment scheme"}
                >
                  <FileCheck className="h-3 w-3" />
                  From course policy
                </span>
              )}
            </div>
          </div>

          <CardContextMenu>
            <button
              onClick={(e) => {
                e.preventDefault();
                e.stopPropagation();
                onEdit(assessment);
              }}
              className="w-full flex items-center gap-2 px-3 py-2 text-sm text-gray-700 hover:bg-gray-100 hover:text-foreground transition-colors cursor-pointer text-left"
            >
              <Edit2 className="h-4 w-4" /> Edit
            </button>
            <button
              onClick={(e) => {
                e.preventDefault();
                e.stopPropagation();
                onDelete(assessment);
              }}
              className="w-full flex items-center gap-2 px-3 py-2 text-sm text-[#890000] hover:bg-[#890000]/10 transition-colors cursor-pointer text-left"
            >
              <Trash2 className="h-4 w-4" /> Delete
            </button>
          </CardContextMenu>
        </div>

        <div className="grid grid-cols-2 gap-y-3 gap-x-4 mt-6">
          <div className="flex items-center text-sm text-muted-foreground">
            <FileText className="mr-2 h-4 w-4 shrink-0 text-[#1e293b]" />
            <span>
              {assessment.totalMarks} Marks
              {assessment.scaledMarks != null && ` (scaled to ${assessment.scaledMarks})`}
            </span>
          </div>
          <div className="flex items-center text-sm text-muted-foreground">
            <Target className="mr-2 h-4 w-4 shrink-0 text-green-600" />
            <span className="text-green-700 font-medium">CO: {assessment.coAttainment}%</span>
          </div>
          <div className="flex items-center text-sm text-muted-foreground">
            <Users className="mr-2 h-4 w-4 shrink-0 text-[#1e293b]" />
            <span>{assessment.studentCount} Students</span>
          </div>
        </div>

        {assessment.source === "course_policy" && assessment.sourceNote && (
          <p className="mt-4 text-xs text-muted-foreground line-clamp-2">{assessment.sourceNote}</p>
        )}
      </Link>
    </Card>
  );
}
