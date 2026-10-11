import { Card } from "@/components/shared/Card";
import { BarChart3 } from "lucide-react";

export function ChartsSection() {
  return (
    <Card className="p-8 text-center border-dashed">
      <div className="flex flex-col items-center justify-center max-w-md mx-auto space-y-3">
        <div className="p-3 bg-muted rounded-full text-muted-foreground">
          <BarChart3 className="h-6 w-6" />
        </div>
        <h3 className="text-base font-semibold text-foreground">
          Attainment Charts
        </h3>
        <p className="text-sm text-muted-foreground">
          CO/PO attainment will appear here after a calculation is run.
        </p>
      </div>
    </Card>
  );
}
