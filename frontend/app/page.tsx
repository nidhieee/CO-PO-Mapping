"use client";

import { useState } from "react";
import FileUpload from "@/components/FileUpload";

interface ValidationResult {
  valid?: boolean;
  score?: number;
  errors?: string[];
  status?: string;
  error?: string;
}

interface COAttainment {
  co: string;
  attainment_pct: number;
}

interface AttainmentResult {
  cp_validation: ValidationResult;
  qp_validation: ValidationResult;
  marks_validation: ValidationResult;
  co_attainment: COAttainment[];
}

export default function Home() {
  const [cpFile, setCpFile] = useState<File | null>(null);
  const [qpFile, setQpFile] = useState<File | null>(null);
  const [marksFile, setMarksFile] = useState<File | null>(null);
  const [loading, setLoading] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [results, setResults] = useState<AttainmentResult | null>(null);

  const allFilesSelected = cpFile && qpFile && marksFile;

  const handleFindAttainment = async () => {
    if (!cpFile || !qpFile || !marksFile) {
      alert("Please upload all three files: Course Plan, Question Paper, and Marks Excel.");
      return;
    }

    if (!cpFile.name.toLowerCase().endsWith('.pdf')) {
      alert("Only PDF files are allowed for Course Policy.");
      return;
    }

    if (!qpFile.name.toLowerCase().endsWith('.pdf')) {
      alert("Only PDF files are allowed for Question Paper.");
      return;
    }

    if (!marksFile.name.toLowerCase().endsWith('.xlsx') && !marksFile.name.toLowerCase().endsWith('.xls')) {
      alert("Only Excel (.xlsx or .xls) files are allowed for Student Marks.");
      return;
    }

    setLoading(true);
    setResults(null);

    const formData = new FormData();
    formData.append("cp_file", cpFile);
    formData.append("qp_file", qpFile);
    formData.append("marks_file", marksFile);

    try {
      const response = await fetch("http://127.0.0.1:8000/attainment", {
        method: "POST",
        body: formData,
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      const data: AttainmentResult = await response.json();
      setResults(data);
    } catch (error) {
      console.error("Attainment processing failed:", error);
      alert("Processing failed. Make sure the backend is running.");
    } finally {
      setLoading(false);
    }
  };

  const handleDownloadReport = async () => {
    setDownloading(true);

    try {
      const response = await fetch("http://127.0.0.1:8000/attainment/report", {
        method: "GET",
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "Attainment_Report.xlsx";
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      window.URL.revokeObjectURL(url);
    } catch (error) {
      console.error("Report download failed:", error);
      alert("Report download failed. Make sure the backend is running.");
    } finally {
      setDownloading(false);
    }
  };

  const getStatusBadge = (validation: ValidationResult, label: string) => {
    const isValid = validation.valid ?? validation.status === "success";
    const score = validation.score;

    return (
      <div
        className={`flex items-center justify-between p-4 rounded-lg border ${
          isValid
            ? "bg-green-50 border-green-200 dark:bg-green-900/20 dark:border-green-800"
            : "bg-red-50 border-red-200 dark:bg-red-900/20 dark:border-red-800"
        }`}
      >
        <div className="flex items-center gap-3">
          <span className="text-2xl">{isValid ? "✅" : "❌"}</span>
          <div>
            <p className="font-semibold text-gray-800 dark:text-gray-100">{label}</p>
            {score !== undefined && (
              <p className="text-sm text-gray-500 dark:text-gray-400">
                Score: {score}/100
              </p>
            )}
          </div>
        </div>
        <span
          className={`px-3 py-1 rounded-full text-sm font-bold ${
            isValid
              ? "bg-green-100 text-green-700 dark:bg-green-800 dark:text-green-200"
              : "bg-red-100 text-red-700 dark:bg-red-800 dark:text-red-200"
          }`}
        >
          {isValid ? "PASS" : "FAIL"}
        </span>
      </div>
    );
  };

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900 p-8 font-[family-name:var(--font-geist-sans)]">
      <div className="max-w-4xl mx-auto space-y-8">
        <header className="text-center space-y-2">
          <h1 className="text-3xl font-bold text-gray-900 dark:text-white">
            CO-PO Attainment System
          </h1>
          <p className="text-gray-500 dark:text-gray-400">
            Upload your Course Plan, Question Paper, and Marks Excel files to compute CO attainment.
          </p>
        </header>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          <FileUpload
            label="Course Plan Upload"
            accept=".pdf"
            file={cpFile}
            onChange={setCpFile}
          />
          <FileUpload
            label="Question Paper Upload"
            accept=".pdf"
            file={qpFile}
            onChange={setQpFile}
          />
          <FileUpload
            label="Marks Excel Upload"
            accept=".xlsx,.xls"
            file={marksFile}
            onChange={setMarksFile}
          />
        </div>

        <div className="flex justify-center">
          <button
            onClick={handleFindAttainment}
            disabled={loading || !allFilesSelected}
            className="px-8 py-3 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 disabled:cursor-not-allowed text-white font-semibold rounded-lg shadow-md transition-colors"
          >
            {loading ? "Processing..." : "Find Attainment"}
          </button>
        </div>

        {results && (
          <div className="space-y-6 mt-12">
            {/* ── Validation Status ─────────────────────────────── */}
            <h2 className="text-2xl font-bold text-gray-900 dark:text-white border-b pb-2">
              Validation Status
            </h2>

            <div className="space-y-3">
              {getStatusBadge(results.cp_validation, "CP Validation")}
              {getStatusBadge(results.qp_validation, "QP Validation")}
              {getStatusBadge(results.marks_validation, "Marks Validation")}
            </div>

            {/* ── Validation Errors (if any) ────────────────────── */}
            {(
              (results.cp_validation.errors && results.cp_validation.errors.length > 0) ||
              (results.qp_validation.errors && results.qp_validation.errors.length > 0) ||
              (results.marks_validation.error)
            ) && (
              <div className="bg-yellow-50 dark:bg-yellow-900/20 border border-yellow-200 dark:border-yellow-800 p-4 rounded-lg">
                <h3 className="font-semibold text-yellow-800 dark:text-yellow-200 mb-2">
                  ⚠️ Validation Issues
                </h3>
                <ul className="list-disc list-inside text-sm text-yellow-700 dark:text-yellow-300 space-y-1">
                  {results.cp_validation.errors?.map((err, i) => (
                    <li key={`cp-${i}`}>CP: {err}</li>
                  ))}
                  {results.qp_validation.errors?.map((err, i) => (
                    <li key={`qp-${i}`}>QP: {err}</li>
                  ))}
                  {results.marks_validation.error && (
                    <li>Marks: {results.marks_validation.error}</li>
                  )}
                </ul>
              </div>
            )}

            {/* ── CO Attainment Table ───────────────────────────── */}
            {results.co_attainment && results.co_attainment.length > 0 && (
              <div className="bg-white dark:bg-gray-800 p-6 rounded-lg shadow-sm border border-gray-200 dark:border-gray-700">
                <h3 className="text-lg font-semibold text-gray-800 dark:text-gray-100 mb-4">
                  CO Attainment
                </h3>
                <table className="w-full text-left border-collapse">
                  <thead>
                    <tr className="bg-gray-100 dark:bg-gray-700">
                      <th className="px-4 py-2 border border-gray-200 dark:border-gray-600 font-semibold text-gray-700 dark:text-gray-200">
                        CO
                      </th>
                      <th className="px-4 py-2 border border-gray-200 dark:border-gray-600 font-semibold text-gray-700 dark:text-gray-200">
                        Attainment (%)
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {results.co_attainment.map((entry, i) => (
                      <tr key={i} className="hover:bg-gray-50 dark:hover:bg-gray-700/50">
                        <td className="px-4 py-2 border border-gray-200 dark:border-gray-600 font-medium text-gray-800 dark:text-gray-200">
                          {entry.co}
                        </td>
                        <td className="px-4 py-2 border border-gray-200 dark:border-gray-600 text-gray-700 dark:text-gray-300">
                          {entry.attainment_pct}%
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {/* ── Download Report Button ────────────────────────── */}
            <div className="flex justify-center pt-4">
              <button
                onClick={handleDownloadReport}
                disabled={downloading}
                className="px-8 py-3 bg-green-600 hover:bg-green-700 disabled:bg-green-400 text-white font-semibold rounded-lg shadow-md transition-colors flex items-center gap-2"
              >
                {downloading ? (
                  "Generating Report..."
                ) : (
                  <>
                    <span>📥</span> Download Attainment Report
                  </>
                )}
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

