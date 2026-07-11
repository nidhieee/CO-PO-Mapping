import { Card } from "@/components/shared/Card";
import { InfoBadge } from "@/components/shared/InfoBadge";
import { Clock, Calendar, CheckCircle, GraduationCap, LayoutGrid, Target, Award } from "lucide-react";

interface AssessmentInfoProps {
  maxMarks: number;
  status: string;
  createdDate: string;
  lastGenerated: string;
  semester: string;
  division: string;
  type: string;
}

export function AssessmentInfo({
  maxMarks,
  status,
  createdDate,
  lastGenerated,
  semester,
  division,
  type,
}: AssessmentInfoProps) {
  return (
    <Card className="p-6 overflow-hidden relative">
      {/* Decorative background element */}
      <div className="absolute right-0 top-0 w-32 h-32 bg-[#890000]/5 rounded-bl-full -z-10" />
      
      <div className="grid grid-cols-2 md:grid-cols-4 gap-y-6 gap-x-4 z-10 relative">
        <div className="flex flex-col space-y-1">
          <div className="flex items-center text-sm font-medium text-muted-foreground mb-1">
            <Award className="h-4 w-4 mr-1.5" /> Max Marks
          </div>
          <div className="text-xl font-bold text-foreground">{maxMarks}</div>
        </div>
        
        <div className="flex flex-col space-y-1">
          <div className="flex items-center text-sm font-medium text-muted-foreground mb-1">
            <Target className="h-4 w-4 mr-1.5" /> Type
          </div>
          <div className="text-xl font-bold text-foreground">{type}</div>
        </div>

        <div className="flex flex-col space-y-1">
          <div className="flex items-center text-sm font-medium text-muted-foreground mb-1">
            <Calendar className="h-4 w-4 mr-1.5" /> Created Date
          </div>
          <div className="text-md font-semibold text-foreground">{createdDate}</div>
        </div>

        <div className="flex flex-col space-y-1">
          <div className="flex items-center text-sm font-medium text-muted-foreground mb-1">
            <Clock className="h-4 w-4 mr-1.5" /> Last Generated
          </div>
          <div className="text-md font-semibold text-foreground">{lastGenerated}</div>
        </div>

        <div className="flex flex-col space-y-1">
          <div className="flex items-center text-sm font-medium text-muted-foreground mb-1">
            <GraduationCap className="h-4 w-4 mr-1.5" /> Semester
          </div>
          <div className="text-md font-semibold text-foreground">{semester}</div>
        </div>

        <div className="flex flex-col space-y-1">
          <div className="flex items-center text-sm font-medium text-muted-foreground mb-1">
            <LayoutGrid className="h-4 w-4 mr-1.5" /> Division
          </div>
          <div className="text-md font-semibold text-foreground">{division}</div>
        </div>

        <div className="flex flex-col space-y-1 md:col-span-2">
          <div className="flex items-center text-sm font-medium text-muted-foreground mb-1">
            <CheckCircle className="h-4 w-4 mr-1.5" /> Status
          </div>
          <div className="flex">
            <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-sm font-medium ${
              status.toLowerCase() === 'completed' 
                ? 'bg-green-100 text-green-800' 
                : 'bg-yellow-100 text-yellow-800'
            }`}>
              {status}
            </span>
          </div>
        </div>
      </div>
    </Card>
  );
}
