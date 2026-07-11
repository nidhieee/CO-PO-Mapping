import { BackButton } from "@/components/classes/BackButton";
import { ChevronRight } from "lucide-react";
import Link from "next/link";

interface WorkspaceHeaderProps {
  courseName: string;
  courseSlug: string;
  className: string;
  classSlug: string;
  assessmentName: string;
  assessmentType: string;
}

export function WorkspaceHeader({
  courseName,
  courseSlug,
  className,
  classSlug,
  assessmentName,
  assessmentType,
}: WorkspaceHeaderProps) {
  return (
    <div className="flex flex-col gap-4">
      {/* Breadcrumb Navigation */}
      <nav className="flex items-center text-sm text-muted-foreground whitespace-nowrap overflow-x-auto pb-2 scrollbar-none">
        <Link 
          href={`/${courseSlug}`}
          className="hover:text-foreground transition-colors"
        >
          {courseName}
        </Link>
        <ChevronRight className="h-4 w-4 mx-2 shrink-0" />
        <Link 
          href={`/${courseSlug}/${classSlug}`}
          className="hover:text-foreground transition-colors"
        >
          {className}
        </Link>
        <ChevronRight className="h-4 w-4 mx-2 shrink-0" />
        <span className="text-foreground font-medium truncate max-w-[200px] sm:max-w-[300px]">
          {assessmentName}
        </span>
      </nav>

      {/* Main Header Area */}
      <div className="flex items-center gap-6">
        <BackButton href={`/${courseSlug}/${classSlug}`} label={`Back to ${className}`} />
        <div className="flex flex-col">
          <h1 className="text-2xl sm:text-3xl font-bold text-foreground font-heading flex items-center gap-3">
            {assessmentName}
            <span className="inline-flex items-center rounded-full bg-[#890000]/10 px-2.5 py-0.5 text-xs font-semibold text-[#890000] border border-[#890000]/20 hidden sm:inline-flex">
              {assessmentType}
            </span>
          </h1>
        </div>
      </div>
    </div>
  );
}
