import React from "react";
import { BackButton } from "@/components/classes/BackButton";
import { Breadcrumbs } from "@/components/shared/Breadcrumbs";

interface PageHeaderProps {
  title: string | React.ReactNode;
  subtitle?: string | React.ReactNode;
  breadcrumbs: { label: string; href?: string }[];
  backButton?: {
    href: string;
    label?: string;
  };
  action?: React.ReactNode;
}

export function PageHeader({
  title,
  subtitle,
  breadcrumbs,
  backButton,
  action,
}: PageHeaderProps) {
  return (
    <div className="flex flex-col gap-4">
      {/* Breadcrumb Navigation */}
      {breadcrumbs.length > 0 && (
        <Breadcrumbs items={breadcrumbs} />
      )}

      {/* Main Header Area */}
      <div className="flex items-center gap-6">
        {backButton && (
          <BackButton href={backButton.href} label={backButton.label} />
        )}
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl sm:text-3xl font-bold text-foreground font-heading flex items-center gap-3 leading-tight">
            {title}
          </h1>
          {subtitle && (
            <p className="text-sm text-muted-foreground sm:text-base">
              {subtitle}
            </p>
          )}
        </div>
        {action && (
          <div className="ml-auto flex items-center gap-3">
            {action}
          </div>
        )}
      </div>
    </div>
  );
}
