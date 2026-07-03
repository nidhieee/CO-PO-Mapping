import { Input } from "@/components/shared/Input";
import { SearchIcon } from "@/components/icons";
import { SEARCH_PLACEHOLDER } from "@/constants/dashboard";

interface SearchBarProps {
  value: string;
  onChange: (value: string) => void;
}

export function SearchBar({ value, onChange }: SearchBarProps) {
  return (
    <div className="w-full max-w-md">
      <Input
        id="course-search"
        type="search"
        placeholder={SEARCH_PLACEHOLDER}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        icon={<SearchIcon className="h-5 w-5" />}
        aria-label="Search courses"
      />
    </div>
  );
}
