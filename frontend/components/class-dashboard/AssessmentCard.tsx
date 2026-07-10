import { Card } from "@/components/shared/Card";
import { Button } from "@/components/shared/Button";
import { Assessment } from "./AssessmentGrid";
import { 
  FileText, 
  Calendar, 
  Clock, 
  Users, 
  Target, 
  MoreVertical,
  Edit2,
  Trash2
} from "lucide-react";
import { useState } from "react";
import Link from "next/link";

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
  const [showMenu, setShowMenu] = useState(false);

  const assessmentUrl = `/${courseSlug}/${classSlug}/assessment/${assessment.id}`;

  return (
    <Card className="relative group hover:border-primary/50 transition-colors" hoverable>
      <div className="absolute right-4 top-4 z-10">
        <button
          onClick={(e) => {
            e.preventDefault();
            e.stopPropagation();
            setShowMenu(!showMenu);
          }}
          className="p-1 rounded-md hover:bg-secondary-bg text-muted-foreground hover:text-foreground transition-colors"
        >
          <MoreVertical className="h-5 w-5" />
        </button>

        {showMenu && (
          <div className="absolute right-0 mt-2 w-48 rounded-md shadow-lg bg-white ring-1 ring-black ring-opacity-5 z-20">
            <div className="py-1">
              <button
                onClick={(e) => {
                  e.preventDefault();
                  e.stopPropagation();
                  setShowMenu(false);
                  onEdit(assessment);
                }}
                className="w-full text-left px-4 py-2 text-sm text-foreground hover:bg-secondary-bg flex items-center"
              >
                <Edit2 className="mr-2 h-4 w-4" /> Edit Assessment
              </button>
              <button
                onClick={(e) => {
                  e.preventDefault();
                  e.stopPropagation();
                  setShowMenu(false);
                  onDelete(assessment);
                }}
                className="w-full text-left px-4 py-2 text-sm text-red-600 hover:bg-red-50 flex items-center"
              >
                <Trash2 className="mr-2 h-4 w-4" /> Delete Assessment
              </button>
            </div>
          </div>
        )}
      </div>

      <Link href={assessmentUrl} className="block p-6">
        <div className="flex items-start justify-between mb-4 pr-8">
          <div>
            <h4 className="text-lg font-semibold text-foreground mb-1 line-clamp-1">
              {assessment.name}
            </h4>
            <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-primary/10 text-primary">
              {assessment.type}
            </span>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-y-3 gap-x-4 mb-4">
          <div className="flex items-center text-sm text-muted-foreground">
            <FileText className="mr-2 h-4 w-4 shrink-0" />
            <span>{assessment.totalMarks} Marks</span>
          </div>
          <div className="flex items-center text-sm text-muted-foreground">
            <Target className="mr-2 h-4 w-4 shrink-0 text-green-600" />
            <span className="text-green-700 font-medium">CO: {assessment.coAttainment}%</span>
          </div>
          <div className="flex items-center text-sm text-muted-foreground">
            <Clock className="mr-2 h-4 w-4 shrink-0" />
            <span>{assessment.questionCount} Qs</span>
          </div>
          <div className="flex items-center text-sm text-muted-foreground">
            <Users className="mr-2 h-4 w-4 shrink-0" />
            <span>{assessment.studentCount} Students</span>
          </div>
        </div>

        <div className="pt-4 border-t border-border/40 mt-4">
          <div className="flex items-center text-xs text-muted-foreground">
            <Calendar className="mr-1.5 h-3.5 w-3.5" />
            Last updated: {assessment.lastUpdated}
          </div>
        </div>
      </Link>
    </Card>
  );
}
