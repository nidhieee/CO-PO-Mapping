import { useRouter } from "next/navigation";
import { ArrowLeft } from "lucide-react";

interface BackButtonProps {
  fallbackHref: string;
}

export function BackButton({ fallbackHref }: BackButtonProps) {
  const router = useRouter();

  const handleBack = () => {
    // Attempt to go back, but in a real app this can be tricky to detect if it's external.
    // For now we do back(), but Next.js app router doesn't give us a direct way to check history length
    // inside the client component trivially without window.history.
    if (typeof window !== "undefined" && window.history.length > 2) {
      router.back();
    } else {
      router.push(fallbackHref);
    }
  };

  return (
    <button
      onClick={handleBack}
      className="inline-flex items-center text-sm font-medium text-muted-foreground hover:text-primary transition-colors cursor-pointer"
    >
      <ArrowLeft className="mr-2 h-4 w-4" />
      Back to Classes
    </button>
  );
}
