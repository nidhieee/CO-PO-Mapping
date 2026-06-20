import React, { ChangeEvent } from 'react';

interface FileUploadProps {
  label: string;
  accept: string;
  onChange: (file: File | null) => void;
  file: File | null;
}

export default function FileUpload({ label, accept, onChange, file }: FileUploadProps) {
  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files.length > 0) {
      onChange(e.target.files[0]);
    } else {
      onChange(null);
    }
  };

  return (
    <div className="flex flex-col gap-2 p-4 border border-gray-200 rounded-lg shadow-sm bg-white dark:bg-gray-800 dark:border-gray-700">
      <h3 className="text-lg font-semibold text-gray-800 dark:text-gray-100">{label}</h3>
      <div className="flex items-center gap-4">
        <label className="flex items-center justify-center px-4 py-2 bg-blue-50 text-blue-600 dark:bg-blue-900/30 dark:text-blue-400 rounded-md cursor-pointer hover:bg-blue-100 dark:hover:bg-blue-900/50 transition-colors font-medium text-sm">
          <span>Choose File</span>
          <input
            type="file"
            className="hidden"
            accept={accept}
            onChange={handleFileChange}
          />
        </label>
        <span className="text-sm text-gray-500 dark:text-gray-400 max-w-[200px] truncate">
          {file ? file.name : "No file chosen"}
        </span>
      </div>
      <p className="text-xs text-gray-400">Accepted: {accept}</p>
    </div>
  );
}
