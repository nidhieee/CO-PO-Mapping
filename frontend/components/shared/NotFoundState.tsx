import { Book } from "lucide-react";
import { PageHeader } from "@/components/shared/PageHeader";

interface NotFoundStateProps {
  /** e.g. "Course", "Class", "Assessment" */
  what: string;
  /** Where the back button and the last real breadcrumb lead. */
  backHref: string;
  backLabel: string;
}

/** Shown when the slugs in the URL do not point at anything. */
export function NotFoundState({ what, backHref, backLabel }: NotFoundStateProps) {
  return (
    <div className="w-full font-body overflow-visible">
      <div className="w-full space-y-6 sm:space-y-8">
        <section className="mb-8">
          <PageHeader
            title={`${what} Not Found`}
            breadcrumbs={[
              { label: "Dashboard", href: "/dashboard" },
              { label: `${what} Not Found` },
            ]}
            backButton={{ href: backHref, label: backLabel }}
          />
        </section>
        <div className="mt-12 flex flex-col items-center justify-center text-center">
          <div className="mb-4 flex h-16 w-16 items-center justify-center rounded-full bg-border/10">
            <Book className="h-7 w-7 text-border" />
          </div>
          <p className="mt-2 max-w-sm text-sm text-border">
            The requested {what.toLowerCase()} could not be found.
          </p>
        </div>
      </div>
    </div>
  );
}
