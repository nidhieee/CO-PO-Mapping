import Link from "next/link";
import { useState, useRef, useEffect } from "react";
import { Card } from "@/components/shared/Card";
import { UsersIcon, MoreVerticalIcon, EditIcon, TrashIcon } from "@/components/icons";
import type { ClassEntry } from "@/types/classes";
import { cn } from "@/lib/utils";

interface ClassCardProps {
  classEntry: ClassEntry;
  courseSlug: string;
  onEdit?: (classEntry: ClassEntry) => void;
  onDelete?: (classEntry: ClassEntry) => void;
}

export function ClassCard({ classEntry, courseSlug, onEdit, onDelete }: ClassCardProps) {
  const {
    class_name,
    class_slug,
    division,
    semester,
    student_strength,
  } = classEntry;

  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handleOutsideClick = (event: MouseEvent) => {
      if (menuOpen && menuRef.current && !menuRef.current.contains(event.target as Node)) {
        setMenuOpen(false);
      }
    };

    const handleEscape = (event: KeyboardEvent) => {
      if (menuOpen && event.key === "Escape") {
        setMenuOpen(false);
      }
    };

    document.addEventListener("mousedown", handleOutsideClick);
    document.addEventListener("keydown", handleEscape);

    return () => {
      document.removeEventListener("mousedown", handleOutsideClick);
      document.removeEventListener("keydown", handleEscape);
    };
  }, [menuOpen]);

  const toggleMenu = (e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setMenuOpen(!menuOpen);
  };

  const handleEdit = (e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setMenuOpen(false);
    if (onEdit) onEdit(classEntry);
  };

  const handleDelete = (e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setMenuOpen(false);
    if (onDelete) onDelete(classEntry);
  };

  return (
    <Card 
      className="group relative h-full flex flex-col transition-all duration-300 shadow-md hover:-translate-y-1 hover:border-[#890000]/60 hover:shadow-xl border border-transparent bg-white"
    >
      <Link
        href={`/${courseSlug}/${class_slug}`}
        className="flex flex-col flex-1 p-5 sm:p-6 focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-primary rounded-xl"
        aria-label={`View class ${class_name}, Division ${division}`}
      >
        {menuOpen && (
          <div className="absolute inset-0 bg-black/20 z-10 rounded-xl transition-opacity pointer-events-none" />
        )}
        {/* Header */}
        <div className="flex items-start justify-between gap-2 relative z-20">
          <div className="flex">
            <span className="inline-flex items-center rounded-md bg-primary/8 px-2.5 py-1 text-xs font-semibold text-primary font-body uppercase tracking-wide h-6">
              SEM-{semester} | DIV {division}
            </span>
          </div>
          
          <div className="relative" ref={menuRef}>
            <button
              onClick={toggleMenu}
              className={cn(
                "p-1.5 rounded-md text-gray-500 hover:text-foreground hover:bg-gray-100 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary cursor-pointer",
                menuOpen ? "bg-gray-100 text-foreground" : ""
              )}
              aria-label="Class options"
              aria-expanded={menuOpen}
            >
              <MoreVerticalIcon className="h-4 w-4" />
            </button>
            
            {menuOpen && (
              <div className="absolute right-0 top-8 z-50 w-40 rounded-lg bg-white shadow-xl border border-gray-200 py-1 font-body animate-fade-in">
                <button
                  onClick={handleEdit}
                  className="w-full flex items-center gap-2 px-3 py-2 text-sm text-gray-700 hover:bg-gray-100 hover:text-foreground transition-colors cursor-pointer text-left"
                >
                  <EditIcon className="h-4 w-4" />
                  Edit Class
                </button>
                <button
                  onClick={handleDelete}
                  className="w-full flex items-center gap-2 px-3 py-2 text-sm text-[#890000] hover:bg-[#890000]/10 transition-colors cursor-pointer text-left"
                >
                  <TrashIcon className="h-4 w-4" />
                  Delete Class
                </button>
              </div>
            )}
          </div>
        </div>

        {/* Title */}
        <h3 className="mt-4 text-lg font-bold text-gray-800 leading-snug line-clamp-2 group-hover:text-primary transition-colors duration-300 font-heading">
          {class_name}
        </h3>

        {/* Meta row */}
        <div className="mt-auto pt-5 flex items-center gap-1.5 text-sm font-medium text-gray-700 font-body">
          <UsersIcon className="h-4 w-4 text-gray-500" />
          <span>
            {student_strength} {student_strength === 1 ? "Student" : "Students"}
          </span>
        </div>
      </Link>
    </Card>
  );
}
