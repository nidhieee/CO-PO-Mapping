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
        icon={<SearchIcon className="h-5 w-5 text-gray-500" />}
        aria-label="Search courses"
        className="bg-white border-gray-300 shadow-sm focus:border-[#890000] focus:ring-2 focus:ring-[#890000]/30 placeholder:text-gray-500 font-body"
      />
    </div>
  );
}
