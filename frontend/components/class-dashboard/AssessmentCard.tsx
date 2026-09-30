import { Card } from "@/components/shared/Card";
import { CardContextMenu } from "@/components/shared/CardContextMenu";
import { InfoBadge } from "@/components/shared/InfoBadge";
import { Button } from "@/components/shared/Button";
import { Assessment } from "./AssessmentGrid";
import {
  FileText, 
  Users, 
  Target, 
  Edit2,
  Trash2
} from "lucide-react";
import Link from "next/link";
import { AssessmentTypeBadge } from "./AssessmentTypeBadge";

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
  // Uses the assessment's real id (not a name-derived slug) so the URL
  // stays stable across renames and never collides with another
  // assessment — see the plan's "Key architectural decision" note.
  const assessmentUrl = `/${courseSlug}/${classSlug}/${assessment.id}`;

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
            <div className="flex items-center">
              <AssessmentTypeBadge type={assessment.type || "Other"} />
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
            <span>{assessment.totalMarks} Marks</span>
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
      </Link>
    </Card>
  );
}
