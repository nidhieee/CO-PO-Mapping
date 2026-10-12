import { LayoutContainer } from "@/components/shared/LayoutContainer";
import { cn } from "@/lib/utils";
import { LogoIcon } from "@/components/icons";
import { APP_NAME, APP_DESCRIPTION } from "@/constants/dashboard";

export function Footer() {
  const year = new Date().getFullYear();

  return (
    <footer className="border-t font-body w-full max-w-none bg-gradient-to-r from-primary-deep via-primary to-primary-bright border-transparent text-white">
      <LayoutContainer className="py-8">
        <div className="flex flex-col items-center gap-3 text-center sm:flex-row sm:justify-between sm:text-left">
          <div className="flex items-center gap-2">
            <LogoIcon 
              width={24} 
              height={24} 
              fill="#ffffff" 
              stroke="var(--color-primary)" 
            />
            <span className="text-sm font-medium text-white">
              {APP_NAME}
            </span>
          </div>
          <p className="text-xs max-w-xs sm:max-w-none text-white/80">
            {APP_DESCRIPTION}
          </p>
        </div>
        <div className="mt-4 border-t pt-4 text-center border-white/20">
          <p className="text-xs text-white/80">
            © {year} {APP_NAME}. All rights reserved.
          </p>
        </div>
      </LayoutContainer>
    </footer>
  );
}
