"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { FileText, Search, ArrowRight } from "lucide-react";
import { formatOrdinalSemester } from "@/lib/format";
import { apiFetch, type ApiPaper } from "@/lib/api";

export function PapersDirectoryClient() {
  const [papers, setPapers] = useState<ApiPaper[]>([]);
  const [loading, setLoading] = useState(true);
  const [apiError, setApiError] = useState<string | null>(null);

  const [searchQuery, setSearchQuery] = useState("");
  const [branchFilter, setBranchFilter] = useState("");
  const [semesterFilter, setSemesterFilter] = useState("");
  const [examTypeFilter, setExamTypeFilter] = useState("");
  const [yearFilter, setYearFilter] = useState("");

  const [reloadTick, setReloadTick] = useState(0);

  useEffect(() => {
    let active = true;
    apiFetch<ApiPaper[]>("/api/papers")
      .then((apiPapers) => {
        if (!active) return;
        setPapers(apiPapers);
        setApiError(null);
      })
      .catch((err) => {
        if (!active) return;
        setApiError(
          err instanceof Error
            ? err.message
            : "Unable to load question papers from the backend."
        );
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [reloadTick]);

  function handleRetry() {
    setLoading(true);
    setApiError(null);
    setReloadTick((t) => t + 1);
  }

  const branches = useMemo(() => {
    return Array.from(new Set(papers.map((p) => p.branch_code))).sort();
  }, [papers]);

  const semesters = useMemo(() => {
    return Array.from(new Set(papers.map((p) => p.semester_number))).sort(
      (a, b) => a - b
    );
  }, [papers]);

  const examTypes = useMemo(() => {
    return Array.from(new Set(papers.map((p) => p.exam_type))).sort();
  }, [papers]);

  const years = useMemo(() => {
    return Array.from(new Set(papers.map((p) => p.exam_year))).sort(
      (a, b) => b - a
    );
  }, [papers]);

  const filteredPapers = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    return papers.filter((paper) => {
      const matchesQuery =
        !query ||
        paper.subject_code.toLowerCase().includes(query) ||
        paper.subject_name.toLowerCase().includes(query) ||
        paper.branch_code.toLowerCase().includes(query) ||
        String(paper.exam_year).includes(query);

      if (!matchesQuery) return false;
      if (branchFilter && paper.branch_code !== branchFilter) return false;
      if (semesterFilter && paper.semester_number !== Number(semesterFilter))
        return false;
      if (examTypeFilter && paper.exam_type !== examTypeFilter) return false;
      if (yearFilter && paper.exam_year !== Number(yearFilter)) return false;

      return true;
    });
  }, [
    papers,
    searchQuery,
    branchFilter,
    semesterFilter,
    examTypeFilter,
    yearFilter,
  ]);

  return (
    <main className="flex-1 w-full max-w-[1200px] mx-auto px-4 sm:px-6 py-8">
      <div className="pb-6 border-b border-outline-variant flex flex-col sm:flex-row sm:items-end sm:justify-between gap-4">
        <div>
          <h1 className="text-headline-md text-on-surface">
            MAKAUT B.Tech Question Papers
          </h1>
          <p className="text-body-md text-on-surface-variant mt-1">
            Original papers with preserved branch, semester, examination type, and extracted questions.
          </p>
        </div>
        <span className="text-label-md bg-secondary-container text-on-secondary-fixed-variant px-3 py-1 rounded-lg tabular-nums self-start sm:self-auto">
          {filteredPapers.length}{" "}
          {filteredPapers.length === 1 ? "Paper" : "Papers"}
        </span>
      </div>

      {/* Search & Strict Academic Filters */}
      <section
        aria-label="Filter Question Papers"
        className="mt-6 p-4 bg-surface-container-lowest border border-outline-variant rounded-xl space-y-4"
      >
        <div className="relative">
          <Search
            className="w-4 h-4 text-on-surface-variant absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none"
            aria-hidden="true"
          />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Filter by paper code, subject name, branch, or year..."
            aria-label="Filter by paper code, subject name, branch, or year"
            className="w-full h-10 pl-10 pr-4 bg-surface-container-lowest border border-outline-variant rounded-xl text-body-md text-on-surface placeholder:text-on-surface-variant focus:outline-none focus:border-primary-container focus:ring-1 focus:ring-primary-container"
          />
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-3">
          <div>
            <label
              htmlFor="papers-branch"
              className="block text-label-sm text-on-surface-variant mb-1"
            >
              Original Branch
            </label>
            <select
              id="papers-branch"
              value={branchFilter}
              onChange={(e) => setBranchFilter(e.target.value)}
              className="w-full h-9 px-2.5 bg-surface-container-lowest border border-outline-variant rounded-xl text-body-sm text-on-surface focus:outline-none focus:border-primary-container focus:ring-1 focus:ring-primary-container"
            >
              <option value="">All Branches</option>
              {branches.map((b) => (
                <option key={b} value={b}>
                  {b}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="papers-semester"
              className="block text-label-sm text-on-surface-variant mb-1"
            >
              Original Semester
            </label>
            <select
              id="papers-semester"
              value={semesterFilter}
              onChange={(e) => setSemesterFilter(e.target.value)}
              className="w-full h-9 px-2.5 bg-surface-container-lowest border border-outline-variant rounded-xl text-body-sm text-on-surface focus:outline-none focus:border-primary-container focus:ring-1 focus:ring-primary-container"
            >
              <option value="">All Semesters</option>
              {semesters.map((s) => (
                <option key={s} value={String(s)}>
                  {formatOrdinalSemester(s)}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="papers-exam-type"
              className="block text-label-sm text-on-surface-variant mb-1"
            >
              Exam Type
            </label>
            <select
              id="papers-exam-type"
              value={examTypeFilter}
              onChange={(e) => setExamTypeFilter(e.target.value)}
              className="w-full h-9 px-2.5 bg-surface-container-lowest border border-outline-variant rounded-xl text-body-sm text-on-surface focus:outline-none focus:border-primary-container focus:ring-1 focus:ring-primary-container"
            >
              <option value="">All Exam Types</option>
              {examTypes.map((type) => (
                <option key={type} value={type}>
                  {type}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="papers-year"
              className="block text-label-sm text-on-surface-variant mb-1"
            >
              Exam Year
            </label>
            <select
              id="papers-year"
              value={yearFilter}
              onChange={(e) => setYearFilter(e.target.value)}
              className="w-full h-9 px-2.5 bg-surface-container-lowest border border-outline-variant rounded-xl text-body-sm text-on-surface focus:outline-none focus:border-primary-container focus:ring-1 focus:ring-primary-container"
            >
              <option value="">All Years</option>
              {years.map((y) => (
                <option key={y} value={String(y)}>
                  {y}
                </option>
              ))}
            </select>
          </div>
        </div>
      </section>

      {/* Papers List */}
      <section aria-label="Stored Question Papers" className="mt-6">
        {loading ? (
          <div className="h-40 bg-surface-container-lowest border border-outline-variant rounded-xl animate-pulse" />
        ) : apiError ? (
          <div className="bg-surface-container-lowest border border-outline-variant rounded-xl p-10 text-center space-y-3">
            <p className="text-label-lg text-on-surface">
              Unable to reach the Vidyapeethh backend
            </p>
            <p className="text-body-sm text-on-surface-variant">{apiError}</p>
            <button
              type="button"
              onClick={handleRetry}
              className="px-4 py-2 rounded-xl bg-primary-container text-on-primary text-label-md hover:bg-primary"
            >
              Retry
            </button>
          </div>
        ) : filteredPapers.length === 0 ? (
          <div className="bg-surface-container-lowest border border-outline-variant rounded-xl p-10 text-center space-y-2">
            <p className="text-label-lg text-on-surface">
              {papers.length === 0
                ? "No published question papers yet"
                : "No question papers match these filters"}
            </p>
            <p className="text-body-sm text-on-surface-variant">
              {papers.length === 0
                ? "Upload and publish real MAKAUT question papers from the Admin Dashboard."
                : "Clear one or more filters to view stored MAKAUT papers."}
            </p>
            {papers.length === 0 && (
              <div className="pt-2">
                <Link
                  href="/admin"
                  className="inline-flex items-center px-4 py-2 rounded-xl bg-primary-container text-on-primary text-label-md hover:bg-primary transition-colors"
                >
                  Open Admin Dashboard
                </Link>
              </div>
            )}
          </div>
        ) : (
          <div className="bg-surface-container-lowest border border-outline-variant rounded-xl divide-y divide-outline-variant overflow-hidden">
            {filteredPapers.map((paper) => (
              <Link
                key={paper.id}
                href={`/papers/${paper.id}`}
                className="group flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 p-5 hover:bg-surface-container-low transition-colors duration-150 focus:outline-none focus:ring-2 focus:ring-inset focus:ring-primary"
              >
                <div className="space-y-1.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="px-2 py-0.5 rounded-lg bg-primary-fixed text-on-primary-fixed-variant text-label-sm tabular-nums">
                      {paper.subject_code}
                    </span>
                    <h2 className="text-headline-sm text-on-surface group-hover:text-primary transition-colors">
                      {paper.subject_name}
                    </h2>
                  </div>

                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-body-sm text-on-surface-variant tabular-nums">
                    <span>Branch: {paper.branch_code}</span>
                    <span aria-hidden="true" className="text-outline-variant">
                      •
                    </span>
                    <span>
                      Semester: {formatOrdinalSemester(paper.semester_number)}
                    </span>
                    <span aria-hidden="true" className="text-outline-variant">
                      •
                    </span>
                    <span>Exam: {paper.exam_type}</span>
                    <span aria-hidden="true" className="text-outline-variant">
                      •
                    </span>
                    <span>Year: {paper.exam_year}</span>
                    {paper.page_count && (
                      <>
                        <span aria-hidden="true" className="text-outline-variant">
                          •
                        </span>
                        <span>{paper.page_count} Pages</span>
                      </>
                    )}
                  </div>
                </div>

                <div className="flex items-center gap-3 shrink-0">
                  <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-surface-container-low text-on-secondary-container text-label-md tabular-nums border border-outline-variant/60">
                    <FileText className="w-3.5 h-3.5" aria-hidden="true" />
                    Original PDF
                  </span>
                  <span className="inline-flex items-center gap-1 text-label-md text-primary">
                    Open Paper
                    <ArrowRight
                      className="w-4 h-4 group-hover:translate-x-0.5 transition-transform"
                      aria-hidden="true"
                    />
                  </span>
                </div>
              </Link>
            ))}
          </div>
        )}
      </section>
    </main>
  );
}
