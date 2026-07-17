import { Card } from "@/components/shared/Card";
import { Info } from "lucide-react";

export function EqualDistributionCard() {
  return (
    <Card className="p-6 transition-all duration-300 shadow-sm border-t-4 border-t-[#890000] bg-[#890000]/5">
      <div className="flex items-start gap-4">
        <div className="bg-[#890000]/10 p-3 rounded-full text-[#890000]">
          <Info className="h-6 w-6" />
        </div>
        <div>
          <h3 className="text-lg font-semibold text-gray-900 mb-2">CO Distribution</h3>
          <p className="text-sm text-gray-600 leading-relaxed">
            For this assessment type, total marks will be equally distributed across all Course Outcomes during attainment calculation. No question paper mapping is required.
          </p>
        </div>
      </div>
    </Card>
  );
}
