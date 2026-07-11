"use client";

import { Button } from "@/components/shared/Button";
import { Settings, Play, Loader2, CheckCircle2 } from "lucide-react";

interface GenerationSectionProps {
  status: "waiting" | "processing" | "completed" | "failed";
  onGenerate: () => void;
}

export function GenerationSection({ status, onGenerate }: GenerationSectionProps) {
  return (
    <div className="mt-8 flex flex-col items-center justify-center p-8 border-2 border-dashed border-border/60 rounded-xl bg-white shadow-sm transition-all duration-500">
      <div className="max-w-md w-full flex flex-col items-center text-center space-y-4">
        <div className="bg-[#890000]/10 p-4 rounded-full mb-2">
          {status === "processing" ? (
            <Loader2 className="h-8 w-8 text-[#890000] animate-spin" />
          ) : status === "completed" ? (
            <CheckCircle2 className="h-8 w-8 text-green-600" />
          ) : (
            <Settings className="h-8 w-8 text-[#890000]" />
          )}
        </div>
        
        <h3 className="text-xl font-bold text-foreground">
          {status === "processing" ? "Generating Attainment..." : 
           status === "completed" ? "Attainment Generated Successfully" :
           "Generate Attainment"}
        </h3>
        
        <p className="text-muted-foreground text-sm mb-6">
          {status === "processing" ? "Please wait while we process the question paper and student marks. This may take a few moments." : 
           status === "completed" ? "Your assessment attainment has been calculated and is ready for review." :
           "Ready to calculate CO attainment? Make sure both the question paper and marks are uploaded before proceeding."}
        </p>

        <Button 
          variant="primary"
          size="lg"
          className="w-full sm:w-auto min-w-[200px]"
          onClick={onGenerate}
          disabled={status === "processing" || status === "completed"}
        >
          {status === "processing" ? (
            <>
              <Loader2 className="mr-2 h-5 w-5 animate-spin" />
              Processing...
            </>
          ) : status === "completed" ? (
            <>
              <CheckCircle2 className="mr-2 h-5 w-5" />
              Generated
            </>
          ) : (
            <>
              <Play className="mr-2 h-5 w-5" />
              Generate Attainment
            </>
          )}
        </Button>
      </div>
    </div>
  );
}
