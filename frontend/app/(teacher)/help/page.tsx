"use client";

import { useMemo, useState } from "react";
import { ChevronDown, Search } from "lucide-react";
import { PageHeader } from "@/components/shared/PageHeader";
import { Card } from "@/components/shared/Card";
import { Input } from "@/components/shared/Input";
import { cn } from "@/lib/utils";
import { DASHBOARD_PATH, PROFILE_PATH } from "@/lib/routes";
import { FAQ_SECTIONS } from "@/constants/faq";

export default function HelpPage() {
  const [query, setQuery] = useState("");
  // The open question, as "section title / question"
  const [openKey, setOpenKey] = useState<string | null>(null);

  const sections = useMemo(() => {
    const words = query.trim().toLowerCase().split(/\s+/).filter(Boolean);
    if (words.length === 0) return FAQ_SECTIONS;
    return FAQ_SECTIONS.map((section) => ({
      ...section,
      items: section.items.filter((item) => {
        const text = `${section.title} ${item.question} ${item.answer}`.toLowerCase();
        return words.every((word) => text.includes(word));
      }),
    })).filter((section) => section.items.length > 0);
  }, [query]);

  return (
    <div className="animate-fade-in max-w-[720px] mx-auto space-y-6">
      <section>
        <PageHeader
          title="Help & FAQ"
          subtitle="Short answers about how the app works."
          breadcrumbs={[
            { label: "Dashboard", href: DASHBOARD_PATH },
            { label: "Profile", href: PROFILE_PATH },
            { label: "Help" },
          ]}
          backButton={{ href: PROFILE_PATH, label: "Back to Profile" }}
        />
      </section>

      <Input
          id="faq-search"
          type="search"
          placeholder="Search the questions..."
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          icon={<Search className="h-4 w-4" />}
          aria-label="Search the frequently asked questions"
        />

        {sections.length === 0 ? (
          <Card className="p-6 text-sm text-gray-600">
            No questions match &ldquo;{query.trim()}&rdquo;. Try a different word.
          </Card>
        ) : (
          sections.map((section) => (
            <section key={section.title} aria-label={section.title}>
              <h2 className="mb-3 text-lg font-semibold text-foreground font-heading">
                {section.title}
              </h2>
              <Card className="divide-y divide-border/30 overflow-hidden">
                {section.items.map((item) => {
                  const key = `${section.title} / ${item.question}`;
                  const isOpen = openKey === key;
                  return (
                    <div key={key}>
                      <button
                        type="button"
                        onClick={() => setOpenKey(isOpen ? null : key)}
                        aria-expanded={isOpen}
                        className="flex w-full items-center justify-between gap-4 px-5 py-4 text-left text-sm font-medium text-foreground transition-colors hover:bg-secondary-bg cursor-pointer"
                      >
                        <span>{item.question}</span>
                        <ChevronDown
                          className={cn(
                            "h-4 w-4 shrink-0 text-primary transition-transform duration-200",
                            isOpen && "rotate-180"
                          )}
                        />
                      </button>
                      {isOpen && (
                        <p className="px-5 pb-4 text-sm leading-relaxed text-gray-600">
                          {item.answer}
                        </p>
                      )}
                    </div>
                  );
                })}
              </Card>
            </section>
          ))
        )}
    </div>
  );
}
