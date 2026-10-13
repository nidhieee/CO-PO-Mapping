"use client";

import { useEffect, useState, type FormEvent } from "react";
import { KeyRound, Loader2, Pencil, Trash2, UserCheck, UserPlus, UserX } from "lucide-react";
import { Card } from "@/components/shared/Card";
import { Button } from "@/components/shared/Button";
import { Input } from "@/components/shared/Input";
import { Modal, ModalError } from "@/components/shared/Modal";
import { CustomSelect } from "@/components/shared/CustomSelect";
import { SearchBar } from "@/components/dashboard/SearchBar";
import { ApiError } from "@/services/apiClient";
import * as adminApi from "@/services/admin";
import type { AdminUser } from "@/services/admin";
import type { UserRole } from "@/services/me";
import {
  ErrorBanner,
  LoadingRow,
  ROW_CLASS,
  RoleBadge,
  RowMenu,
  StatusBadge,
  TABLE_CLASS,
  TD_CLASS,
  TH_CLASS,
  THEAD_CLASS,
  TemporaryPassword,
  formatDateTime,
} from "./shared";

const ROLE_OPTIONS = [
  { value: "FACULTY", label: "Faculty" },
  { value: "ADMIN", label: "Admin" },
];
const ROLE_FILTER_OPTIONS = [{ value: "", label: "All roles" }, ...ROLE_OPTIONS];
const STATUS_FILTER_OPTIONS = [
  { value: "", label: "All statuses" },
  { value: "active", label: "Active" },
  { value: "inactive", label: "Deactivated" },
];

type Dialog =
  | { kind: "add" }
  | { kind: "edit"; user: AdminUser }
  | { kind: "reset"; user: AdminUser }
  | { kind: "deactivate"; user: AdminUser }
  | { kind: "reactivate"; user: AdminUser }
  | { kind: "delete"; user: AdminUser };

function errorText(err: unknown): string {
  return err instanceof ApiError ? err.message : "Something went wrong. Please try again.";
}

/** Admin panel → Users: everyone who can sign in, and what an admin can do to them. */
export function UsersTab({ currentUserId }: { currentUserId: string }) {
  const [search, setSearch] = useState("");
  const [appliedSearch, setAppliedSearch] = useState("");
  const [role, setRole] = useState("");
  const [status, setStatus] = useState("");
  const [users, setUsers] = useState<AdminUser[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [reloadToken, setReloadToken] = useState(0);
  const reload = () => setReloadToken((token) => token + 1);

  // The open dialog and its form
  const [dialog, setDialog] = useState<Dialog | null>(null);
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [formRole, setFormRole] = useState<UserRole>("FACULTY");
  const [typedEmail, setTypedEmail] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [dialogError, setDialogError] = useState<string | null>(null);
  // Set once a user was created or a password reset: shown once, then gone
  const [issued, setIssued] = useState<{ email: string; password: string } | null>(null);

  // Search as you type, without a request per keystroke
  useEffect(() => {
    const timer = setTimeout(() => setAppliedSearch(search.trim()), 300);
    return () => clearTimeout(timer);
  }, [search]);

  useEffect(() => {
    let ignore = false;
    adminApi
      .listUsers({ search: appliedSearch, role: role as UserRole | "", status: status as "active" | "inactive" | "" })
      .then((rows) => {
        if (ignore) return;
        setUsers(rows);
        setLoadError(null);
      })
      .catch((err) => {
        if (!ignore) setLoadError(errorText(err));
      });
    return () => {
      ignore = true;
    };
  }, [appliedSearch, role, status, reloadToken]);

  const open = (next: Dialog) => {
    setDialog(next);
    setDialogError(null);
    setIssued(null);
    setTypedEmail("");
    setFullName(next.kind === "edit" ? next.user.full_name : "");
    setEmail("");
    setFormRole(next.kind === "edit" ? next.user.role : "FACULTY");
  };

  const close = () => {
    if (submitting) return;
    // Also forgets a temporary password that was being shown
    setDialog(null);
    setIssued(null);
  };

  const run = async (action: () => Promise<unknown>, { keepOpen = false } = {}) => {
    setSubmitting(true);
    setDialogError(null);
    try {
      await action();
      reload();
      if (!keepOpen) setDialog(null);
    } catch (err) {
      setDialogError(errorText(err));
    } finally {
      setSubmitting(false);
    }
  };

  const handleAdd = (e: FormEvent) => {
    e.preventDefault();
    void run(async () => {
      const created = await adminApi.createUser({
        full_name: fullName.trim(), email: email.trim(), role: formRole,
      });
      setIssued({ email: created.user.email, password: created.temporary_password });
    }, { keepOpen: true });
  };

  const handleEdit = (e: FormEvent) => {
    e.preventDefault();
    if (dialog?.kind !== "edit") return;
    const user = dialog.user;
    void run(() => adminApi.updateUser(user.id, { full_name: fullName.trim(), role: formRole }));
  };

  const handleReset = (user: AdminUser) =>
    run(async () => {
      const result = await adminApi.resetUserPassword(user.id);
      setIssued({ email: result.user.email, password: result.temporary_password });
    }, { keepOpen: true });

  const doneButton = (
    <Button type="button" variant="primary" onClick={close}>
      Done
    </Button>
  );
  const cancelButton = (
    <Button type="button" variant="outline" onClick={close} disabled={submitting}>
      Cancel
    </Button>
  );
  const busy = (label: string) => (
    <>
      <Loader2 className="h-4 w-4 animate-spin" />
      {label}
    </>
  );

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center">
        <SearchBar
          id="admin-user-search"
          value={search}
          onChange={setSearch}
          className="w-full lg:flex-1"
          placeholder="Search by name or email..."
          aria-label="Search users"
        />
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
          <CustomSelect options={ROLE_FILTER_OPTIONS} value={role} onChange={setRole} className="sm:w-40" />
          <CustomSelect options={STATUS_FILTER_OPTIONS} value={status} onChange={setStatus} className="sm:w-44" />
          <Button variant="primary" onClick={() => open({ kind: "add" })} className="whitespace-nowrap">
            <UserPlus className="h-4 w-4" />
            Add faculty
          </Button>
        </div>
      </div>

      {loadError && <ErrorBanner>{loadError}</ErrorBanner>}

      <Card className="overflow-hidden">
        {users === null && !loadError ? (
          <LoadingRow label="Loading users..." />
        ) : users && users.length === 0 ? (
          <p className="p-6 text-sm text-muted-foreground">No users match.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className={TABLE_CLASS}>
              <thead className={THEAD_CLASS}>
                <tr>
                  <th className={TH_CLASS}>Name</th>
                  <th className={TH_CLASS}>Email</th>
                  <th className={TH_CLASS}>Role</th>
                  <th className={TH_CLASS}>Status</th>
                  <th className={TH_CLASS}>Courses</th>
                  <th className={TH_CLASS}>Last sign-in</th>
                  <th className={TH_CLASS}>
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/40">
                {(users ?? []).map((user) => {
                  const isSelf = user.id === currentUserId;
                  return (
                    <tr key={user.id} className={ROW_CLASS}>
                      <td className={`${TD_CLASS} font-medium text-foreground`}>
                        {user.full_name || "—"}
                        {isSelf && <span className="ml-2 text-xs font-normal text-muted-foreground">(you)</span>}
                      </td>
                      <td className={`${TD_CLASS} text-muted-foreground`}>{user.email}</td>
                      <td className={TD_CLASS}>
                        <RoleBadge role={user.role} />
                      </td>
                      <td className={TD_CLASS}>
                        <div className="flex flex-wrap items-center gap-1.5">
                          <StatusBadge active={user.is_active} />
                          {user.must_change_password && (
                            <span
                              className="text-xs text-amber-700"
                              title="They have not replaced their temporary password yet"
                            >
                              Temporary password
                            </span>
                          )}
                        </div>
                      </td>
                      <td className={`${TD_CLASS} text-muted-foreground`}>{user.courses_owned}</td>
                      <td className={`${TD_CLASS} whitespace-nowrap text-muted-foreground`}>
                        {user.last_sign_in_at ? formatDateTime(user.last_sign_in_at) : "Never"}
                      </td>
                      <td className={`${TD_CLASS} text-right`}>
                        <RowMenu
                          label={`Actions for ${user.full_name || user.email}`}
                          items={[
                            { label: "Edit", icon: <Pencil className="h-4 w-4" />, onSelect: () => open({ kind: "edit", user }) },
                            {
                              label: "Reset password",
                              icon: <KeyRound className="h-4 w-4" />,
                              onSelect: () => open({ kind: "reset", user }),
                            },
                            user.is_active
                              ? {
                                  label: "Deactivate",
                                  icon: <UserX className="h-4 w-4" />,
                                  onSelect: () => open({ kind: "deactivate", user }),
                                  disabledReason: isSelf ? "You cannot deactivate your own account" : undefined,
                                }
                              : {
                                  label: "Reactivate",
                                  icon: <UserCheck className="h-4 w-4" />,
                                  onSelect: () => open({ kind: "reactivate", user }),
                                },
                            {
                              label: "Delete",
                              icon: <Trash2 className="h-4 w-4" />,
                              danger: true,
                              onSelect: () => open({ kind: "delete", user }),
                              disabledReason: isSelf
                                ? "You cannot delete your own account"
                                : user.courses_owned > 0
                                  ? `Transfer their ${user.courses_owned} course${user.courses_owned === 1 ? "" : "s"} first`
                                  : undefined,
                            },
                          ]}
                        />
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* ─── Add faculty ─── */}
      <Modal
        isOpen={dialog?.kind === "add"}
        onClose={close}
        title="Add Faculty"
        subtitle={issued ? "The account was created" : "They sign in with a temporary password"}
        size="md"
        disableClose={submitting}
        onSubmit={issued ? undefined : handleAdd}
        footer={
          issued ? doneButton : (
            <>
              {cancelButton}
              <Button type="submit" variant="primary" disabled={submitting || !fullName.trim() || !email.trim()}>
                {submitting ? busy("Creating...") : "Create account"}
              </Button>
            </>
          )
        }
      >
        {issued ? (
          <TemporaryPassword email={issued.email} password={issued.password} />
        ) : (
          <>
            {dialogError && <ModalError>{dialogError}</ModalError>}
            <Input
              id="admin-add-name"
              label="Full name"
              required
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="e.g. Priya Sharma"
            />
            <Input
              id="admin-add-email"
              type="email"
              label="Email"
              required
              autoComplete="off"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="name@college.edu"
            />
            <CustomSelect
              label="Role"
              required
              options={ROLE_OPTIONS}
              value={formRole}
              onChange={(value) => setFormRole(value as UserRole)}
            />
          </>
        )}
      </Modal>

      {/* ─── Edit ─── */}
      <Modal
        isOpen={dialog?.kind === "edit"}
        onClose={close}
        title="Edit User"
        subtitle={dialog?.kind === "edit" ? dialog.user.email : undefined}
        size="md"
        disableClose={submitting}
        onSubmit={handleEdit}
        footer={
          <>
            {cancelButton}
            <Button type="submit" variant="primary" disabled={submitting || !fullName.trim()}>
              {submitting ? busy("Saving...") : "Save Changes"}
            </Button>
          </>
        }
      >
        {dialogError && <ModalError>{dialogError}</ModalError>}
        <Input
          id="admin-edit-name"
          label="Full name"
          required
          value={fullName}
          onChange={(e) => setFullName(e.target.value)}
        />
        <CustomSelect
          label="Role"
          required
          options={ROLE_OPTIONS}
          value={formRole}
          onChange={(value) => setFormRole(value as UserRole)}
          disabled={dialog?.kind === "edit" && dialog.user.id === currentUserId}
        />
        {dialog?.kind === "edit" && dialog.user.id === currentUserId && (
          <p className="text-xs text-muted-foreground">You cannot change your own role.</p>
        )}
      </Modal>

      {/* ─── Reset password ─── */}
      <Modal
        isOpen={dialog?.kind === "reset"}
        onClose={close}
        title="Reset Password"
        subtitle={issued ? "The password was reset" : undefined}
        size="sm"
        disableClose={submitting}
        footer={
          issued ? doneButton : (
            <>
              {cancelButton}
              <Button
                type="button"
                variant="primary"
                disabled={submitting}
                onClick={() => dialog?.kind === "reset" && void handleReset(dialog.user)}
              >
                {submitting ? busy("Resetting...") : "Reset password"}
              </Button>
            </>
          )
        }
      >
        {issued ? (
          <TemporaryPassword email={issued.email} password={issued.password} />
        ) : (
          <>
            {dialogError && <ModalError>{dialogError}</ModalError>}
            <p className="text-sm text-gray-600">
              Give{" "}
              <span className="font-semibold text-foreground">
                {dialog?.kind === "reset" ? dialog.user.full_name || dialog.user.email : ""}
              </span>{" "}
              a new temporary password? Their current password stops working, and they must set their
              own when they next sign in.
            </p>
          </>
        )}
      </Modal>

      {/* ─── Deactivate / Reactivate ─── */}
      <Modal
        isOpen={dialog?.kind === "deactivate" || dialog?.kind === "reactivate"}
        onClose={close}
        title={dialog?.kind === "reactivate" ? "Reactivate User" : "Deactivate User"}
        size="sm"
        disableClose={submitting}
        footer={
          <>
            {cancelButton}
            <Button
              type="button"
              variant={dialog?.kind === "reactivate" ? "primary" : "danger"}
              disabled={submitting}
              onClick={() => {
                if (dialog?.kind === "deactivate") {
                  const user = dialog.user;
                  void run(() => adminApi.deactivateUser(user.id));
                } else if (dialog?.kind === "reactivate") {
                  const user = dialog.user;
                  void run(() => adminApi.reactivateUser(user.id));
                }
              }}
            >
              {submitting ? busy("Saving...") : dialog?.kind === "reactivate" ? "Reactivate" : "Deactivate"}
            </Button>
          </>
        }
      >
        {dialogError && <ModalError>{dialogError}</ModalError>}
        {dialog?.kind === "deactivate" && (
          <p className="text-sm text-gray-600">
            <span className="font-semibold text-foreground">{dialog.user.full_name || dialog.user.email}</span>{" "}
            will be signed out and cannot sign in again until reactivated. Their courses and data stay
            as they are.
          </p>
        )}
        {dialog?.kind === "reactivate" && (
          <p className="text-sm text-gray-600">
            <span className="font-semibold text-foreground">{dialog.user.full_name || dialog.user.email}</span>{" "}
            will be able to sign in again.
          </p>
        )}
      </Modal>

      {/* ─── Delete: typed-email confirmation ─── */}
      <Modal
        isOpen={dialog?.kind === "delete"}
        onClose={close}
        title="Delete User"
        subtitle="This cannot be undone"
        size="sm"
        disableClose={submitting}
        footer={
          <>
            {cancelButton}
            <Button
              type="button"
              variant="danger"
              disabled={
                submitting ||
                dialog?.kind !== "delete" ||
                typedEmail.trim().toLowerCase() !== dialog.user.email.toLowerCase()
              }
              onClick={() => {
                if (dialog?.kind !== "delete") return;
                const user = dialog.user;
                void run(() => adminApi.deleteUser(user.id));
              }}
            >
              {submitting ? busy("Deleting...") : (
                <>
                  <Trash2 className="h-4 w-4" />
                  Delete
                </>
              )}
            </Button>
          </>
        }
      >
        {dialogError && <ModalError>{dialogError}</ModalError>}
        {dialog?.kind === "delete" && (
          <>
            <p className="text-sm text-gray-600">
              Delete the account of{" "}
              <span className="font-semibold text-foreground">{dialog.user.full_name || dialog.user.email}</span>?
              They will no longer be able to sign in. What they did stays in the activity log.
            </p>
            <Input
              id="admin-delete-confirm"
              label={`Type "${dialog.user.email}" to confirm`}
              value={typedEmail}
              onChange={(e) => setTypedEmail(e.target.value)}
              placeholder={dialog.user.email}
              autoComplete="off"
            />
          </>
        )}
      </Modal>
    </div>
  );
}
