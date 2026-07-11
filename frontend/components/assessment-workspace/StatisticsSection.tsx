import { Card } from "@/components/shared/Card";
import { Target, ListChecks, Users, FileCheck } from "lucide-react";
import { useEffect, useState } from "react";

interface StatisticsSectionProps {
  attainment: string;
  questions: string;
  students: string;
  status: string;
}

export function StatisticsSection({
  attainment,
  questions,
  students,
  status,
}: StatisticsSectionProps) {
  // Simple animation for the numbers if we wanted to implement it
  // For now we just display the string passed.
  
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-6 mt-8">
      <Card className="p-6 relative overflow-hidden group hover:-translate-y-1 transition-transform duration-300">
        <div className="absolute -right-4 -top-4 opacity-5 group-hover:opacity-10 transition-opacity duration-300">
          <Target className="w-24 h-24" />
        </div>
        <div className="flex items-center space-x-4 relative z-10">
          <div className="p-3 bg-green-100 rounded-lg text-green-700">
            <Target className="w-6 h-6" />
          </div>
          <div>
            <p className="text-sm font-medium text-muted-foreground">Overall CO Attainment</p>
            <h4 className="text-2xl font-bold text-foreground mt-1">{attainment}</h4>
          </div>
        </div>
      </Card>

      <Card className="p-6 relative overflow-hidden group hover:-translate-y-1 transition-transform duration-300">
        <div className="absolute -right-4 -top-4 opacity-5 group-hover:opacity-10 transition-opacity duration-300">
          <ListChecks className="w-24 h-24" />
        </div>
        <div className="flex items-center space-x-4 relative z-10">
          <div className="p-3 bg-blue-100 rounded-lg text-blue-700">
            <ListChecks className="w-6 h-6" />
          </div>
          <div>
            <p className="text-sm font-medium text-muted-foreground">Questions Evaluated</p>
            <h4 className="text-2xl font-bold text-foreground mt-1">{questions}</h4>
          </div>
        </div>
      </Card>

      <Card className="p-6 relative overflow-hidden group hover:-translate-y-1 transition-transform duration-300">
        <div className="absolute -right-4 -top-4 opacity-5 group-hover:opacity-10 transition-opacity duration-300">
          <Users className="w-24 h-24" />
        </div>
        <div className="flex items-center space-x-4 relative z-10">
          <div className="p-3 bg-purple-100 rounded-lg text-purple-700">
            <Users className="w-6 h-6" />
          </div>
          <div>
            <p className="text-sm font-medium text-muted-foreground">Students Evaluated</p>
            <h4 className="text-2xl font-bold text-foreground mt-1">{students}</h4>
          </div>
        </div>
      </Card>

      <Card className="p-6 relative overflow-hidden group hover:-translate-y-1 transition-transform duration-300">
        <div className="absolute -right-4 -top-4 opacity-5 group-hover:opacity-10 transition-opacity duration-300">
          <FileCheck className="w-24 h-24" />
        </div>
        <div className="flex items-center space-x-4 relative z-10">
          <div className="p-3 bg-orange-100 rounded-lg text-orange-700">
            <FileCheck className="w-6 h-6" />
          </div>
          <div>
            <p className="text-sm font-medium text-muted-foreground">Report Status</p>
            <h4 className="text-xl font-bold text-foreground mt-1">{status}</h4>
          </div>
        </div>
      </Card>
    </div>
  );
}
