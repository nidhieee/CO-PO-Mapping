"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import { AlertCircle, AlertTriangle, Check, ChevronRight, CircleHelp, KeyRound, LogOut, ShieldCheck } from "lucide-react";
import { PageHeader } from "@/components/shared/PageHeader";
import { Card } from "@/components/shared/Card";
import { Button } from "@/components/shared/Button";
import { Input } from "@/components/shared/Input";
import { Modal } from "@/components/shared/Modal";
import { Avatar } from "@/components/shared/Avatar";
import { useAuth } from "@/components/providers/AuthProvider";
import { useData } from "@/components/providers/DataProvider";
import { ROLE_LABELS, confirmPasswordChanged } from "@/services/me";
import { changePassword } from "@/services/session";
import { ADMIN_PATH, DASHBOARD_PATH, HELP_PATH } from "@/lib/routes";

const MIN_PASSWORD_LENGTH = 8;

function formatMemberSince(iso: string): string {
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return "—";
  return parsed.toLocaleDateString("en-US", { year: "numeric", month: "long", day: "numeric" });
}

export default function ProfilePage() {
  const { user, signOut, refreshUser } = useAuth();
  const { reload: reloadData } = useData();
  // Signed in with a temporary password from an admin: a new one is required
  // before anything else in the app can be used (AuthProvider enforces it)
  const mustSetPassword = user.must_change_password;

  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [passwordError, setPasswordError] = useState<string | null>(null);
  const [confirmError, setConfirmError] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [confirmFailed, setConfirmFailed] = useState(false);

  const [signOutOpen, setSignOutOpen] = useState(false);
  const [signingOut, setSigningOut] = useState(false);

  const handleChangePassword = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setSaved(false);
    setSaveError(null);

    const tooShort = password.length < MIN_PASSWORD_LENGTH;
    const mismatch = password !== confirmPassword;
    setPasswordError(tooShort ? `Use at least ${MIN_PASSWORD_LENGTH} characters.` : null);
    setConfirmError(mismatch ? "The two passwords do not match." : null);
    if (tooShort || mismatch) return;

    setSaving(true);
    try {
      await changePassword(password);
      setPassword("");
      setConfirmPassword("");
      setSaved(true);
      // Supabase accepted the new password: the rest of the app opens up
      if (mustSetPassword) await confirmNewPassword();
    } catch (err) {
      setSaveError(err instanceof Error ? err.message : "Could not change the password.");
    } finally {
      setSaving(false);
    }
  };

  // The new password is saved in Supabase; the backend still has to hear it.
  // Kept apart from changing the password, so a hiccup here never asks the
  // user to change it a second time.
  const confirmNewPassword = async () => {
    setConfirming(true);
    try {
      await confirmPasswordChanged();
      setConfirmFailed(false);
      await refreshUser();
      // Until now the backend refused everything but /me: load the app's data
      reloadData();
    } catch {
      setConfirmFailed(true);
    } finally {
      setConfirming(false);
    }
  };

  const handleSignOut = async () => {
    setSigningOut(true);
    try {
      // Goes to /login; this page unmounts with the session
      await signOut();
    } catch {
      setSigningOut(false);
      setSignOutOpen(false);
    }
  };

  const details = [
    { label: "Name", value: user.full_name || "—" },
    { label: "Email", value: user.email },
    { label: "Role", value: ROLE_LABELS[user.role] || user.role },
    { label: "Member since", value: formatMemberSince(user.created_at) },
  ];

  return (
    <div className="animate-fade-in max-w-[720px] mx-auto space-y-6">
      <section>
        <PageHeader
          title="Profile"
          subtitle="Your account details."
          breadcrumbs={
            mustSetPassword ? [{ label: "Profile" }] : [{ label: "Dashboard", href: DASHBOARD_PATH }, { label: "Profile" }]
          }
          backButton={mustSetPassword ? undefined : { href: DASHBOARD_PATH, label: "Back to Dashboard" }}
        />
      </section>

      {mustSetPassword && (
        <div
          role="alert"
          className="flex items-start gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800"
        >
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" />
          <div>
            <p className="font-semibold">Set a new password to continue</p>
            <p className="mt-0.5">
              You signed in with a temporary password. Choose your own below; the rest of the app
              opens once it is saved.
            </p>
          </div>
        </div>
      )}

      {/* Account details */}
      <Card className="p-6">
        <div className="flex flex-col gap-6 sm:flex-row sm:items-center">
          <Avatar name={user.full_name || user.email} size="lg" className="bg-accent-blue text-white" />
          <dl className="grid flex-1 grid-cols-1 gap-x-8 gap-y-4 sm:grid-cols-2">
            {details.map((detail) => (
              <div key={detail.label} className="min-w-0">
                <dt className="text-xs font-medium uppercase tracking-wide text-gray-500">
                  {detail.label}
                </dt>
                <dd className="mt-1 truncate text-sm font-semibold text-foreground" title={detail.value}>
                  {detail.value}
                </dd>
              </div>
            ))}
          </dl>
        </div>
      </Card>

      {/* Change password */}
      <Card className="p-6">
        <div className="mb-4 flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-primary/10 text-primary">
            <KeyRound className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-base font-semibold text-foreground">
              {mustSetPassword ? "Set a new password" : "Change password"}
              {mustSetPassword && <span className="ml-1 text-primary">*</span>}
            </h2>
            <p className="text-xs text-gray-500">
              Use at least {MIN_PASSWORD_LENGTH} characters. You stay signed in on this device.
            </p>
          </div>
        </div>

        <form onSubmit={handleChangePassword} className="space-y-4" noValidate>
          <Input
            id="new-password"
            type="password"
            label="New password"
            autoComplete="new-password"
            value={password}
            onChange={(e) => {
              setPassword(e.target.value);
              setPasswordError(null);
              setSaved(false);
            }}
            error={passwordError || undefined}
            required
          />
          <Input
            id="confirm-password"
            type="password"
            label="Confirm new password"
            autoComplete="new-password"
            value={confirmPassword}
            onChange={(e) => {
              setConfirmPassword(e.target.value);
              setConfirmError(null);
              setSaved(false);
            }}
            error={confirmError || undefined}
            required
          />

          {confirmFailed && (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800" role="alert">
              <span>Your new password is saved, but the app could not finish unlocking. Try again.</span>
              <Button type="button" variant="outline" size="sm" onClick={() => void confirmNewPassword()} disabled={confirming} className="bg-white">
                {confirming ? "Continuing..." : "Continue"}
              </Button>
            </div>
          )}

          {saveError && (
            <div className="flex items-center gap-2 rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700" role="alert">
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>{saveError}</span>
            </div>
          )}

          <div className="flex items-center justify-end gap-3">
            {saved && (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-verified-bg px-2.5 py-1 text-xs font-semibold text-verified" role="status">
                <Check className="h-3.5 w-3.5" />
                Password updated
              </span>
            )}
            <Button type="submit" variant="primary" disabled={saving || !password || !confirmPassword}>
              {saving ? "Updating..." : mustSetPassword ? "Set password" : "Update password"}
            </Button>
          </div>
        </form>
      </Card>

      {/* Admin panel link card: admins only */}
      {user.role === "ADMIN" && !mustSetPassword && (
        <Card hoverable className="overflow-hidden transition-all duration-200 hover:border-accent-blue">
          <Link
            href={ADMIN_PATH}
            className="flex items-center justify-between gap-4 px-6 py-4 text-sm font-medium text-foreground transition-colors hover:bg-secondary-bg"
          >
            <span className="flex items-center gap-3">
              <ShieldCheck className="h-5 w-5 text-accent-blue" />
              Admin panel
            </span>
            <ChevronRight className="h-4 w-4 text-gray-400" />
          </Link>
        </Card>
      )}

      {/* Help & FAQ link card */}
      {!mustSetPassword && (
        <Card hoverable className="overflow-hidden transition-all duration-200 hover:border-accent-blue">
          <Link
            href={HELP_PATH}
            className="flex items-center justify-between gap-4 px-6 py-4 text-sm font-medium text-foreground transition-colors hover:bg-secondary-bg"
          >
            <span className="flex items-center gap-3">
              <CircleHelp className="h-5 w-5 text-accent-blue" />
              Help &amp; FAQ
            </span>
            <ChevronRight className="h-4 w-4 text-gray-400" />
          </Link>
        </Card>
      )}

      {/* Sign out */}
      <Card className="p-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <p className="text-sm text-gray-600">Signed in as {user.email}</p>
          <Button variant="secondary" onClick={() => setSignOutOpen(true)}>
            <LogOut className="h-4 w-4" />
            Sign out
          </Button>
        </div>
      </Card>

      {/* Sign-out confirmation */}
      <Modal
        isOpen={signOutOpen}
        onClose={() => setSignOutOpen(false)}
        title="Sign Out"
        size="sm"
        disableClose={signingOut}
        footer={
          <>
            <Button type="button" variant="outline" onClick={() => setSignOutOpen(false)} disabled={signingOut}>
              Cancel
            </Button>
            <Button type="button" variant="primary" onClick={handleSignOut} disabled={signingOut}>
              {signingOut ? "Signing out..." : "Yes, Sign Out"}
            </Button>
          </>
        }
      >
        <div className="flex items-start gap-3 text-sm text-gray-600">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-primary" />
          <span>
            Are you sure you want to sign out? You will need to log back in to access your classes
            and assessments.
          </span>
        </div>
      </Modal>
    </div>
  );
}
