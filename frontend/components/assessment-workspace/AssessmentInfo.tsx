import { Card } from "@/components/shared/Card";

interface AssessmentInfoProps {
  maxMarks: number;
  status: string;
  lastGenerated: string;
  semester: string;
  division: string;
}

export function AssessmentInfo({
  maxMarks,
  status,
  lastGenerated,
  semester,
  division,
}: AssessmentInfoProps) {
  return (
    <Card className="p-6 bg-gradient-to-br from-[#242424] via-[#333333] to-[#464646] border-none shadow-lg rounded-xl h-full font-body">
      <div className="grid grid-cols-2 md:grid-cols-5 gap-6">
        <div className="flex flex-col items-center justify-center text-center">
          <p className="text-sm text-gray-300 mb-1">Max Marks</p>
          <p className="font-semibold text-white">{maxMarks}</p>
        </div>
        <div className="flex flex-col items-center justify-center text-center">
          <p className="text-sm text-gray-300 mb-1">Semester</p>
          <p className="font-semibold text-white">{semester}</p>
        </div>
        <div className="flex flex-col items-center justify-center text-center">
          <p className="text-sm text-gray-300 mb-1">Division</p>
          <p className="font-semibold text-white">{division}</p>
        </div>
        <div className="flex flex-col items-center justify-center text-center">
          <p className="text-sm text-gray-300 mb-1">Last Generated</p>
          <p className="font-semibold text-white">{lastGenerated}</p>
        </div>
        <div className="flex flex-col items-center justify-center text-center">
          <p className="text-sm text-gray-300 mb-1">Status</p>
          <p className={`font-semibold ${
            status.toLowerCase() === 'completed' 
              ? 'text-green-400' 
              : 'text-yellow-400'
          }`}>{status}</p>
        </div>
      </div>
    </Card>
  );
}
