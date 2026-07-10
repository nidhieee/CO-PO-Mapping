import { Input } from "@/components/shared/Input";
import { SearchIcon } from "@/components/icons";
import { SEARCH_PLACEHOLDER } from "@/constants/dashboard";

interface SearchBarProps {
  value: string;
  onChange: (value: string) => void;
  className?: string;
  placeholder?: string;
  id?: string;
  "aria-label"?: string;
}

export function SearchBar({ value, onChange, className, placeholder, id, "aria-label": ariaLabel }: SearchBarProps) {
  return (
    <div className={className || "w-full max-w-md"}>
      <Input
        id={id || "course-search"}
        type="search"
        placeholder={placeholder || SEARCH_PLACEHOLDER}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        icon={<SearchIcon className="h-5 w-5 text-gray-500" />}
        aria-label={ariaLabel || "Search courses"}
        className="bg-white border-[#890000]/40 shadow-sm focus:border-[#890000] focus:ring-0 focus:ring-offset-0 focus:outline-none !outline-none !ring-0 placeholder:text-gray-500 font-body"
      />
    </div>
  );
}
