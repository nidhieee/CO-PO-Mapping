"use client";

import { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";
import { Card } from "@/components/shared/Card";
import { Button } from "@/components/shared/Button";
import { Input } from "@/components/shared/Input";
import { CustomSelect } from "@/components/shared/CustomSelect";
import { InfoBadge } from "@/components/shared/InfoBadge";
import { ApiError } from "@/services/apiClient";
import * as adminApi from "@/services/admin";
import type { AdminCourse, AdminUser, AuditFilters } from "@/services/admin";
import type { AuditEntry } from "@/services/audit";
import {
  ErrorBanner,
  LoadingRow,
  ROW_CLASS,
  TABLE_CLASS,
  TD_CLASS,
  TH_CLASS,
  THEAD_CLASS,
  formatDateTime,
} from "./shared";

/** Every action the backend writes to the audit log, for the filter. */
const ACTIONS: [string, string][] = [
  ["course.create", "Course created"],
  ["course.update", "Course edited"],
  ["course.delete", "Course deleted"],
  ["class.create", "Class created"],
  ["class.update", "Class edited"],
  ["class.delete", "Class deleted"],
  ["assessment.create", "Assessment created"],
  ["assessment.update", "Assessment edited"],
  ["assessment.delete", "Assessment deleted"],
  ["cp.upload", "Course policy uploaded"],
  ["cp.replace", "Course policy replaced"],
  ["cp.verify", "Course policy verified"],
  ["cp.reopen", "Course policy reopened"],
  ["cp.edit", "Course policy edited"],
  ["cp.unlock", "Course policy unlocked"],
  ["cp.manual_create", "Course policy entered by hand"],
  ["qp.extract", "Question paper extracted"],
  ["qp.manual_create", "Question paper entered by hand"],
  ["qp.replace", "Question paper replaced"],
  ["qp.delete", "Question paper deleted"],
  ["qp.verify", "Question paper verified"],
  ["qp.edit", "Question paper edited"],
  ["qp.unlock", "Question paper unlocked"],
  ["qp.reopen", "Question paper reopened"],
  ["marks.upload", "Marks uploaded"],
  ["marks.replace", "Marks replaced"],
  ["marks.verify", "Marks verified"],
  ["marks.unlock", "Marks unlocked"],
  ["marks.delete", "Marks deleted"],
  ["attainment.generate", "Attainment generated"],
  ["attainment.delete", "Attainment deleted"],
  ["report.download", "Report downloaded"],
  ["report.delete", "Report deleted"],
  ["admin.user.create", "User created"],
  ["admin.user.update", "User edited"],
  ["admin.user.deactivate", "User deactivated"],
  ["admin.user.reactivate", "User reactivated"],
  ["admin.user.reset_password", "Password reset"],
  ["admin.user.delete", "User deleted"],
  ["admin.course.transfer", "Course transferred"],
];
const ACTION_LABELS = Object.fromEntries(ACTIONS);
const ACTION_OPTIONS = [
  { value: "", label: "All actions" },
  ...ACTIONS.map(([value, label]) => ({ value, label })),
];

function errorText(err: unknown): string {
  return err instanceof ApiError ? err.message : "Could not load the activity log.";
}

/** The start (or end) of a day picked in a date input, as an ISO timestamp. */
function dayBoundary(day: string, end: boolean): string | undefined {
  if (!day) return undefined;
  const date = new Date(`${day}T${end ? "23:59:59.999" : "00:00:00"}`);
  return Number.isNaN(date.getTime()) ? undefined : date.toISOString();
}

/** Admin panel → Activity: the whole audit log, including what was deleted since. */
export function ActivityTab() {
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [courses, setCourses] = useState<AdminCourse[]>([]);

  const [actor, setActor] = useState("");
  const [action, setAction] = useState("");
  const [course, setCourse] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");

  // `key` says which filters the loaded entries belong to
  const [loaded, setLoaded] = useState<{ key: string; entries: AuditEntry[]; next: string | null } | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [loadingMore, setLoadingMore] = useState(false);

  const filters: AuditFilters = {
    actor: actor || undefined,
    action: action || undefined,
    course: course || undefined,
    date_from: dayBoundary(dateFrom, false),
    date_to: dayBoundary(dateTo, true),
  };
  const filterKey = JSON.stringify(filters);

  // The choices of the user and course filters
  useEffect(() => {
    let ignore = false;
    Promise.all([adminApi.listUsers(), adminApi.listCourses()])
      .then(([userRows, courseRows]) => {
        if (ignore) return;
        setUsers(userRows);
        setCourses(courseRows);
      })
      .catch(() => {
        // The log itself still loads; only the two dropdowns stay empty
      });
    return () => {
      ignore = true;
    };
  }, []);

  useEffect(() => {
    let ignore = false;
    adminApi
      .getAudit(JSON.parse(filterKey) as AuditFilters)
      .then((page) => {
        if (ignore) return;
        setLoaded({ key: filterKey, entries: page.items, next: page.next_before });
        setLoadError(null);
      })
      .catch((err) => {
        if (!ignore) setLoadError(errorText(err));
      });
    return () => {
      ignore = true;
    };
  }, [filterKey]);

  const current = loaded?.key === filterKey ? loaded : null;

  const loadMore = async () => {
    if (!current?.next) return;
    setLoadingMore(true);
    try {
      const page = await adminApi.getAudit(filters, current.next);
      setLoaded((previous) =>
        previous && previous.key === filterKey
          ? { key: filterKey, entries: [...previous.entries, ...page.items], next: page.next_before }
          : previous
      );
      setLoadError(null);
    } catch (err) {
      setLoadError(errorText(err));
    } finally {
      setLoadingMore(false);
    }
  };

  const hasFilters = Boolean(actor || action || course || dateFrom || dateTo);
  const clearFilters = () => {
    setActor("");
    setAction("");
    setCourse("");
    setDateFrom("");
    setDateTo("");
  };

  const userOptions = [
    { value: "", label: "All users" },
    ...users.map((user) => ({ value: user.id, label: user.full_name || user.email })),
  ];
  const courseOptions = [
    { value: "", label: "All courses" },
    ...courses.map((item) => ({ value: item.id, label: `${item.abbreviation} — ${item.name}` })),
  ];

  return (
    <div className="space-y-4">
      <Card className="p-4">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <CustomSelect label="User" options={userOptions} value={actor} onChange={setActor} />
          <CustomSelect label="Action" options={ACTION_OPTIONS} value={action} onChange={setAction} />
          <CustomSelect label="Course" options={courseOptions} value={course} onChange={setCourse} />
          <Input
            id="admin-activity-from"
            type="date"
            label="From"
            value={dateFrom}
            max={dateTo || undefined}
            onChange={(e) => setDateFrom(e.target.value)}
          />
          <Input
            id="admin-activity-to"
            type="date"
            label="To"
            value={dateTo}
            min={dateFrom || undefined}
            onChange={(e) => setDateTo(e.target.value)}
          />
        </div>
        {hasFilters && (
          <div className="mt-3 flex justify-end">
            <Button variant="ghost" size="sm" onClick={clearFilters}>
              Clear filters
            </Button>
          </div>
        )}
      </Card>

      {loadError && <ErrorBanner>{loadError}</ErrorBanner>}

      <Card className="overflow-hidden">
        {current === null && !loadError ? (
          <LoadingRow label="Loading activity..." />
        ) : !current || current.entries.length === 0 ? (
          <p className="p-6 text-sm text-muted-foreground">
            {hasFilters ? "Nothing matches these filters." : "Nothing has been recorded yet."}
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className={TABLE_CLASS}>
              <thead className={THEAD_CLASS}>
                <tr>
                  <th className={TH_CLASS}>When</th>
                  <th className={TH_CLASS}>Who</th>
                  <th className={TH_CLASS}>Action</th>
                  <th className={TH_CLASS}>What happened</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/40">
                {current.entries.map((entry) => (
                  <tr key={entry.id} className={ROW_CLASS}>
                    <td className={`${TD_CLASS} whitespace-nowrap text-muted-foreground`}>
                      {formatDateTime(entry.occurred_at)}
                    </td>
                    <td className={TD_CLASS}>
                      <span className="text-foreground" title={entry.actor_email || undefined}>
                        {entry.actor_name || "System"}
                      </span>
                    </td>
                    <td className={`${TD_CLASS} whitespace-nowrap`}>
                      <InfoBadge className="bg-slate-100 text-slate-700" >
                        <span title={entry.action}>{ACTION_LABELS[entry.action] || entry.action}</span>
                      </InfoBadge>
                    </td>
                    <td className={`${TD_CLASS} text-foreground`}>{entry.summary}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {current?.next && (
        <div>
          <Button variant="outline" size="sm" onClick={loadMore} disabled={loadingMore} className="gap-2 bg-white">
            {loadingMore && <Loader2 className="h-4 w-4 animate-spin motion-reduce:animate-none" />}
            Load more
          </Button>
        </div>
      )}
    </div>
  );
}
