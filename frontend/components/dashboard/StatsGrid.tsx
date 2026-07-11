import { StatCard } from "@/components/dashboard/StatCard";
import { BookIcon, UsersIcon, ClipboardIcon } from "@/components/icons";
import { STAT_DESCRIPTIONS } from "@/constants/dashboard";
import type { DashboardStats } from "@/types/dashboard";

interface StatsGridProps {
  stats: DashboardStats;
}

export function StatsGrid({ stats }: StatsGridProps) {
  return (
    <section aria-label="Dashboard statistics">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <StatCard
          title="Total Courses"
          value={stats.total_courses}
          description={STAT_DESCRIPTIONS.total_courses}
          icon={<BookIcon className="h-6 w-6" />}
        />
        <StatCard
          title="Total Classes"
          value={stats.total_classes}
          description={STAT_DESCRIPTIONS.total_classes}
          icon={<UsersIcon className="h-6 w-6" />}
        />
        <StatCard
          title="Total Assessments"
          value={stats.total_assessments}
          description={STAT_DESCRIPTIONS.total_assessments}
          icon={<ClipboardIcon className="h-6 w-6" />}
        />
      </div>
    </section>
  );
}
