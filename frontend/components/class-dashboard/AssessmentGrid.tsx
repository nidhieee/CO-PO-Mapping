import { useState } from "react";
import { Button } from "@/components/shared/Button";
import { FileText, Loader2, Plus } from "lucide-react";
import { ApiError } from "@/services/apiClient";
import { AssessmentCard } from "./AssessmentCard";
import { AddAssessmentModal } from "./AddAssessmentModal";
import { EditAssessmentModal } from "./EditAssessmentModal";
import { DeleteAssessmentModal } from "./DeleteAssessmentModal";

export interface Assessment {
  /** Backend UUID — used for every API call. */
  id: string;
  /** Readable URL segment (backend `slug`), unique within the class. */
  slug: string;
  class_id: string;
  name: string;
  type: string;
  totalMarks: number;
  /** No single backend field for this — see services/attainment.ts's
   * overallAttainmentPercentage() (documented assumption: simple average
   * of the latest calculation's per-CO attainment percentages). Stays 0
   * ("not yet generated") on the grid until the assessment's workspace has
   * actually run a calculation — see docs/backend code needed.md. */
  coAttainment: number | null;
  questionCount?: number;
  studentCount: number;
  lastUpdated?: string;
  /** ISO date (YYYY-MM-DD), from the backend's Assessment.date. */
  date?: string | null;
  /** Backend Assessment.status (e.g. "CREATED"). */
  status?: string;
  /** "course_policy" when the card was created from the CP's assessment scheme. */
  source?: "manual" | "course_policy";
  /** Scaled marks when the CP scales the component (e.g. TEE 100 → 50). */
  scaledMarks?: number | null;
  /** How the card was derived from the CP (scaling, split, guessed type). */
  sourceNote?: string | null;
  /** Marks-only assessments: the COs it tests ("COs tested", T4.1), ids and codes. */
  coIds?: string[];
  coCodes?: string[];
  /** Where coCodes come from (NEW-21): the course policy's table, all COs, or set on the card */
  coSource?: "table" | "all" | "card" | null;
}

export interface CreateFromPolicyOutcome {
  created: Assessment[];
  warning: string | null;
}

interface AssessmentGridProps {
  assessments: Assessment[];
  courseSlug: string;
  classSlug: string;
  onAdd: (assessment: Assessment) => Promise<void>;
  onEdit: (assessment: Assessment) => Promise<void>;
  onDelete: (assessmentId: string) => Promise<void>;
  /** Present when the class has a course policy: creates its assessment cards. */
  onCreateFromPolicy?: () => Promise<CreateFromPolicyOutcome>;
}

export function AssessmentGrid({ assessments, courseSlug, classSlug, onAdd, onEdit, onDelete, onCreateFromPolicy }: AssessmentGridProps) {
  // Offered only while the class has none of its course-policy cards yet
  const canCreateFromPolicy =
    Boolean(onCreateFromPolicy) && !assessments.some((a) => a.source === "course_policy");
  const [creatingFromPolicy, setCreatingFromPolicy] = useState(false);
  const [fromPolicyMessage, setFromPolicyMessage] = useState<{ text: string; isError: boolean } | null>(null);

  const handleCreateFromPolicy = async () => {
    if (!onCreateFromPolicy) return;
    setCreatingFromPolicy(true);
    setFromPolicyMessage(null);
    try {
      const { created, warning } = await onCreateFromPolicy();
      if (warning) {
        setFromPolicyMessage({ text: warning, isError: true });
      } else if (created.length === 0) {
        setFromPolicyMessage({
          text: "Every assessment in the course policy already exists in this class.",
          isError: false,
        });
      } else {
        setFromPolicyMessage({
          text: `${created.length} assessment${created.length === 1 ? "" : "s"} created from the course policy.`,
          isError: false,
        });
      }
    } catch (err) {
      setFromPolicyMessage({
        text: err instanceof ApiError ? err.message : "Could not create assessments from the course policy.",
        isError: true,
      });
    } finally {
      setCreatingFromPolicy(false);
    }
  };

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
        <div className="flex flex-wrap items-center justify-end gap-3">
          {canCreateFromPolicy && (
            <Button variant="secondary" onClick={handleCreateFromPolicy} disabled={creatingFromPolicy}>
              {creatingFromPolicy ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <FileText className="h-4 w-4" />
              )}
              Create assessments from course policy
            </Button>
          )}
          <Button onClick={() => setIsAddModalOpen(true)} className="bg-primary hover:bg-primary/90">
            <Plus className="mr-2 h-4 w-4" /> Add Assessment
          </Button>
        </div>
      </div>

      {fromPolicyMessage && (
        <p
          role="status"
          className={
            fromPolicyMessage.isError
              ? "rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800"
              : "rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800"
          }
        >
          {fromPolicyMessage.text}
        </p>
      )}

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
