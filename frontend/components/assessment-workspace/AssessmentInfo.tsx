import { Card } from "@/components/shared/Card";

interface AssessmentInfoProps {
  maxMarks?: number | null;
  status: string;
  lastGenerated: string;
  semester: string;
  division: string;
  coursePolicyName?: string | null;
  coursePolicyStatus?: string | null;
}

export function AssessmentInfo({
  maxMarks,
  status,
  lastGenerated,
  semester,
  division,
  coursePolicyName,
  coursePolicyStatus,
}: AssessmentInfoProps) {
  const displayMaxMarks =
    typeof maxMarks === "number" && !isNaN(maxMarks) && maxMarks > 0 ? maxMarks : "—";

  return (
    <Card className="p-6 bg-gradient-to-br from-[#242424] via-[#333333] to-[#464646] border-none shadow-lg rounded-xl h-full font-body">
      <div className="grid grid-cols-2 md:grid-cols-6 gap-6">
        <div className="flex flex-col items-center justify-center text-center">
          <p className="text-sm text-gray-300 mb-1">Max Marks</p>
          <p className="font-semibold text-white">{displayMaxMarks}</p>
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
          <p className="text-sm text-gray-300 mb-1">Course Policy</p>
          <p className="font-semibold text-white truncate max-w-[140px]" title={coursePolicyName || undefined}>
            {coursePolicyName || "None"}
          </p>
          {coursePolicyStatus && (
            <span
              className={`text-[11px] px-1.5 py-0.5 rounded font-medium mt-1 ${
                coursePolicyStatus.toLowerCase() === "approved"
                  ? "bg-emerald-500/20 text-emerald-300"
                  : coursePolicyStatus.toLowerCase() === "needs_review" ||
                    coursePolicyStatus.toLowerCase() === "needs review"
                  ? "bg-amber-500/20 text-amber-300"
                  : "bg-gray-500/20 text-gray-300"
              }`}
            >
              {coursePolicyStatus}
            </span>
          )}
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
