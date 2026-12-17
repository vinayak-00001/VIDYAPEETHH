"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  BadgeCheck,
  Calendar,
  ChevronDown,
  ChevronUp,
  FileText,
  Loader2,
  Network,
  Sparkles,
} from "lucide-react";
import { formatOrdinalSemester } from "@/lib/format";
import {
  ApiRequestError,
  apiFetch,
  type ApiAiAnswer,
  type ApiExplorerModule,
  type ApiExplorerQuestion,
  type ApiExplorerResponse,
  type ApiSubject,
} from "@/lib/api";

interface SubjectExplorerClientProps {
  subjectCode: string;
}

type ViewMode = "cross" | "strict";

export function SubjectExplorerClient({
  subjectCode,
}: SubjectExplorerClientProps) {
  const searchParams = useSearchParams();
  const initialMode: ViewMode =
    searchParams.get("mode") === "strict" ? "strict" : "cross";
  const initialBranch = searchParams.get("branch") ?? "";
  const initialSemester = searchParams.get("semester") ?? "";

  const [loading, setLoading] = useState(true);
  const [apiError, setApiError] = useState<string | null>(null);
  const [notFoundError, setNotFoundError] = useState(false);

  const [subject, setSubject] = useState<ApiSubject | null>(null);
  const [modules, setModules] = useState<ApiExplorerModule[]>([]);
  const [questions, setQuestions] = useState<ApiExplorerQuestion[]>([]);

  const [viewMode, setViewMode] = useState<ViewMode>(initialMode);
  const [strictBranch, setStrictBranch] = useState<string>(initialBranch);
  const [strictSemester, setStrictSemester] = useState<string>(initialSemester);
  const [selectedModuleId, setSelectedModuleId] = useState<string>("all");

  const [expandedAnswerIds, setExpandedAnswerIds] = useState<
    Record<string, boolean>
  >({});
  const [expandedAppearanceIds, setExpandedAppearanceIds] = useState<
    Record<string, boolean>
  >({});

  const [liveAnswersByQ, setLiveAnswersByQ] = useState<
    Record<string, ApiAiAnswer>
  >({});
  const [loadingAnswerIds, setLoadingAnswerIds] = useState<
    Record<string, boolean>
  >({});
  const [answerErrors, setAnswerErrors] = useState<Record<string, string>>({});

  useEffect(() => {
    let active = true;
    async function loadExplorer() {
      setLoading(true);
      setApiError(null);
      try {
        const params = new URLSearchParams({ mode: viewMode });
        if (viewMode === "strict") {
          if (strictBranch) params.set("branch", strictBranch);
          if (strictSemester) params.set("semester", strictSemester);
        }
        const data = await apiFetch<ApiExplorerResponse>(
          `/api/subjects/${encodeURIComponent(subjectCode)}/explorer?${params.toString()}`
        );
        if (!active) return;

        setSubject(data.subject);
        setModules(data.modules);
        setQuestions(data.questions);
        setNotFoundError(false);
      } catch (err) {
        if (!active) return;
        if (err instanceof ApiRequestError && err.status === 404) {
          setNotFoundError(true);
        } else {
          setApiError(
            err instanceof Error
              ? err.message
              : "Unable to load subject questions."
          );
        }
      } finally {
        if (active) setLoading(false);
      }
    }
    void loadExplorer();
    return () => {
      active = false;
    };
  }, [subjectCode, viewMode, strictBranch, strictSemester]);

  const displayedQuestions = useMemo(() => {
    if (selectedModuleId === "all") return questions;
    return questions.filter((q) => q.topic_ids.includes(selectedModuleId));
  }, [questions, selectedModuleId]);

  const offeringSummary = useMemo(() => {
    if (!subject || subject.offerings.length === 0) return "MAKAUT B.Tech";
    return subject.offerings
      .map((o) => `${o.branch_code} ${formatOrdinalSemester(o.semester_number)}`)
      .join(" · ");
  }, [subject]);

  const availableBranches = useMemo(() => {
    if (!subject) return [];
    return Array.from(new Set(subject.offerings.map((o) => o.branch_code)));
  }, [subject]);

  const availableSemesters = useMemo(() => {
    if (!subject) return [];
    return Array.from(
      new Set(subject.offerings.map((o) => o.semester_number))
    ).sort((a, b) => a - b);
  }, [subject]);

  async function loadQuestionAnswer(question: ApiExplorerQuestion) {
    setLoadingAnswerIds((prev) => ({ ...prev, [question.id]: true }));
    setAnswerErrors((prev) => {
      const next = { ...prev };
      delete next[question.id];
      return next;
    });

    try {
      const answer = await apiFetch<ApiAiAnswer>(
        `/api/questions/${question.id}/answer`,
        {
          method: "POST",
          body: JSON.stringify({ marks_target: question.marks }),
        }
      );
      setLiveAnswersByQ((prev) => ({ ...prev, [question.id]: answer }));
    } catch (err) {
      const message =
        err instanceof Error
          ? err.message
          : "Unable to load AI answer right now.";
      setAnswerErrors((prev) => ({ ...prev, [question.id]: message }));
    } finally {
      setLoadingAnswerIds((prev) => ({ ...prev, [question.id]: false }));
    }
  }

  async function toggleAnswer(question: ApiExplorerQuestion) {
    const currentlyExpanded = Boolean(expandedAnswerIds[question.id]);
    if (currentlyExpanded) {
      setExpandedAnswerIds((prev) => ({ ...prev, [question.id]: false }));
      return;
    }

    setExpandedAnswerIds((prev) => ({ ...prev, [question.id]: true }));
    if (liveAnswersByQ[question.id]) return;
    await loadQuestionAnswer(question);
  }

  function toggleAppearances(questionId: string) {
    setExpandedAppearanceIds((prev) => ({
      ...prev,
      [questionId]: !prev[questionId],
    }));
  }

  if (loading && !subject) {
    return (
      <main className="flex-1 w-full max-w-7xl mx-auto px-4 sm:px-6 py-8">
        <div className="pb-6 border-b border-outline-variant space-y-2">
          <div className="h-5 w-48 bg-surface-container-low rounded-lg animate-pulse" />
          <div className="h-8 w-80 bg-surface-container-low rounded-lg animate-pulse" />
        </div>
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 mt-6">
          <div className="lg:col-span-3 h-64 bg-surface-container-lowest border border-outline-variant rounded-xl animate-pulse" />
          <div className="lg:col-span-9 space-y-4">
            <div className="h-48 bg-surface-container-lowest border border-outline-variant rounded-xl animate-pulse" />
          </div>
        </div>
      </main>
    );
  }

  if (apiError) {
    return (
      <main className="flex-1 w-full max-w-[1200px] mx-auto px-4 sm:px-6 py-16 flex items-center justify-center">
        <div className="bg-surface-container-lowest border border-outline-variant rounded-xl p-8 max-w-md w-full text-center space-y-3">
          <h1 className="text-headline-md text-on-surface">
            Unable to load subject
          </h1>
          <p className="text-body-md text-on-surface-variant">{apiError}</p>
          <Link
            href="/"
            className="inline-flex items-center justify-center px-4 py-2 rounded-xl bg-primary-container text-on-primary text-label-lg hover:bg-primary transition-colors"
          >
            Back to Subjects
          </Link>
        </div>
      </main>
    );
  }

  if (notFoundError || !subject) {
    return (
      <main className="flex-1 w-full max-w-[1200px] mx-auto px-4 sm:px-6 py-16 flex items-center justify-center">
        <div className="bg-surface-container-lowest border border-outline-variant rounded-xl p-8 max-w-md w-full text-center space-y-3">
          <h1 className="text-headline-md text-on-surface">Subject not found</h1>
          <p className="text-body-md text-on-surface-variant">
            No subject matching code {subjectCode} was found in the database.
          </p>
          <Link
            href="/"
            className="inline-flex items-center justify-center px-4 py-2 rounded-xl bg-primary-container text-on-primary text-label-lg hover:bg-primary transition-colors"
          >
            Browse Subjects
          </Link>
        </div>
      </main>
    );
  }

  return (
    <main className="flex-1 w-full max-w-7xl mx-auto px-4 sm:px-6 py-8">
      {/* Page Header */}
      <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4 pb-6 border-b border-outline-variant">
        <div>
          <div className="flex flex-wrap items-center gap-2 mb-1">
            <span className="text-label-sm text-on-secondary-container bg-secondary-container px-2 py-0.5 rounded-lg tabular-nums">
              {subject.official_code}
            </span>
            <span className="text-label-md text-on-surface-variant">
              MAKAUT B.Tech · {offeringSummary}
            </span>
          </div>
          <h1 className="text-headline-md text-on-surface">
            {subject.official_code} · {subject.official_name}
          </h1>
        </div>

        {/* View Mode Toggle */}
        <div
          aria-label="Question view mode"
          role="group"
          className="inline-flex bg-surface-container-low p-1 rounded-xl border border-outline-variant self-start md:self-auto"
        >
          <button
            type="button"
            onClick={() => setViewMode("cross")}
            className={
              viewMode === "cross"
                ? "px-3.5 py-1.5 rounded-lg text-label-md bg-surface-container-lowest text-primary border border-outline-variant/60 transition-colors duration-150 focus:outline-none focus:ring-2 focus:ring-primary focus:ring-offset-1"
                : "px-3.5 py-1.5 rounded-lg text-label-md text-on-surface-variant hover:text-on-surface border border-transparent transition-colors duration-150 focus:outline-none focus:ring-2 focus:ring-primary focus:ring-offset-1"
            }
          >
            Cross-Branch Topic View
          </button>
          <button
            type="button"
            onClick={() => setViewMode("strict")}
            className={
              viewMode === "strict"
                ? "px-3.5 py-1.5 rounded-lg text-label-md bg-surface-container-lowest text-primary border border-outline-variant/60 transition-colors duration-150 focus:outline-none focus:ring-2 focus:ring-primary focus:ring-offset-1"
                : "px-3.5 py-1.5 rounded-lg text-label-md text-on-surface-variant hover:text-on-surface border border-transparent transition-colors duration-150 focus:outline-none focus:ring-2 focus:ring-primary focus:ring-offset-1"
            }
          >
            Strict Branch/Sem Filter
          </button>
        </div>
      </div>

      {/* Strict Academic Offering Selector */}
      {viewMode === "strict" && (
        <div className="mt-4 p-4 bg-surface-container-lowest border border-outline-variant rounded-xl flex flex-wrap items-end gap-4">
          <div>
            <label
              htmlFor="strict-branch-select"
              className="block text-label-sm text-on-surface-variant mb-1"
            >
              Branch
            </label>
            <select
              id="strict-branch-select"
              value={strictBranch}
              onChange={(e) => setStrictBranch(e.target.value)}
              className="h-9 px-3 bg-surface-container-lowest border border-outline-variant rounded-xl text-body-sm text-on-surface focus:outline-none focus:border-primary-container focus:ring-1 focus:ring-primary-container"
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
              htmlFor="strict-semester-select"
              className="block text-label-sm text-on-surface-variant mb-1"
            >
              Semester
            </label>
            <select
              id="strict-semester-select"
              value={strictSemester}
              onChange={(e) => setStrictSemester(e.target.value)}
              className="h-9 px-3 bg-surface-container-lowest border border-outline-variant rounded-xl text-body-sm text-on-surface focus:outline-none focus:border-primary-container focus:ring-1 focus:ring-primary-container"
            >
              <option value="">All Semesters</option>
              {availableSemesters.map((sem) => (
                <option key={sem} value={String(sem)}>
                  {formatOrdinalSemester(sem)}
                </option>
              ))}
            </select>
          </div>

          <p className="text-body-sm text-on-surface-variant pb-1.5">
            Showing only questions extracted from papers of the selected offering.
          </p>
        </div>
      )}

      {/* Two-Column Layout */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 mt-6">
        {/* Left: Syllabus Topic Sidebar */}
        <aside className="lg:col-span-3">
          <div className="bg-surface-container-lowest border border-outline-variant rounded-xl p-4 lg:sticky lg:top-24">
            <h2 className="text-label-sm text-on-surface-variant uppercase tracking-wider px-2 mb-3">
              Syllabus Modules
            </h2>
            <nav aria-label="Syllabus Modules" className="flex flex-col gap-1">
              <button
                type="button"
                onClick={() => setSelectedModuleId("all")}
                className={
                  selectedModuleId === "all"
                    ? "w-full text-left px-3 py-2.5 rounded-lg bg-surface-container-low text-primary text-label-lg flex items-start justify-between gap-2 border border-primary/20 focus:outline-none focus:ring-2 focus:ring-primary"
                    : "w-full text-left px-3 py-2.5 rounded-lg text-on-surface-variant hover:bg-surface-container-low hover:text-on-surface text-body-md flex items-start justify-between gap-2 border border-transparent transition-colors duration-150 focus:outline-none focus:ring-2 focus:ring-primary"
                }
              >
                <span>All Modules</span>
                <span
                  className={
                    selectedModuleId === "all"
                      ? "text-label-sm bg-primary-fixed text-on-primary-fixed-variant px-2 py-0.5 rounded-lg tabular-nums shrink-0"
                      : "text-label-sm bg-surface-container-low text-on-surface-variant px-2 py-0.5 rounded-lg tabular-nums shrink-0"
                  }
                >
                  {questions.length}
                </span>
              </button>

              {modules.map((mod) => {
                const isActive = selectedModuleId === mod.topic_id;
                return (
                  <button
                    key={mod.topic_id}
                    type="button"
                    onClick={() => setSelectedModuleId(mod.topic_id)}
                    className={
                      isActive
                        ? "w-full text-left px-3 py-2.5 rounded-lg bg-surface-container-low text-primary text-label-lg flex items-start justify-between gap-2 border border-primary/20 focus:outline-none focus:ring-2 focus:ring-primary"
                        : "w-full text-left px-3 py-2.5 rounded-lg text-on-surface-variant hover:bg-surface-container-low hover:text-on-surface text-body-md flex items-start justify-between gap-2 border border-transparent transition-colors duration-150 focus:outline-none focus:ring-2 focus:ring-primary"
                    }
                  >
                    <span>{mod.title}</span>
                    <span
                      className={
                        isActive
                          ? "text-label-sm bg-primary-fixed text-on-primary-fixed-variant px-2 py-0.5 rounded-lg tabular-nums shrink-0"
                          : "text-label-sm bg-surface-container-low text-on-surface-variant px-2 py-0.5 rounded-lg tabular-nums shrink-0"
                      }
                    >
                      {mod.question_count}
                    </span>
                  </button>
                );
              })}
            </nav>
          </div>
        </aside>

        {/* Right: Main Question Cards Column */}
        <section
          aria-label="Question List"
          className="lg:col-span-9 flex flex-col gap-4"
        >
          {displayedQuestions.length === 0 ? (
            <div className="bg-surface-container-lowest border border-outline-variant rounded-xl p-8 text-center">
              <p className="text-label-lg text-on-surface">
                No published questions available for this filter selection yet
              </p>
              <p className="text-body-sm text-on-surface-variant mt-1">
                {selectedModuleId !== "all"
                  ? "No verified module mappings exist for this unit yet. View all subject questions to browse available PYQs."
                  : viewMode === "strict"
                    ? "This subject may have published papers under a related branch or semester."
                    : "No published question papers are available for this subject yet."}
              </p>
              <div className="mt-4 flex flex-wrap items-center justify-center gap-2">
                {selectedModuleId !== "all" && (
                  <button
                    type="button"
                    onClick={() => setSelectedModuleId("all")}
                    className="px-3.5 py-2 rounded-xl bg-primary text-on-primary text-label-md hover:bg-primary-container transition-colors"
                  >
                    Show All Subject Questions ({questions.length})
                  </button>
                )}
                {viewMode === "strict" && (
                  <button
                    type="button"
                    onClick={() => setViewMode("cross")}
                    className="px-3.5 py-2 rounded-xl border border-outline-variant bg-surface-container-lowest text-primary text-label-md hover:bg-surface-container-low transition-colors"
                  >
                    Switch to Cross-Branch Topic View
                  </button>
                )}
              </div>
            </div>
          ) : (
            displayedQuestions.map((question) => {
              const isExpanded = Boolean(expandedAnswerIds[question.id]);
              const isAppearancesExpanded = Boolean(
                expandedAppearanceIds[question.id]
              );
              const paperCount = Math.max(question.appeared_papers.length, 1);
              const isVerified =
                question.verification_status === "verified" ||
                question.verification_status === "admin_reviewed";

              const liveAns = liveAnswersByQ[question.id];
              const isLoadingAns = Boolean(loadingAnswerIds[question.id]);
              const ansErr = answerErrors[question.id];

              return (
                <article
                  key={question.id}
                  className="bg-surface-container-lowest border border-outline-variant rounded-xl p-6 transition-colors duration-150 hover:border-outline"
                >
                  {/* Top Metadata Row */}
                  <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-label-lg text-on-surface tabular-nums">
                        {question.question_number}
                      </span>
                      <span className="text-label-sm bg-surface-container-low text-on-secondary-container px-2 py-0.5 rounded-lg tabular-nums border border-outline-variant/60">
                        {question.marks}{" "}
                        {question.marks === 1 ? "Mark" : "Marks"}
                      </span>

                      {isVerified ? (
                        <span className="inline-flex items-center gap-1 text-label-sm text-primary bg-primary-fixed/50 px-2 py-0.5 rounded-lg">
                          <BadgeCheck
                            className="w-3.5 h-3.5"
                            aria-hidden="true"
                          />
                          Verified Paper Question
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-label-sm text-on-secondary-container bg-surface-container-low px-2 py-0.5 rounded-lg border border-outline-variant">
                          <Network
                            className="w-3.5 h-3.5"
                            aria-hidden="true"
                          />
                          High-Confidence Topic Match
                        </span>
                      )}
                    </div>

                    <button
                      type="button"
                      aria-expanded={isAppearancesExpanded}
                      onClick={() => toggleAppearances(question.id)}
                      className="inline-flex items-center gap-1.5 text-label-md text-on-surface-variant hover:text-primary bg-surface-container-low/70 hover:bg-surface-container-low border border-outline-variant/80 px-2.5 py-1 rounded-lg tabular-nums transition-colors focus:outline-none focus:ring-2 focus:ring-primary focus:ring-offset-1"
                    >
                      <span>
                        Appeared in {paperCount} stored{" "}
                        {paperCount === 1 ? "paper" : "papers"}
                      </span>
                      {isAppearancesExpanded ? (
                        <ChevronUp className="w-4 h-4" aria-hidden="true" />
                      ) : (
                        <ChevronDown className="w-4 h-4" aria-hidden="true" />
                      )}
                    </button>
                  </div>

                  {/* Expandable Paper / Year Appearance History */}
                  {isAppearancesExpanded && (
                    <div className="mb-4 p-3.5 bg-surface-container-low/70 border border-outline-variant rounded-xl">
                      <div className="flex items-center gap-1.5 text-label-sm text-on-surface-variant uppercase tracking-wider mb-2">
                        <Calendar className="w-3.5 h-3.5" aria-hidden="true" />
                        <span>Asked in Stored Papers (Year &amp; Offering)</span>
                      </div>
                      {question.appeared_papers.length > 0 ? (
                        <ul className="divide-y divide-outline-variant/60">
                          {question.appeared_papers.map((p) => (
                            <li
                              key={p.paper_id}
                              className="py-2 first:pt-0 last:pb-0 flex flex-wrap items-center justify-between gap-2 text-body-sm"
                            >
                              <div className="flex flex-wrap items-center gap-2 text-on-surface tabular-nums">
                                <span className="px-2 py-0.5 rounded bg-primary-fixed text-on-primary-fixed-variant text-label-sm">
                                  {p.exam_year}
                                </span>
                                <span className="font-medium">{p.exam_type}</span>
                                <span className="text-on-surface-variant">
                                  · {formatOrdinalSemester(p.semester_number)}{" "}
                                  {p.branch_code} ({p.subject_code})
                                </span>
                              </div>
                              <Link
                                href={`/papers/${p.paper_id}`}
                                className="text-label-md text-primary hover:underline focus:outline-none focus:ring-2 focus:ring-primary rounded px-1"
                              >
                                View Paper →
                              </Link>
                            </li>
                          ))}
                        </ul>
                      ) : (
                        <p className="text-body-sm text-on-surface-variant">
                          {formatOrdinalSemester(question.source_semester)}{" "}
                          {question.source_branch} · {question.source_exam_type}{" "}
                          {question.source_year}
                        </p>
                      )}
                    </div>
                  )}

                  {/* Question Text */}
                  <p className="text-body-lg text-on-surface mb-4">
                    {question.question_text}
                  </p>

                  {/* Source Provenance & Actions */}
                  <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-outline-variant/60">
                    <div className="inline-flex items-center gap-1.5 text-label-md text-on-secondary-fixed-variant bg-secondary-container/60 px-2.5 py-1 rounded-lg">
                      <FileText className="w-3.5 h-3.5" aria-hidden="true" />
                      <span>
                        Source: {formatOrdinalSemester(question.source_semester)}{" "}
                        {question.source_branch} · {question.source_exam_type}{" "}
                        {question.source_year}
                      </span>
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        type="button"
                        aria-expanded={isExpanded}
                        onClick={() => toggleAnswer(question)}
                        className={
                          isExpanded
                            ? "inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-primary-container text-on-primary text-label-md hover:bg-primary transition-colors duration-150 focus:outline-none focus:ring-2 focus:ring-primary focus:ring-offset-2"
                            : "inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-surface-container-low text-primary border border-primary/20 text-label-md hover:bg-primary-fixed/50 transition-colors duration-150 focus:outline-none focus:ring-2 focus:ring-primary focus:ring-offset-2"
                        }
                      >
                        {isLoadingAns ? (
                          <Loader2
                            className="w-4 h-4 animate-spin"
                            aria-hidden="true"
                          />
                        ) : (
                          <Sparkles className="w-4 h-4" aria-hidden="true" />
                        )}
                        <span>
                          {isExpanded
                            ? "Hide AI Answer & Explanation"
                            : "View AI Answer & Explanation"}
                        </span>
                      </button>

                      <Link
                        href={`/papers/${question.paper_id}`}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-surface-container-lowest text-on-surface-variant border border-outline-variant text-label-md hover:border-outline hover:text-on-surface transition-colors duration-150 focus:outline-none focus:ring-2 focus:ring-primary focus:ring-offset-2"
                      >
                        <FileText className="w-4 h-4" aria-hidden="true" />
                        <span>View Original PDF</span>
                      </Link>
                    </div>
                  </div>

                  {/* Expanded AI Answer & Explanation Block */}
                  {isExpanded && (liveAns || isLoadingAns || ansErr) && (
                    <div className="mt-4 pt-4 border-t border-outline-variant bg-surface-container-low/60 rounded-xl p-5">
                      {isLoadingAns ? (
                        <p className="text-body-sm text-on-surface-variant">
                          Fetching cached answer or generating structured {question.marks}-mark response...
                        </p>
                      ) : ansErr ? (
                        <div className="flex flex-wrap items-center gap-3">
                          <p className="text-body-sm text-error">{ansErr}</p>
                          <button
                            type="button"
                            onClick={() => void loadQuestionAnswer(question)}
                            className="px-3 py-1 rounded-lg bg-surface-container-lowest border border-outline-variant text-label-sm text-primary hover:bg-primary-fixed/40 transition-colors"
                          >
                            Try again
                          </button>
                        </div>
                      ) : (
                        liveAns && (
                          <>
                            <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
                              <div className="flex flex-wrap items-center gap-2">
                                <span className="inline-flex items-center gap-1.5 text-label-sm text-primary bg-primary-fixed px-2.5 py-0.5 rounded-lg">
                                  <Sparkles className="w-3.5 h-3.5" aria-hidden="true" />
                                  {liveAns.verification_status === "verified"
                                    ? "Verified Answer"
                                    : liveAns.verification_status === "admin_reviewed"
                                      ? "Admin-Reviewed AI Answer"
                                      : "AI-Generated Answer & Explanation"}
                                </span>
                                <span className="text-label-sm text-on-surface-variant bg-surface-container-lowest border border-outline-variant px-2 py-0.5 rounded-lg">
                                  {liveAns.cache_hit ? "Cached" : "Newly Generated"}
                                </span>
                              </div>
                              <span className="text-body-sm text-on-surface-variant tabular-nums">
                                Structured for {liveAns.marks_target}{" "}
                                {liveAns.marks_target === 1 ? "Mark" : "Marks"}
                              </span>
                            </div>

                            <div className="space-y-2.5 text-body-md text-on-surface">
                              <p className="font-medium">{liveAns.answer_payload.summary}</p>
                              {liveAns.answer_payload.sections.map((section, idx) => (
                                <div key={idx}>
                                  {(section.heading || section.body) && (
                                    <p>
                                      {section.heading && (
                                        <strong className="font-semibold">
                                          {section.heading}{" "}
                                        </strong>
                                      )}
                                      {section.body}
                                    </p>
                                  )}
                                  {section.bullets && section.bullets.length > 0 && (
                                    <ul className="list-disc pl-5 space-y-1 text-on-surface-variant mt-1.5">
                                      {section.bullets.map((bullet, bIdx) => (
                                        <li key={bIdx}>{bullet}</li>
                                      ))}
                                    </ul>
                                  )}
                                </div>
                              ))}
                              {liveAns.answer_payload.exam_tips &&
                                liveAns.answer_payload.exam_tips.length > 0 && (
                                  <div className="pt-2 border-t border-outline-variant/60 text-body-sm text-on-surface-variant">
                                    <strong>Exam Tips:</strong>{" "}
                                    {liveAns.answer_payload.exam_tips.join(" · ")}
                                  </div>
                                )}
                            </div>
                          </>
                        )
                      )}
                    </div>
                  )}
                </article>
              );
            })
          )}
        </section>
      </div>
    </main>
  );
}
