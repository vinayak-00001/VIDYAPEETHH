"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { FileText, Search } from "lucide-react";
import { MAKAUT_BRANCHES, formatOrdinalSemester } from "@/lib/format";
import {
  apiFetch,
  type ApiBranch,
  type ApiExplorerQuestion,
  type ApiPaper,
  type ApiSubject,
} from "@/lib/api";

type DiscoveryMode = "topic" | "strict";

export function SubjectDiscoveryClient() {
  const [subjects, setSubjects] = useState<ApiSubject[]>([]);
  const [papers, setPapers] = useState<ApiPaper[]>([]);
  const [branches, setBranches] = useState<string[]>([...MAKAUT_BRANCHES]);
  const [loading, setLoading] = useState(true);
  const [apiError, setApiError] = useState<string | null>(null);
  const [liveQuestionHits, setLiveQuestionHits] = useState<ApiExplorerQuestion[]>([]);

  const [searchQuery, setSearchQuery] = useState("");
  const [mode, setMode] = useState<DiscoveryMode>("topic");
  const [branchFilter, setBranchFilter] = useState("");
  const [semesterFilter, setSemesterFilter] = useState("");
  const [subjectFilter, setSubjectFilter] = useState("");
  const [examTypeFilter, setExamTypeFilter] = useState("");
  const [yearFilter, setYearFilter] = useState("");

  const [reloadTick, setReloadTick] = useState(0);

  useEffect(() => {
    let active = true;
    Promise.all([
      apiFetch<ApiBranch[]>("/api/branches"),
      apiFetch<ApiSubject[]>("/api/subjects"),
      apiFetch<ApiPaper[]>("/api/papers"),
    ])
      .then(([apiBranches, apiSubjects, apiPapers]) => {
        if (!active) return;
        setBranches(apiBranches.map((b) => b.code));
        setSubjects(apiSubjects);
        setPapers(apiPapers);
        setApiError(null);
      })
      .catch((err) => {
        if (!active) return;
        setApiError(
          err instanceof Error
            ? err.message
            : "Unable to connect to the Vidyapeethh API server."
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

  useEffect(() => {
    const trimmed = searchQuery.trim();
    if (trimmed.length < 2) return;
    let active = true;
    const timer = setTimeout(async () => {
      try {
        const params = new URLSearchParams({ q: trimmed });
        if (mode === "strict") {
          if (branchFilter) params.set("branch", branchFilter);
          if (semesterFilter) params.set("semester", semesterFilter);
          if (subjectFilter) params.set("subject_code", subjectFilter);
          if (examTypeFilter) params.set("exam_type", examTypeFilter);
          if (yearFilter) params.set("exam_year", yearFilter);
        }
        const hits = await apiFetch<ApiExplorerQuestion[]>(
          `/api/questions/search?${params.toString()}`
        );
        if (active) setLiveQuestionHits(hits.slice(0, 5));
      } catch {
        if (active) setLiveQuestionHits([]);
      }
    }, 200);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [
    searchQuery,
    mode,
    branchFilter,
    semesterFilter,
    subjectFilter,
    examTypeFilter,
    yearFilter,
  ]);

  const availableBranches = useMemo(() => {
    const set = new Set<string>(branches);
    subjects.forEach((s) => s.offerings.forEach((o) => set.add(o.branch_code)));
    return Array.from(set);
  }, [branches, subjects]);

  const availableYears = useMemo(() => {
    const set = new Set<number>();
    papers.forEach((p) => set.add(p.exam_year));
    return Array.from(set).sort((a, b) => b - a);
  }, [papers]);

  const availableExamTypes = useMemo(() => {
    const set = new Set<string>(["End Sem", "Mid Sem", "Supplementary"]);
    papers.forEach((p) => set.add(p.exam_type));
    return Array.from(set).sort();
  }, [papers]);

  const matchingQuestionHits = useMemo(() => {
    if (searchQuery.trim().length < 2) return [];
    return liveQuestionHits;
  }, [searchQuery, liveQuestionHits]);

  const filteredSubjects = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    const matchedSubjectIdsFromQuestions = new Set(
      matchingQuestionHits.map((q) => q.paper_id)
    );

    return subjects.filter((subject) => {
      const offeringsText = subject.offerings
        .map((o) => `${o.branch_code} Sem ${o.semester_number}`)
        .join(", ")
        .toLowerCase();

      const hasQuestionMatch = papers.some(
        (p) =>
          p.subject_id === subject.id &&
          matchedSubjectIdsFromQuestions.has(p.id)
      );

      const matchesSearch =
        !query ||
        subject.official_code.toLowerCase().includes(query) ||
        subject.official_name.toLowerCase().includes(query) ||
        offeringsText.includes(query) ||
        hasQuestionMatch;

      if (!matchesSearch) return false;
      if (mode === "topic") return true;

      if (subjectFilter && subject.official_code !== subjectFilter) {
        return false;
      }

      if (branchFilter || semesterFilter) {
        const semNumber = semesterFilter ? Number(semesterFilter) : null;
        const hasMatchingOffering = subject.offerings.some((o) => {
          const branchOk = !branchFilter || o.branch_code === branchFilter;
          const semOk = semNumber === null || o.semester_number === semNumber;
          return branchOk && semOk;
        });
        if (!hasMatchingOffering) return false;
      }

      if (examTypeFilter || yearFilter) {
        const yearNum = yearFilter ? Number(yearFilter) : null;
        const hasMatchingPaper = papers.some((p) => {
          if (p.subject_id !== subject.id && p.subject_code !== subject.official_code)
            return false;
          const branchOk = !branchFilter || p.branch_code === branchFilter;
          const semOk =
            !semesterFilter || p.semester_number === Number(semesterFilter);
          const examOk = !examTypeFilter || p.exam_type === examTypeFilter;
          const yearOk = yearNum === null || p.exam_year === yearNum;
          return branchOk && semOk && examOk && yearOk;
        });
        if (!hasMatchingPaper) return false;
      }

      return true;
    });
  }, [
    subjects,
    papers,
    matchingQuestionHits,
    searchQuery,
    mode,
    branchFilter,
    semesterFilter,
    subjectFilter,
    examTypeFilter,
    yearFilter,
  ]);

  function resetStrictFilters() {
    setBranchFilter("");
    setSemesterFilter("");
    setSubjectFilter("");
    setExamTypeFilter("");
    setYearFilter("");
  }

  function buildSubjectHref(code: string): string {
    if (mode !== "strict") return `/subjects/${code}`;
    const params = new URLSearchParams();
    params.set("mode", "strict");
    if (branchFilter) params.set("branch", branchFilter);
    if (semesterFilter) params.set("semester", semesterFilter);
    const qs = params.toString();
    return qs ? `/subjects/${code}?${qs}` : `/subjects/${code}`;
  }

  return (
    <main className="flex-1 w-full max-w-[1200px] mx-auto px-4 sm:px-6 py-8 sm:py-12">
      {/* Search & Discovery Mode Controls */}
      <section
        aria-label="Subject Search and Discovery"
        className="max-w-3xl mx-auto mb-10"
      >
        <div className="relative">
          <Search
            className="w-5 h-5 absolute left-4 top-1/2 -translate-y-1/2 text-on-surface-variant pointer-events-none"
            aria-hidden="true"
          />
          <input
            id="subject-search"
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search by subject code, subject name, or question keyword..."
            aria-label="Search by subject code, subject name, or question keyword"
            className="w-full h-12 pl-12 pr-4 bg-surface-container-lowest border border-outline-variant rounded-xl text-body-md text-on-surface placeholder:text-on-surface-variant focus:outline-none focus:border-primary-container focus:ring-2 focus:ring-primary-container/20 transition-colors"
          />
        </div>

        {/* Discovery Mode Toggle */}
        <div className="mt-4 flex flex-col items-center">
          <div
            role="tablist"
            aria-label="Discovery Mode"
            className="inline-flex p-1 bg-surface-container-low border border-outline-variant rounded-xl"
          >
            <button
              type="button"
              role="tab"
              aria-selected={mode === "topic"}
              onClick={() => setMode("topic")}
              className={
                mode === "topic"
                  ? "px-4 py-1.5 rounded-lg text-label-lg bg-surface-container-lowest text-primary border border-outline-variant transition-colors focus:outline-none focus:ring-2 focus:ring-primary focus:ring-offset-1"
                  : "px-4 py-1.5 rounded-lg text-label-lg text-on-surface-variant hover:text-on-surface border border-transparent transition-colors focus:outline-none focus:ring-2 focus:ring-primary focus:ring-offset-1"
              }
            >
              Topic Discovery (Default)
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={mode === "strict"}
              onClick={() => setMode("strict")}
              className={
                mode === "strict"
                  ? "px-4 py-1.5 rounded-lg text-label-lg bg-surface-container-lowest text-primary border border-outline-variant transition-colors focus:outline-none focus:ring-2 focus:ring-primary focus:ring-offset-1"
                  : "px-4 py-1.5 rounded-lg text-label-lg text-on-surface-variant hover:text-on-surface border border-transparent transition-colors focus:outline-none focus:ring-2 focus:ring-primary focus:ring-offset-1"
              }
            >
              Strict Academic Filter
            </button>
          </div>

          {mode === "topic" ? (
            <p className="mt-3 text-body-sm text-on-surface-variant text-center">
              Discover relevant questions across branches &amp; semesters by syllabus topic.
            </p>
          ) : (
            <div className="w-full mt-4 p-4 bg-surface-container-lowest border border-outline-variant rounded-xl">
              <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-5 gap-3">
                <div>
                  <label
                    htmlFor="filter-branch"
                    className="block text-label-sm text-on-surface-variant mb-1"
                  >
                    Branch
                  </label>
                  <select
                    id="filter-branch"
                    value={branchFilter}
                    onChange={(e) => setBranchFilter(e.target.value)}
                    className="w-full h-9 px-2.5 bg-surface-container-lowest border border-outline-variant rounded-xl text-body-sm text-on-surface focus:outline-none focus:border-primary-container focus:ring-1 focus:ring-primary-container"
                  >
                    <option value="">All Branches</option>
                    {availableBranches.map((branch) => (
                      <option key={branch} value={branch}>
                        {branch}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label
                    htmlFor="filter-semester"
                    className="block text-label-sm text-on-surface-variant mb-1"
                  >
                    Semester
                  </label>
                  <select
                    id="filter-semester"
                    value={semesterFilter}
                    onChange={(e) => setSemesterFilter(e.target.value)}
                    className="w-full h-9 px-2.5 bg-surface-container-lowest border border-outline-variant rounded-xl text-body-sm text-on-surface focus:outline-none focus:border-primary-container focus:ring-1 focus:ring-primary-container"
                  >
                    <option value="">All Semesters</option>
                    {[1, 2, 3, 4, 5, 6, 7, 8].map((sem) => (
                      <option key={sem} value={String(sem)}>
                        Semester {sem}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label
                    htmlFor="filter-subject"
                    className="block text-label-sm text-on-surface-variant mb-1"
                  >
                    Subject
                  </label>
                  <select
                    id="filter-subject"
                    value={subjectFilter}
                    onChange={(e) => setSubjectFilter(e.target.value)}
                    className="w-full h-9 px-2.5 bg-surface-container-lowest border border-outline-variant rounded-xl text-body-sm text-on-surface focus:outline-none focus:border-primary-container focus:ring-1 focus:ring-primary-container"
                  >
                    <option value="">All Subjects</option>
                    {subjects.map((subject) => (
                      <option key={subject.id} value={subject.official_code}>
                        {subject.official_code}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label
                    htmlFor="filter-exam-type"
                    className="block text-label-sm text-on-surface-variant mb-1"
                  >
                    Exam Type (Optional)
                  </label>
                  <select
                    id="filter-exam-type"
                    value={examTypeFilter}
                    onChange={(e) => setExamTypeFilter(e.target.value)}
                    className="w-full h-9 px-2.5 bg-surface-container-lowest border border-outline-variant rounded-xl text-body-sm text-on-surface focus:outline-none focus:border-primary-container focus:ring-1 focus:ring-primary-container"
                  >
                    <option value="">Any Type</option>
                    {availableExamTypes.map((type) => (
                      <option key={type} value={type}>
                        {type}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label
                    htmlFor="filter-year"
                    className="block text-label-sm text-on-surface-variant mb-1"
                  >
                    Year (Optional)
                  </label>
                  <select
                    id="filter-year"
                    value={yearFilter}
                    onChange={(e) => setYearFilter(e.target.value)}
                    className="w-full h-9 px-2.5 bg-surface-container-lowest border border-outline-variant rounded-xl text-body-sm text-on-surface focus:outline-none focus:border-primary-container focus:ring-1 focus:ring-primary-container"
                  >
                    <option value="">All Years</option>
                    {availableYears.map((year) => (
                      <option key={year} value={String(year)}>
                        {year}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              {(branchFilter ||
                semesterFilter ||
                subjectFilter ||
                examTypeFilter ||
                yearFilter) && (
                <div className="mt-3 pt-3 border-t border-outline-variant/60 flex items-center justify-between text-body-sm text-on-surface-variant">
                  <span>
                    Showing subjects offering the selected academic filter criteria.
                  </span>
                  <button
                    type="button"
                    onClick={resetStrictFilters}
                    className="text-label-md text-primary hover:underline focus:outline-none focus:ring-2 focus:ring-primary rounded px-1"
                  >
                    Reset filters
                  </button>
                </div>
              )}
            </div>
          )}
        </div>
      </section>

      {/* Subject Cards Grid */}
      <section aria-label="Subjects">
        {loading ? (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {[1, 2, 3].map((i) => (
              <div
                key={i}
                className="h-44 bg-surface-container-lowest border border-outline-variant rounded-xl animate-pulse"
              />
            ))}
          </div>
        ) : apiError ? (
          <div className="bg-surface-container-lowest border border-outline-variant rounded-xl p-10 text-center max-w-xl mx-auto space-y-3">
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
        ) : filteredSubjects.length > 0 ? (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {filteredSubjects.map((subject) => {
              const offeringsSummary =
                subject.offerings.length > 0
                  ? subject.offerings
                      .map((o) => `${o.branch_code} Sem ${o.semester_number}`)
                      .join(", ")
                  : "MAKAUT B.Tech";

              return (
                <Link
                  key={subject.id}
                  href={buildSubjectHref(subject.official_code)}
                  className="group block bg-surface-container-lowest border border-outline-variant rounded-xl p-6 hover:border-primary-container/60 transition-colors focus:outline-none focus:ring-2 focus:ring-primary focus:ring-offset-2"
                >
                  <div className="flex items-center justify-between mb-3">
                    <span className="inline-block px-2 py-0.5 bg-surface-container-low text-on-surface-variant text-label-sm rounded-lg tabular-nums">
                      {subject.official_code}
                    </span>
                  </div>
                  <h2 className="text-headline-sm text-on-surface group-hover:text-primary transition-colors mb-2">
                    {subject.official_name}
                  </h2>
                  <p className="text-body-sm text-on-surface-variant mb-4">
                    {subject.official_name} · {offeringsSummary}
                  </p>
                  <div className="pt-3 border-t border-outline-variant/60 flex items-center justify-between">
                    <span className="text-label-md text-on-surface-variant tabular-nums">
                      {subject.stored_papers_count} stored{" "}
                      {subject.stored_papers_count === 1 ? "paper" : "papers"}
                    </span>
                  </div>
                </Link>
              );
            })}
          </div>
        ) : (
          <div className="bg-surface-container-lowest border border-outline-variant rounded-xl p-10 text-center max-w-xl mx-auto space-y-2">
            <p className="text-label-lg text-on-surface">
              {subjects.length === 0
                ? "No subjects in the library yet"
                : "No subjects match your current search or filter criteria"}
            </p>
            <p className="text-body-sm text-on-surface-variant">
              {subjects.length === 0
                ? "Open the Admin Dashboard to add MAKAUT subjects, upload syllabi, and publish real question papers."
                : "Try clearing your filters or switching back to Topic Discovery."}
            </p>
            {subjects.length === 0 && (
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
        )}
      </section>

      {/* Matching Extracted Questions Preview */}
      {matchingQuestionHits.length > 0 && (
        <section
          aria-label="Matching Extracted Questions"
          className="mt-10 pt-8 border-t border-outline-variant"
        >
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-headline-sm text-on-surface">
              Matching Questions
            </h2>
            <span className="text-label-md text-on-surface-variant tabular-nums">
              Showing {matchingQuestionHits.length} matching item
              {matchingQuestionHits.length === 1 ? "" : "s"}
            </span>
          </div>
          <div className="space-y-3">
            {matchingQuestionHits.map((q) => (
              <div
                key={q.id}
                className="bg-surface-container-lowest border border-outline-variant rounded-xl p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3"
              >
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-label-md text-primary tabular-nums">
                      {q.question_number}
                    </span>
                    {q.topic_titles[0] && (
                      <span className="text-label-sm bg-primary-fixed text-on-primary-fixed-variant px-2 py-0.5 rounded-lg">
                        {q.topic_titles[0]}
                      </span>
                    )}
                    <span className="text-label-sm text-on-surface-variant tabular-nums">
                      {q.marks} {q.marks === 1 ? "Mark" : "Marks"}
                    </span>
                  </div>
                  <p className="text-body-md text-on-surface">{q.question_text}</p>
                  <p className="text-label-md text-on-surface-variant">
                    Source: {formatOrdinalSemester(q.source_semester)}{" "}
                    {q.source_branch} · {q.source_exam_type} {q.source_year}
                  </p>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  <Link
                    href={`/papers/${q.paper_id}`}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-surface-container-lowest text-on-surface-variant border border-outline-variant text-label-md hover:border-outline hover:text-on-surface transition-colors"
                  >
                    <FileText className="w-4 h-4" aria-hidden="true" />
                    <span>View Original PDF</span>
                  </Link>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}
    </main>
  );
}
