import { LogoIcon } from "@/components/icons";
import { APP_NAME, APP_DESCRIPTION } from "@/constants/dashboard";

export function Footer() {
  const year = new Date().getFullYear();

  return (
    <footer className="border-t border-border/20 bg-secondary-bg/50">
      <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
        <div className="flex flex-col items-center gap-3 text-center sm:flex-row sm:justify-between sm:text-left">
          <div className="flex items-center gap-2">
            <LogoIcon width={24} height={24} />
            <span className="text-sm font-medium text-foreground">
              {APP_NAME}
            </span>
          </div>
          <p className="text-xs text-border max-w-xs sm:max-w-none">
            {APP_DESCRIPTION}
          </p>
        </div>
        <div className="mt-4 border-t border-border/15 pt-4 text-center">
          <p className="text-xs text-border">
            © {year} {APP_NAME}. All rights reserved.
          </p>
        </div>
      </div>
    </footer>
  );
}
