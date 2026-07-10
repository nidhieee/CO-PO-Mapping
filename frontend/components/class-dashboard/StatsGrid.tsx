import { Card } from "@/components/shared/Card";
import { Target, TrendingUp, CheckCircle, Users } from "lucide-react";

interface StatItem {
  label: string;
  value: string | number;
  icon: React.ElementType;
  trend?: string;
  trendUp?: boolean;
}

interface StatsGridProps {
  coAttainment: number;
  poAttainment: number;
  assessmentsCompleted: number;
  totalStudents: number;
}

export function StatsGrid({
  coAttainment,
  poAttainment,
  assessmentsCompleted,
  totalStudents,
}: StatsGridProps) {
  const stats: StatItem[] = [
    {
      label: "Overall CO Attainment",
      value: `${coAttainment}%`,
      icon: Target,
      trend: "+2.5%",
      trendUp: true,
    },
    {
      label: "Overall PO Attainment",
      value: `${poAttainment}%`,
      icon: TrendingUp,
      trend: "+1.2%",
      trendUp: true,
    },
    {
      label: "Assessments Completed",
      value: assessmentsCompleted,
      icon: CheckCircle,
    },
    {
      label: "Total Students",
      value: totalStudents,
      icon: Users,
    },
  ];

  return (
    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
      {stats.map((stat, index) => (
        <Card key={index} className="p-6">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm font-medium text-muted-foreground">
                {stat.label}
              </p>
              <h3 className="text-2xl font-bold text-foreground mt-2">
                {stat.value}
              </h3>
            </div>
            <div className="p-3 bg-primary/10 rounded-full text-primary">
              <stat.icon className="h-5 w-5" />
            </div>
          </div>
          {stat.trend && (
            <div className="mt-4 flex items-center text-sm">
              <span
                className={`font-medium ${
                  stat.trendUp ? "text-green-600" : "text-red-600"
                }`}
              >
                {stat.trend}
              </span>
              <span className="text-muted-foreground ml-2">from last month</span>
            </div>
          )}
        </Card>
      ))}
    </div>
  );
}
