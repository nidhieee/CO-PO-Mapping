import { useState } from "react";
import { Button } from "@/components/shared/Button";
import { Plus } from "lucide-react";
import { AssessmentCard } from "./AssessmentCard";
import { AddAssessmentModal } from "./AddAssessmentModal";
import { EditAssessmentModal } from "./EditAssessmentModal";
import { DeleteAssessmentModal } from "./DeleteAssessmentModal";

export interface Assessment {
  /** Backend UUID (also used as the assessment's URL segment — see the
   * [assessmentSlug] page's lookup). */
  id: string;
  class_id: string;
  name: string;
  type: string;
  totalMarks: number;
  /** No single backend field for this — see services/attainment.ts's
   * overallAttainmentPercentage() (documented assumption: simple average
   * of the latest calculation's per-CO attainment percentages). Stays 0
   * ("not yet generated") on the grid until the assessment's workspace has
   * actually run a calculation — see docs/backend code needed.md. */
  coAttainment: number;
  questionCount?: number;
  studentCount: number;
  lastUpdated?: string;
  /** ISO date (YYYY-MM-DD), from the backend's Assessment.date. */
  date?: string | null;
  /** Backend Assessment.status (e.g. "CREATED"). */
  status?: string;
}

interface AssessmentGridProps {
  assessments: Assessment[];
  courseSlug: string;
  classSlug: string;
  onAdd: (assessment: Assessment) => Promise<void>;
  onEdit: (assessment: Assessment) => Promise<void>;
  onDelete: (assessmentId: string) => Promise<void>;
}

export function AssessmentGrid({ assessments, courseSlug, classSlug, onAdd, onEdit, onDelete }: AssessmentGridProps) {
  const [isAddModalOpen, setIsAddModalOpen] = useState(false);
  const [isEditModalOpen, setIsEditModalOpen] = useState(false);
  const [isDeleteModalOpen, setIsDeleteModalOpen] = useState(false);
  
  const [selectedAssessment, setSelectedAssessment] = useState<Assessment | null>(null);

  const handleEdit = (assessment: Assessment) => {
    setSelectedAssessment(assessment);
    setIsEditModalOpen(true);
  };

  const handleDelete = (assessment: Assessment) => {
    setSelectedAssessment(assessment);
    setIsDeleteModalOpen(true);
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h2 className="text-xl font-bold text-foreground">Assessments</h2>
        <Button onClick={() => setIsAddModalOpen(true)} className="bg-[#890000] hover:bg-[#890000]/90">
          <Plus className="mr-2 h-4 w-4" /> Add Assessment
        </Button>
      </div>

      {assessments.length === 0 ? (
        <div className="text-center py-12 bg-white rounded-xl border border-border/40">
          <p className="text-muted-foreground">No assessments found. Create one to get started.</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-6">
          {assessments.map((assessment) => (
            <AssessmentCard 
              key={assessment.id} 
              assessment={assessment} 
              onEdit={handleEdit}
              onDelete={handleDelete}
              courseSlug={courseSlug}
              classSlug={classSlug}
            />
          ))}
        </div>
      )}

      <AddAssessmentModal 
        isOpen={isAddModalOpen} 
        onClose={() => setIsAddModalOpen(false)} 
        onAdd={onAdd}
        assessments={assessments}
      />
      
      <EditAssessmentModal 
        isOpen={isEditModalOpen} 
        onClose={() => {
          setIsEditModalOpen(false);
          setSelectedAssessment(null);
        }} 
        assessment={selectedAssessment}
        onEdit={onEdit}
        assessments={assessments}
      />
      
      <DeleteAssessmentModal
        isOpen={isDeleteModalOpen}
        onClose={() => {
          setIsDeleteModalOpen(false);
          setSelectedAssessment(null);
        }}
        assessment={selectedAssessment}
        onDelete={onDelete}
      />
    </div>
  );
}
