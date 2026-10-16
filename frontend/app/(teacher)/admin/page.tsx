"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { BookOpen, History, Users, type LucideIcon } from "lucide-react";
import { PageHeader } from "@/components/shared/PageHeader";
import { useAuth } from "@/components/providers/AuthProvider";
import { UsersTab } from "@/components/admin/UsersTab";
import { CoursesTab } from "@/components/admin/CoursesTab";
import { ActivityTab } from "@/components/admin/ActivityTab";
import { DASHBOARD_PATH } from "@/lib/routes";
import { cn } from "@/lib/utils";

type TabId = "users" | "courses" | "activity";

const TABS: { id: TabId; label: string; icon: LucideIcon }[] = [
  { id: "users", label: "Users", icon: Users },
  { id: "courses", label: "Courses", icon: BookOpen },
  { id: "activity", label: "Activity", icon: History },
];

/**
 * The admin panel: users, course ownership and the activity log. For
 * admins only — anyone else is sent to the dashboard (and the backend
 * answers 404 to every admin request of theirs anyway).
 */
export default function AdminPage() {
  const router = useRouter();
  const { user } = useAuth();
  const isAdmin = user.role === "ADMIN";
  const [tab, setTab] = useState<TabId>("users");

  useEffect(() => {
    if (!isAdmin) router.replace(DASHBOARD_PATH);
  }, [isAdmin, router]);

  if (!isAdmin) return null;

  return (
    <div className="animate-fade-in space-y-6">
      <section>
        <PageHeader
          title="Admin panel"
          subtitle="Manage faculty accounts and who owns which course."
          breadcrumbs={[{ label: "Dashboard", href: DASHBOARD_PATH }, { label: "Admin panel" }]}
          backButton={{ href: DASHBOARD_PATH, label: "Back to Dashboard" }}
        />
      </section>

      <div role="tablist" aria-label="Admin panel sections" className="flex gap-1 border-b border-border/40">
        {TABS.map(({ id, label, icon: Icon }) => {
          const selected = tab === id;
          return (
            <button
              key={id}
              type="button"
              role="tab"
              id={`admin-tab-${id}`}
              aria-selected={selected}
              aria-controls={`admin-panel-${id}`}
              onClick={() => setTab(id)}
              className={cn(
                "-mb-px inline-flex items-center gap-2 border-b-2 px-4 py-2.5 text-sm font-medium transition-colors cursor-pointer",
                "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary",
                selected
                  ? "border-primary text-primary"
                  : "border-transparent text-muted-foreground hover:text-foreground"
              )}
            >
              <Icon className="h-4 w-4" />
              {label}
            </button>
          );
        })}
      </div>

      <div role="tabpanel" id={`admin-panel-${tab}`} aria-labelledby={`admin-tab-${tab}`}>
        {tab === "users" && <UsersTab currentUserId={user.id} />}
        {tab === "courses" && <CoursesTab />}
        {tab === "activity" && <ActivityTab />}
      </div>
    </div>
  );
}
