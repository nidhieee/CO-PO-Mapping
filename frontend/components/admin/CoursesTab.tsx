"use client";

import { useEffect, useState } from "react";
import { ArrowRightLeft, Loader2 } from "lucide-react";
import { Card } from "@/components/shared/Card";
import { Button } from "@/components/shared/Button";
import { Modal, ModalError } from "@/components/shared/Modal";
import { CustomSelect } from "@/components/shared/CustomSelect";
import { SearchBar } from "@/components/dashboard/SearchBar";
import { ApiError } from "@/services/apiClient";
import * as adminApi from "@/services/admin";
import type { AdminCourse, AdminUser } from "@/services/admin";
import {
  ErrorBanner,
  LoadingRow,
  ROW_CLASS,
  TABLE_CLASS,
  TD_CLASS,
  TH_CLASS,
  THEAD_CLASS,
} from "./shared";

function errorText(err: unknown): string {
  return err instanceof ApiError ? err.message : "Something went wrong. Please try again.";
}

/** Admin panel → Courses: every course of every teacher, and handing one over. */
export function CoursesTab() {
  const [courses, setCourses] = useState<AdminCourse[] | null>(null);
  const [activeUsers, setActiveUsers] = useState<AdminUser[]>([]);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [reloadToken, setReloadToken] = useState(0);
  const [search, setSearch] = useState("");

  const [transferring, setTransferring] = useState<AdminCourse | null>(null);
  const [newOwnerId, setNewOwnerId] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [dialogError, setDialogError] = useState<string | null>(null);

  useEffect(() => {
    let ignore = false;
    Promise.all([adminApi.listCourses(), adminApi.listUsers({ status: "active" })])
      .then(([courseRows, userRows]) => {
        if (ignore) return;
        setCourses(courseRows);
        setActiveUsers(userRows);
        setLoadError(null);
      })
      .catch((err) => {
        if (!ignore) setLoadError(errorText(err));
      });
    return () => {
      ignore = true;
    };
  }, [reloadToken]);

  const query = search.trim().toLowerCase();
  const shown = (courses ?? []).filter(
    (course) =>
      !query ||
      [course.name, course.abbreviation, course.code, course.owner_name, course.owner_email]
        .some((text) => (text || "").toLowerCase().includes(query))
  );

  const openTransfer = (course: AdminCourse) => {
    setTransferring(course);
    setNewOwnerId("");
    setDialogError(null);
  };

  const closeTransfer = () => {
    if (!submitting) setTransferring(null);
  };

  const handleTransfer = async () => {
    if (!transferring || !newOwnerId) return;
    setSubmitting(true);
    setDialogError(null);
    try {
      await adminApi.transferCourse(transferring.id, newOwnerId);
      setTransferring(null);
      setReloadToken((token) => token + 1);
    } catch (err) {
      setDialogError(errorText(err));
    } finally {
      setSubmitting(false);
    }
  };

  // Anyone active except the owner it already has
  const ownerOptions = activeUsers
    .filter((user) => user.id !== transferring?.owner_id)
    .map((user) => ({ value: user.id, label: `${user.full_name || user.email} (${user.email})` }));

  return (
    <div className="space-y-4">
      <SearchBar
        id="admin-course-search"
        value={search}
        onChange={setSearch}
        className="w-full"
        placeholder="Search by course, code or owner..."
        aria-label="Search courses"
      />

      {loadError && <ErrorBanner>{loadError}</ErrorBanner>}

      <Card className="overflow-hidden">
        {courses === null && !loadError ? (
          <LoadingRow label="Loading courses..." />
        ) : shown.length === 0 ? (
          <p className="p-6 text-sm text-muted-foreground">
            {courses && courses.length > 0 ? "No courses match." : "There are no courses yet."}
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className={TABLE_CLASS}>
              <thead className={THEAD_CLASS}>
                <tr>
                  <th className={TH_CLASS}>Course</th>
                  <th className={TH_CLASS}>Code</th>
                  <th className={TH_CLASS}>Owner</th>
                  <th className={TH_CLASS}>Classes</th>
                  <th className={TH_CLASS}>
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/40">
                {shown.map((course) => (
                  <tr key={course.id} className={ROW_CLASS}>
                    <td className={TD_CLASS}>
                      <p className="font-medium text-foreground">{course.name}</p>
                      <p className="text-xs text-muted-foreground">{course.abbreviation}</p>
                    </td>
                    <td className={`${TD_CLASS} text-muted-foreground`}>{course.code}</td>
                    <td className={TD_CLASS}>
                      {course.owner_id ? (
                        <>
                          <p className="text-foreground">{course.owner_name || "—"}</p>
                          <p className="text-xs text-muted-foreground">{course.owner_email}</p>
                        </>
                      ) : (
                        <span className="text-amber-700">No owner</span>
                      )}
                    </td>
                    <td className={`${TD_CLASS} text-muted-foreground`}>
                      {course.class_count}
                      {course.draft_class_count > 0 && (
                        <span className="text-xs"> (+{course.draft_class_count} draft)</span>
                      )}
                    </td>
                    <td className={`${TD_CLASS} text-right`}>
                      <Button variant="outline" size="sm" onClick={() => openTransfer(course)} className="bg-white">
                        <ArrowRightLeft className="h-4 w-4" />
                        Transfer
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Modal
        isOpen={transferring !== null}
        onClose={closeTransfer}
        title="Transfer Course"
        subtitle={transferring ? `${transferring.name} (${transferring.code})` : undefined}
        size="md"
        disableClose={submitting}
        footer={
          <>
            <Button type="button" variant="outline" onClick={closeTransfer} disabled={submitting}>
              Cancel
            </Button>
            <Button type="button" variant="primary" disabled={submitting || !newOwnerId} onClick={handleTransfer}>
              {submitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Transferring...
                </>
              ) : (
                "Transfer"
              )}
            </Button>
          </>
        }
      >
        {dialogError && <ModalError>{dialogError}</ModalError>}
        <p className="text-sm text-gray-600">
          The course and everything in it — classes, course policies, assessments, marks and reports —
          moves to the new owner.{" "}
          {transferring?.owner_name
            ? `${transferring.owner_name} will no longer see it.`
            : "It has no owner at the moment."}
        </p>
        <CustomSelect
          label="New owner"
          required
          options={ownerOptions}
          value={newOwnerId}
          onChange={setNewOwnerId}
          placeholder="Select an active user"
        />
      </Modal>
    </div>
  );
}
