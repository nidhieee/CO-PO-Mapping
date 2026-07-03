import { Search } from "lucide-react";
import { Input } from "@/components/shared/Input";

interface SearchBarProps {
  value: string;
  onChange: (value: string) => void;
}

export function SearchBar({ value, onChange }: SearchBarProps) {
  return (
    <div className="w-full sm:max-w-xs">
      <Input
        id="class-search"
        type="search"
        placeholder="Search classes..."
        value={value}
        onChange={(e) => onChange(e.target.value)}
        icon={<Search className="h-4 w-4" />}
        aria-label="Search classes by name, division, or branch"
      />
    </div>
  );
}
