"use client";

import { useState } from "react";
import FileUpload from "@/components/FileUpload";

export default function Home() {
  const [cpFile, setCpFile] = useState<File | null>(null);
  const [qpFile, setQpFile] = useState<File | null>(null);
  const [marksFile, setMarksFile] = useState<File | null>(null);
  const [loading, setLoading] = useState(false);
  const [results, setResults] = useState<{
    cp_data?: any;
    qp_data?: any;
    marks_data?: any;
  } | null>(null);

  const handleExtract = async () => {
    if (!cpFile && !qpFile && !marksFile) {
      alert("Please select at least one file to extract.");
      return;
    }

    setLoading(true);
    setResults(null);

    const formData = new FormData();
    if (cpFile) formData.append("cp_file", cpFile);
    if (qpFile) formData.append("qp_file", qpFile);
    if (marksFile) formData.append("marks_file", marksFile);

    try {
      const response = await fetch("http://127.0.0.1:8000/extract", {
        method: "POST",
        body: formData,
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      const data = await response.json();
      setResults(data);
    } catch (error) {
      console.error("Extraction failed:", error);
      alert("Extraction failed. Make sure the backend is running.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900 p-8 font-[family-name:var(--font-geist-sans)]">
      <div className="max-w-4xl mx-auto space-y-8">
        <header className="text-center space-y-2">
          <h1 className="text-3xl font-bold text-gray-900 dark:text-white">Version 2 - Attainment-Oriented Parser</h1>
          <p className="text-gray-500 dark:text-gray-400">Upload your Course Plan, Question Paper, and Marks Excel files below to test attainment data extraction.</p>
        </header>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          <FileUpload
            label="Course Plan Upload"
            accept=".pdf,.docx"
            file={cpFile}
            onChange={setCpFile}
          />
          <FileUpload
            label="Question Paper Upload"
            accept=".pdf,.docx"
            file={qpFile}
            onChange={setQpFile}
          />
          <FileUpload
            label="Marks Excel Upload"
            accept=".xlsx"
            file={marksFile}
            onChange={setMarksFile}
          />
        </div>

        <div className="flex justify-center">
          <button
            onClick={handleExtract}
            disabled={loading}
            className="px-8 py-3 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white font-semibold rounded-lg shadow-md transition-colors"
          >
            {loading ? "Extracting..." : "Extract Documents"}
          </button>
        </div>

        {results && (
          <div className="space-y-6 mt-12">
            <h2 className="text-2xl font-bold text-gray-900 dark:text-white border-b pb-2">Extraction Results</h2>
            
            {results.cp_data && (
              <div className="bg-white dark:bg-gray-800 p-6 rounded-lg shadow-sm border border-gray-200 dark:border-gray-700">
                <h3 className="text-lg font-semibold text-gray-800 dark:text-gray-100 mb-4">CP Extracted Output</h3>
                <pre className="bg-gray-100 dark:bg-gray-900 p-4 rounded text-sm overflow-auto max-h-[500px] text-gray-800 dark:text-gray-200">
                  {JSON.stringify(results.cp_data, null, 2)}
                </pre>
              </div>
            )}

            {results.qp_data && (
              <div className="bg-white dark:bg-gray-800 p-6 rounded-lg shadow-sm border border-gray-200 dark:border-gray-700">
                <h3 className="text-lg font-semibold text-gray-800 dark:text-gray-100 mb-4">QP Extracted Output</h3>
                <pre className="bg-gray-100 dark:bg-gray-900 p-4 rounded text-sm overflow-auto max-h-[500px] text-gray-800 dark:text-gray-200">
                  {JSON.stringify(results.qp_data, null, 2)}
                </pre>
              </div>
            )}

            {results.marks_data && (
              <div className="bg-white dark:bg-gray-800 p-6 rounded-lg shadow-sm border border-gray-200 dark:border-gray-700">
                <h3 className="text-lg font-semibold text-gray-800 dark:text-gray-100 mb-4">Marks Extracted Output</h3>
                <pre className="bg-gray-100 dark:bg-gray-900 p-4 rounded text-sm overflow-auto max-h-[500px] text-gray-800 dark:text-gray-200">
                  {JSON.stringify(results.marks_data, null, 2)}
                </pre>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
