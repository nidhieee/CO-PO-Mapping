import { Button } from "@/components/shared/Button";
import { Download } from "lucide-react";

interface DownloadSectionProps {
  enabled: boolean;
}

export function DownloadSection({ enabled }: DownloadSectionProps) {
  return (
    <div className="mt-8 pt-8 border-t border-border/40">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-foreground font-heading mb-1">Downloads & Reports</h2>
          <p className="text-sm text-muted-foreground">Export your generated attainment results in various formats.</p>
        </div>
        
        <div className="flex flex-wrap items-center gap-3 w-full sm:w-auto">
          <Button 
            variant="primary" 
            disabled={!enabled}
            className="w-full sm:w-auto"
          >
            <Download className="mr-2 h-4 w-4" /> Download Attainment Report
          </Button>
        </div>
      </div>
    </div>
  );
}
