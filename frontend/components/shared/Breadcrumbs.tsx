import Link from "next/link";
import { ChevronRight } from "lucide-react";
import React from "react";

interface BreadcrumbItem {
  label: string;
  href?: string;
}

interface BreadcrumbsProps {
  items: BreadcrumbItem[];
}

export function Breadcrumbs({ items }: BreadcrumbsProps) {
  return (
    <nav className="flex items-center text-sm text-muted-foreground whitespace-nowrap overflow-x-auto pb-2 scrollbar-none">
      {items.map((item, index) => {
        const isLast = index === items.length - 1;
        
        return (
          <React.Fragment key={index}>
            {isLast || !item.href ? (
              <span className={`font-medium truncate max-w-[200px] sm:max-w-[300px] ${isLast ? 'text-foreground' : ''}`}>
                {item.label}
              </span>
            ) : (
              <Link 
                href={item.href}
                className="hover:text-foreground transition-colors"
              >
                {item.label}
              </Link>
            )}
            
            {!isLast && (
              <ChevronRight className="h-4 w-4 mx-2 shrink-0" />
            )}
          </React.Fragment>
        );
      })}
    </nav>
  );
}
