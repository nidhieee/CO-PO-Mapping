import { Card } from "@/components/shared/Card";
import { Info } from "lucide-react";
import { byOutcomeCode } from "@/lib/utils";

interface CardCosNoticeProps {
  /** The COs this no-paper card counts for */
  coCodes: string[];
  /** Where they come from (AssessmentRead.co_source): the course policy's table, all COs, or set on the card */
  coSource: "table" | "all" | "card" | null;
}

/** "CO1–CO5" for a run of consecutive numbers, else "CO1, CO3". */
function codesText(codes: string[]): string {
  const sorted = [...codes].sort((a, b) => byOutcomeCode({ code: a }, { code: b }));
  const numbers = sorted.map((code) => Number(/(\d+)\s*$/.exec(code)?.[1] ?? NaN));
  const consecutive =
    sorted.length > 2 && numbers.every((n, i) => Number.isFinite(n) && (i === 0 || n === numbers[i - 1] + 1));
  return consecutive ? `${sorted[0]}–${sorted[sorted.length - 1]}` : sorted.join(", ");
}

/** Which COs a no-paper card counts for (NEW-21, DEC-108). */
export function CardCosNotice({ coCodes, coSource }: CardCosNoticeProps) {
  const codes = codesText(coCodes);
  let text: string;
  if (coCodes.length === 0) {
    text = "No COs are set for this assessment yet. Choose them in Edit assessment before generating attainment.";
  } else if (coSource === "table") {
    text = `This assessment counts for ${codes} (from the course policy's assessment–CO table).`;
  } else if (coSource === "all") {
    text = `This assessment counts for all COs (${codes}): it is not in the course policy's assessment–CO table.`;
  } else {
    text = `This assessment counts for ${codes} (set in Edit assessment).`;
  }
  return (
    <Card className="p-6 transition-all duration-300 shadow-sm border-t-4 border-t-primary bg-primary/5">
      <div className="flex items-start gap-4">
        <div className="bg-primary/10 p-3 rounded-full text-primary">
          <Info className="h-6 w-6" />
        </div>
        <div>
          <h3 className="text-lg font-semibold text-gray-900 mb-2">Course outcomes</h3>
          <p className="text-sm text-gray-600 leading-relaxed">
            {`${text} No question paper is needed: each student's marks count for these COs.`}
          </p>
        </div>
      </div>
    </Card>
  );
}
