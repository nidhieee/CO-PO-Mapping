"use client";

import { createContext, Fragment, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { usePathname, useRouter } from "next/navigation";
import { AlertCircle } from "lucide-react";
import { Button } from "@/components/shared/Button";
import { DashboardLoader } from "@/components/dashboard/DashboardLoader";
import { getSupabase, isSupabaseConfigured } from "@/lib/supabase";
import { LOGIN_PATH, PROFILE_PATH } from "@/lib/routes";
import { ApiError } from "@/services/apiClient";
import { getMe, type CurrentUser } from "@/services/me";
import { signOut as endSession } from "@/services/session";

interface AuthContextType {
  /** The signed-in user, from GET /api/v1/me. */
  user: CurrentUser;
  /** Ends the session and goes to /login. */
  signOut: () => Promise<void>;
  /** Reads the user again (e.g. after they replaced a temporary password). */
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | null>(null);

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
}

type AuthState =
  | { status: "loading" }
  | { status: "ready"; user: CurrentUser }
  | { status: "error"; message: string };

/**
 * The route guard for every signed-in page, and the source of the current
 * user. Children render only while someone is signed in; without a session
 * the browser goes to /login.
 *
 * A user who still has a temporary password (`must_change_password`) is
 * kept on /profile, where the "Set a new password" form is: every other
 * page sends them back there until it is done.
 *
 * Children are mounted per user (keyed by the user's id) and unmounted on
 * sign-out, so the data they hold — DataProvider's courses, classes and
 * assessments — is thrown away with the session and never shown to the
 * next person who signs in.
 */
export function AuthProvider({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [state, setState] = useState<AuthState>({ status: "loading" });
  const userIdRef = useRef<string | null>(null);

  const loadUser = useCallback(async () => {
    try {
      const user = await getMe();
      userIdRef.current = user.id;
      setState({ status: "ready", user });
    } catch (err) {
      // A refused session (401) is already on its way to /login (apiClient)
      if (err instanceof ApiError && err.status === 401) return;
      userIdRef.current = null;
      setState({
        status: "error",
        message: err instanceof ApiError ? err.message : "Could not load your account.",
      });
    }
  }, []);

  useEffect(() => {
    if (!isSupabaseConfigured()) {
      router.replace(LOGIN_PATH);
      return;
    }
    let cancelled = false;
    const supabase = getSupabase();

    supabase.auth.getSession().then(({ data }) => {
      if (cancelled) return;
      if (data.session) void loadUser();
      else router.replace(LOGIN_PATH);
    });

    const { data: listener } = supabase.auth.onAuthStateChange((event, session) => {
      if (cancelled) return;
      if (event === "SIGNED_OUT" || !session) {
        // Also fires when the user signs out in another tab
        userIdRef.current = null;
        setState({ status: "loading" });
        router.replace(LOGIN_PATH);
      } else if (userIdRef.current && session.user.id !== userIdRef.current) {
        // Another account signed in (in another tab): drop this one's data first
        userIdRef.current = null;
        setState({ status: "loading" });
        // Not awaited inside the callback: Supabase holds its auth lock here
        setTimeout(() => void loadUser(), 0);
      }
    });

    return () => {
      cancelled = true;
      listener.subscription.unsubscribe();
    };
  }, [router, loadUser]);

  const signOut = useCallback(async () => {
    await endSession();
    userIdRef.current = null;
    setState({ status: "loading" });
    router.replace(LOGIN_PATH);
  }, [router]);

  // First sign-in with a temporary password: nothing but the profile page
  const mustSetPassword =
    state.status === "ready" && state.user.must_change_password && pathname !== PROFILE_PATH;
  useEffect(() => {
    if (mustSetPassword) router.replace(PROFILE_PATH);
  }, [mustSetPassword, router]);

  if (state.status === "loading") {
    return <DashboardLoader />;
  }

  if (state.status === "error") {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center gap-4 bg-[#F3F4F6] px-4 text-center font-body">
        <div className="flex h-14 w-14 items-center justify-center rounded-full bg-primary/10 text-primary">
          <AlertCircle className="h-7 w-7" />
        </div>
        <p className="max-w-sm text-sm text-gray-600" role="alert">{state.message}</p>
        <div className="flex gap-3">
          <Button
            variant="outline"
            onClick={() => {
              setState({ status: "loading" });
              void loadUser();
            }}
          >
            Try again
          </Button>
          <Button variant="primary" onClick={() => void signOut()}>
            Sign out
          </Button>
        </div>
      </div>
    );
  }

  return (
    <AuthContext.Provider value={{ user: state.user, signOut, refreshUser: loadUser }}>
      <Fragment key={state.user.id}>{mustSetPassword ? <DashboardLoader /> : children}</Fragment>
    </AuthContext.Provider>
  );
}
