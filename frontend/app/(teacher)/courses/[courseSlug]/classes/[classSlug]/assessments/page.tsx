import Link from "next/link";
import {
  PLACEHOLDER_PAGE_TITLE,
  PLACEHOLDER_PAGE_DESCRIPTION,
} from "@/constants/dashboard";
import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Assessments",
};

export default async function AssessmentsPage({
  params,
}: {
  params: Promise<{ courseSlug: string; classSlug: string }>;
}) {
  const { courseSlug, classSlug } = await params;

  return (
    <div className="mx-auto flex min-h-[60vh] max-w-7xl flex-col items-center justify-center px-4 py-16 text-center sm:px-6 lg:px-8">
      <div className="mb-6 flex h-20 w-20 items-center justify-center rounded-2xl bg-primary/8">
        <span className="text-3xl">📝</span>
      </div>
      <h1 className="text-2xl font-bold text-foreground">
        {PLACEHOLDER_PAGE_TITLE}
      </h1>
      <p className="mt-2 max-w-md text-sm text-border">
        {PLACEHOLDER_PAGE_DESCRIPTION}
      </p>
      <p className="mt-4 text-xs text-border/70">
        Assessments for class{" "}
        <code className="font-mono text-primary">{classSlug}</code> in{" "}
        <code className="font-mono text-primary">{courseSlug}</code>
      </p>
      <Link
        href="/dashboard"
        className="mt-6 inline-flex items-center gap-1 text-sm font-medium text-primary transition-colors hover:text-primary/80 focus-visible:outline-2 focus-visible:outline-primary rounded"
      >
        ← Back to Dashboard
      </Link>
    </div>
  );
}
