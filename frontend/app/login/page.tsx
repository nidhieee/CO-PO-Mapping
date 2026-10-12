"use client";

import { useEffect, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { League_Spartan, Poppins } from "next/font/google";
import { Lock, LogIn, Mail } from "lucide-react";
import { Button } from "@/components/shared/Button";
import { Input } from "@/components/shared/Input";
import { ModalError } from "@/components/shared/Modal";
import { LogoIcon } from "@/components/icons";
import { APP_DESCRIPTION, APP_NAME, FOOTER_TEXT } from "@/constants/dashboard";
import { getSupabase, isSupabaseConfigured, SUPABASE_NOT_CONFIGURED_MESSAGE } from "@/lib/supabase";
import { DASHBOARD_PATH } from "@/lib/routes";
import { cn } from "@/lib/utils";
import "../(teacher)/dashboard/dashboard.css";

const leagueSpartan = League_Spartan({
  subsets: ["latin"],
  variable: "--font-league-spartan",
});

const poppins = Poppins({
  weight: ["400", "500", "600", "700"],
  subsets: ["latin"],
  variable: "--font-poppins",
});

/** What to tell the user for a failed sign-in (Supabase's own wording is not shown). */
function signInErrorMessage(error: { message?: string; status?: number }): string {
  const message = (error.message || "").toLowerCase();
  if (message.includes("invalid login credentials")) return "Incorrect email or password.";
  if (message.includes("email not confirmed")) {
    return "This account's email is not confirmed yet. Contact the Admin.";
  }
  if (error.status === 429) return "Too many attempts. Wait a minute and try again.";
  if (!error.status || message.includes("fetch")) {
    return "Could not reach the sign-in service. Check your connection and try again.";
  }
  return "Could not sign in. Please try again.";
}

export default function LoginPage() {
  const router = useRouter();
  const configured = isSupabaseConfigured();
  const [checking, setChecking] = useState(configured);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fieldErrors, setFieldErrors] = useState<{ email?: string; password?: string }>({});
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  // Someone already signed in has no business here
  useEffect(() => {
    if (!configured) return;
    let cancelled = false;
    getSupabase()
      .auth.getSession()
      .then(({ data }) => {
        if (cancelled) return;
        if (data.session) router.replace(DASHBOARD_PATH);
        else setChecking(false);
      })
      .catch(() => {
        if (!cancelled) setChecking(false);
      });
    return () => {
      cancelled = true;
    };
  }, [configured, router]);

  const handleSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (submitting || !configured) return;

    const trimmedEmail = email.trim();
    const errors: { email?: string; password?: string } = {};
    if (!trimmedEmail) errors.email = "Enter your email address.";
    else if (!/^\S+@\S+\.\S+$/.test(trimmedEmail)) errors.email = "Enter a valid email address.";
    if (!password) errors.password = "Enter your password.";
    setFieldErrors(errors);
    setError(null);
    if (errors.email || errors.password) return;

    setSubmitting(true);
    try {
      const { error: signInError } = await getSupabase().auth.signInWithPassword({
        email: trimmedEmail,
        password,
      });
      if (signInError) {
        setError(signInErrorMessage(signInError));
        setSubmitting(false);
        return;
      }
      // Stays "Signing in..." until the dashboard takes over
      router.replace(DASHBOARD_PATH);
    } catch {
      setError("Could not reach the sign-in service. Check your connection and try again.");
      setSubmitting(false);
    }
  };

  return (
    <main
      className={cn(
        "flex min-h-screen flex-1 flex-col items-center justify-center bg-[#F3F4F6] px-4 py-10 font-body",
        leagueSpartan.variable,
        poppins.variable
      )}
    >
      {checking ? (
        <div className="animate-pulse-slow" role="status" aria-label="Loading">
          <LogoIcon width={56} height={56} />
        </div>
      ) : (
        <div className="w-[min(95vw,440px)] animate-fade-in motion-reduce:animate-none">
          <div className="overflow-hidden rounded-2xl border border-border/40 bg-white shadow-sm">
            <div className="flex flex-col items-center gap-3 bg-gradient-to-r from-primary-deep via-primary to-primary-bright px-6 py-8 text-center">
              <LogoIcon width={48} height={48} fill="#ffffff" stroke="var(--color-primary)" />
              <div>
                <h1 className="text-2xl font-bold font-heading text-white">{APP_NAME}</h1>
                <p className="mt-1 text-xs text-white/80">{APP_DESCRIPTION}</p>
              </div>
            </div>

            <form onSubmit={handleSubmit} noValidate className="space-y-4 p-6">
              <div>
                <h2 className="text-lg font-semibold font-heading text-foreground">Sign in</h2>
                <p className="mt-0.5 text-sm text-gray-500">Use your faculty account to continue.</p>
              </div>

              {!configured && <ModalError>{SUPABASE_NOT_CONFIGURED_MESSAGE}</ModalError>}
              {error && <ModalError>{error}</ModalError>}

              <Input
                id="email"
                type="email"
                label="Email"
                required
                autoComplete="email"
                autoFocus
                placeholder="name@college.edu"
                icon={<Mail className="h-4 w-4" />}
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                error={fieldErrors.email}
                disabled={submitting || !configured}
              />
              <Input
                id="password"
                type="password"
                label="Password"
                required
                autoComplete="current-password"
                placeholder="Your password"
                icon={<Lock className="h-4 w-4" />}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                error={fieldErrors.password}
                disabled={submitting || !configured}
              />

              <Button type="submit" variant="primary" className="w-full" disabled={submitting || !configured}>
                <LogIn className="h-4 w-4" />
                {submitting ? "Signing in..." : "Sign in"}
              </Button>

              <p className="text-center text-xs text-gray-500">
                Forgot your password or need an account? Contact the Admin.
              </p>
            </form>
          </div>
          <p className="mt-6 text-center text-xs text-gray-500">{FOOTER_TEXT}</p>
        </div>
      )}
    </main>
  );
}
