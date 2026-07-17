"use client";

import { useState } from "react";
import { Card } from "@/components/shared/Card";
import { ChevronDown } from "lucide-react";
import { cn } from "@/lib/utils";

export function WorkspaceTablesSection() {
  const [coExpanded, setCoExpanded] = useState(false);
  const [qExpanded, setQExpanded] = useState(false);

  return (
    <div className="mt-8 space-y-8">
      
      {/* CO Summary Table */}
      <Card className="overflow-hidden shadow-sm hover:shadow-md transition-shadow duration-300">
        <button 
          onClick={() => setCoExpanded(!coExpanded)}
          className="w-full px-6 py-4 border-b border-border/40 bg-gray-50/80 hover:bg-gray-100 transition-colors flex items-center justify-between cursor-pointer"
        >
          <h3 className="text-lg font-semibold text-foreground">CO Summary</h3>
          <ChevronDown className={cn(
            "h-5 w-5 text-muted-foreground transition-transform duration-300",
            coExpanded && "rotate-180"
          )} />
        </button>
        
        <div className={cn(
          "grid transition-all duration-300 ease-in-out",
          coExpanded ? "grid-rows-[1fr] opacity-100" : "grid-rows-[0fr] opacity-0"
        )}>
          <div className="overflow-hidden">
            <div className="overflow-x-auto p-4 sm:p-6">
              <table className="w-full text-left border-collapse">
                <thead className="text-sm text-muted-foreground uppercase bg-gray-50/50">
                  <tr>
                    <th className="px-6 py-4 font-semibold border-b border-border/40">Course Outcome (CO)</th>
                    <th className="px-6 py-4 font-semibold border-b border-border/40">Mapped Questions</th>
                    <th className="px-6 py-4 font-semibold border-b border-border/40">Average Marks</th>
                    <th className="px-6 py-4 font-semibold border-b border-border/40">Attainment %</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/40">
                  {[1, 2, 3, 4, 5].map((co) => (
                    <tr key={co} className="hover:bg-gray-50/50 transition-colors">
                      <td className="px-6 py-4 font-medium text-foreground">CO{co}</td>
                      <td className="px-6 py-4 text-muted-foreground">Q{co}, Q{co + 5}</td>
                      <td className="px-6 py-4 text-muted-foreground">{(65 + co * 3).toFixed(1)}</td>
                      <td className="px-6 py-4">
                        <span className="inline-flex items-center rounded-full bg-green-50 px-3 py-1 text-xs font-semibold text-green-700 border border-green-200">
                          {70 + co * 2}%
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </Card>

      {/* Question Summary Table */}
      <Card className="overflow-hidden shadow-sm hover:shadow-md transition-shadow duration-300">
        <button 
          onClick={() => setQExpanded(!qExpanded)}
          className="w-full px-6 py-4 border-b border-border/40 bg-gray-50/80 hover:bg-gray-100 transition-colors flex items-center justify-between cursor-pointer"
        >
          <h3 className="text-lg font-semibold text-foreground">Question Summary</h3>
          <ChevronDown className={cn(
            "h-5 w-5 text-muted-foreground transition-transform duration-300",
            qExpanded && "rotate-180"
          )} />
        </button>
        
        <div className={cn(
          "grid transition-all duration-300 ease-in-out",
          qExpanded ? "grid-rows-[1fr] opacity-100" : "grid-rows-[0fr] opacity-0"
        )}>
          <div className="overflow-hidden">
            <div className="overflow-x-auto p-4 sm:p-6">
              <table className="w-full text-left border-collapse">
                <thead className="text-sm text-muted-foreground uppercase bg-gray-50/50">
                  <tr>
                    <th className="px-6 py-4 font-semibold border-b border-border/40">Question Number</th>
                    <th className="px-6 py-4 font-semibold border-b border-border/40">Mapped CO</th>
                    <th className="px-6 py-4 font-semibold border-b border-border/40">Average Marks</th>
                    <th className="px-6 py-4 font-semibold border-b border-border/40">Attainment %</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/40">
                  {[1, 2, 3, 4, 5].map((q) => (
                    <tr key={q} className="hover:bg-gray-50/50 transition-colors">
                      <td className="px-6 py-4 font-medium text-foreground">Q{q}</td>
                      <td className="px-6 py-4 text-muted-foreground">CO{q}</td>
                      <td className="px-6 py-4 text-muted-foreground">{(4.2 + (q % 2)).toFixed(1)} / 5</td>
                      <td className="px-6 py-4">
                        <span className="inline-flex items-center rounded-full bg-green-50 px-3 py-1 text-xs font-semibold text-green-700 border border-green-200">
                          {80 + q}%
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </Card>
      
    </div>
  );
}
