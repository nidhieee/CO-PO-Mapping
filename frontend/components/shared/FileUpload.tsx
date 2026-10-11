import React, { ChangeEvent, useState, DragEvent, useRef } from 'react';
import { UploadCloud, FileText, X, RefreshCw } from 'lucide-react';
import { cn } from '@/lib/utils';
import { Button } from '@/components/shared/Button';

interface FileUploadProps {
  label: string;
  required?: boolean;
  accept: string;
  onChange: (file: File | null) => void;
  file: File | null;
  className?: string;
  error?: string;
  theme?: 'red' | 'slate';
  title?: string;
  description?: string;
  /** Shown next to the file size, e.g. "Not extracted yet" for a file that is only selected */
  statusLabel?: string;
  /** Label of the button that picks a different file */
  replaceLabel?: string;
}

export default function FileUpload({ 
  label, 
  required, 
  accept, 
  onChange, 
  file, 
  className, 
  error,
  theme = 'red',
  title = "Click to upload or drag & drop your Course Policy (PDF) here.",
  description = "Accepted format: PDF (.pdf)",
  statusLabel,
  replaceLabel = "Replace"
}: FileUploadProps) {
  const [isDragging, setIsDragging] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleDragOver = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragging(true);
  };

  const handleDragLeave = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragging(false);
  };

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragging(false);
    
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      const droppedFile = e.dataTransfer.files[0];
      onChange(droppedFile);
    }
  };

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files.length > 0) {
      onChange(e.target.files[0]);
    }
  };

  const handleRemove = (e: React.MouseEvent) => {
    e.stopPropagation();
    onChange(null);
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  };

  const handleReplace = (e: React.MouseEvent) => {
    e.stopPropagation();
    fileInputRef.current?.click();
  };

  const formatSize = (bytes: number) => {
    if (bytes === 0) return '0 Bytes';
    const k = 1024;
    const sizes = ['Bytes', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
  };

  const themeClasses = {
    red: {
      activeBorder: "border-[#890000]",
      activeBg: "bg-[#890000]/10",
      idleBorder: "border-[#890000]/40",
      idleBg: "bg-[#890000]/5",
      hoverBg: "hover:bg-[#890000]/10",
      hoverBorder: "hover:border-[#890000]/60",
      icon: "text-[#1e293b]",
      btnText: "text-[#890000]",
      btnBorder: "border-[#890000]/20",
      btnHover: "hover:bg-[#890000]/5",
      successBorder: "border-[#890000]/20"
    },
    slate: {
      activeBorder: "border-[#1e293b]",
      activeBg: "bg-[#1e293b]/10",
      idleBorder: "border-[#1e293b]/40",
      idleBg: "bg-[#1e293b]/5",
      hoverBg: "hover:bg-[#1e293b]/10",
      hoverBorder: "hover:border-[#1e293b]/60",
      icon: "text-[#1e293b]",
      btnText: "text-[#1e293b]",
      btnBorder: "border-[#1e293b]/20",
      btnHover: "hover:bg-[#1e293b]/5",
      successBorder: "border-[#1e293b]/20"
    }
  };

  const currentTheme = themeClasses[theme];

  return (
    <div className={cn("w-full", className)}>
      {label && (
        <label className="mb-1.5 block text-sm font-medium text-foreground">
          {label}
          {required && <span className="text-[#890000] ml-1 text-[13px] align-top">*</span>}
        </label>
      )}
      
      {!file ? (
        <div
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onDrop={handleDrop}
          onClick={() => fileInputRef.current?.click()}
          className={cn(
            "relative flex flex-col items-center justify-center p-8 text-center",
            "rounded-lg border-2 border-dashed transition-all duration-200 cursor-pointer",
            isDragging 
              ? `${currentTheme.activeBorder} ${currentTheme.activeBg} scale-[1.02]` 
              : `${currentTheme.idleBorder} ${currentTheme.idleBg} ${currentTheme.hoverBg} ${currentTheme.hoverBorder}`,
            error && !isDragging ? "border-red-400 bg-red-50/50" : ""
          )}
        >
          <input
            ref={fileInputRef}
            type="file"
            className="hidden"
            accept={accept}
            onChange={handleFileChange}
          />
          <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-white shadow-sm border border-[#1e293b]/10">
            <UploadCloud className={cn("h-6 w-6", currentTheme.icon)} />
          </div>
          <p className="mb-1 text-sm font-medium text-gray-700">
            {title}
          </p>
          <p className="text-xs text-gray-500">
            {description}
          </p>
        </div>
      ) : (
        <div className={cn("flex items-center justify-between p-4 rounded-lg border bg-white shadow-sm transition-all duration-200 hover:shadow-md", currentTheme.successBorder)}>
          <div className="flex items-center gap-3 overflow-hidden">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-[#1e293b]/10">
              <FileText className="h-5 w-5 text-[#1e293b]" />
            </div>
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-medium text-gray-900" title={file.name}>
                {file.name}
              </p>
              <p className="text-xs text-gray-500">
                {formatSize(file.size)}
                {statusLabel && (
                  <span className="ml-2 font-medium text-amber-700">· {statusLabel}</span>
                )}
              </p>
            </div>
          </div>
          
          <div className="flex items-center gap-2 shrink-0 ml-4">
            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={handleReplace}
              className={cn("h-8 px-3 text-xs", currentTheme.btnText, currentTheme.btnBorder, currentTheme.btnHover)}
            >
              <RefreshCw className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">{replaceLabel}</span>
            </Button>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={handleRemove}
              className="text-gray-500 hover:bg-red-50 hover:text-red-600 h-8 w-8 p-0"
              aria-label="Remove file"
            >
              <X className="h-4 w-4" />
            </Button>
          </div>
          <input
            ref={fileInputRef}
            type="file"
            className="hidden"
            accept={accept}
            onChange={handleFileChange}
          />
        </div>
      )}
    </div>
  );
}
