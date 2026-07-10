import { Card } from "@/components/shared/Card";

interface ClassInfoProps {
  className: string;
  division: string;
  semester: string;
  academicYear: string;
}

export function ClassInfo({
  className,
  division,
  semester,
  academicYear,
}: ClassInfoProps) {
  return (
    <Card className="p-6">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-6">
        <div>
          <p className="text-sm text-muted-foreground mb-1">Class Name</p>
          <p className="font-semibold text-foreground">{className}</p>
        </div>
        <div>
          <p className="text-sm text-muted-foreground mb-1">Division</p>
          <p className="font-semibold text-foreground">{division}</p>
        </div>
        <div>
          <p className="text-sm text-muted-foreground mb-1">Semester</p>
          <p className="font-semibold text-foreground">{semester}</p>
        </div>
        <div>
          <p className="text-sm text-muted-foreground mb-1">Academic Year</p>
          <p className="font-semibold text-foreground">{academicYear}</p>
        </div>
      </div>
    </Card>
  );
}
