"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  BadgeCheck,
  Calendar,
  ChevronDown,
  ChevronUp,
  FileText,
  Network,
  Sparkles,
} from "lucide-react";
import type {
  ExtractedQuestion,
  QuestionPaper,
  Subject,
  SyllabusModule,
} from "@/types/academic";
import { formatOrdinalSemester } from "@/data/mockAcademicData";

interface SubjectExplorerClientProps {
  subject: Subject;
  modules: SyllabusModule[];
  questions: ExtractedQuestion[];
  papers: QuestionPaper[];
}

type ViewMode = "cross" | "strict";

export function SubjectExplorerClient({
  subject,
  modules,
  questions,
  papers,
}: SubjectExplorerClientProps) {
  const searchParams = useSearchParams();
  const initialMode: ViewMode =
    searchParams.get("mode") === "strict" ? "strict" : "cross";
  const initialBranch = searchParams.get("branch") ?? "";
  const initialSemester = searchParams.get("semester") ?? "";

  const [viewMode, setViewMode] = useState<ViewMode>(initialMode);
  const [strictBranch, setStrictBranch] = useState<string>(
    initialBranch || subject.offerings[0]?.branch || ""
  );
  const [strictSemester, setStrictSemester] = useState<string>(
    initialSemester ||
      (subject.offerings[0] ? String(subject.offerings[0].semester) : "")
  );

  const [selectedModuleId, setSelectedModuleId] = useState<string>(
    modules[0]?.id ?? "all"
  );

  // Expand the first question card that has an AI answer by default, matching the Stitch design
  const defaultExpandedId = useMemo(
    () => questions.find((q) => Boolean(q.aiAnswer))?.id ?? null,
    [questions]
  );
  const [expandedAnswerIds, setExpandedAnswerIds] = useState<
    Record<string, boolean>
  >(() => (defaultExpandedId ? { [defaultExpandedId]: true } : {}));
  const [expandedAppearanceIds, setExpandedAppearanceIds] = useState<
    Record<string, boolean>
  >({});

  const papersById = useMemo(() => {
    const map = new Map<string, QuestionPaper>();
    papers.forEach((paper) => map.set(paper.id, paper));
    return map;
  }, [papers]);

  const strictFilteredQuestions = useMemo(() => {
    if (viewMode === "cross") return questions;
    return questions.filter((q) => {
      const branchOk = !strictBranch || q.sourceBranch === strictBranch;
      const semOk =
        !strictSemester || q.sourceSemester === Number(strictSemester);
      return branchOk && semOk;
    });
  }, [questions, viewMode, strictBranch, strictSemester]);

  const moduleQuestionCounts = useMemo(() => {
    const counts: Record<string, number> = {};
    modules.forEach((m) => {
      counts[m.id] = 0;
    });
    strictFilteredQuestions.forEach((q) => {
      counts[q.moduleId] = (counts[q.moduleId] ?? 0) + 1;
    });
    return counts;
  }, [modules, strictFilteredQuestions]);

  const displayedQuestions = useMemo(() => {
    if (selectedModuleId === "all") return strictFilteredQuestions;
    return strictFilteredQuestions.filter(
      (q) => q.moduleId === selectedModuleId
    );
  }, [strictFilteredQuestions, selectedModuleId]);

  const offeringSummary = useMemo(() => {
    return subject.offerings
      .map((o) => `${o.branch} ${formatOrdinalSemester(o.semester)}`)
      .join(" · ");
  }, [subject.offerings]);

  const availableBranches = useMemo(() => {
    const set = new Set<string>();
    subject.offerings.forEach((o) => set.add(o.branch));
    return Array.from(set);
  }, [subject.offerings]);

  const availableSemesters = useMemo(() => {
    const set = new Set<number>();
    subject.offerings.forEach((o) => set.add(o.semester));
    return Array.from(set).sort((a, b) => a - b);
  }, [subject.offerings]);

  function toggleAnswer(questionId: string) {
    setExpandedAnswerIds((prev) => ({
      ...prev,
      [questionId]: !prev[questionId],
    }));
  }

  function toggleAppearances(questionId: string) {
    setExpandedAppearanceIds((prev) => ({
      ...prev,
      [questionId]: !prev[questionId],
    }));
  }

  return (
    <main className="flex-1 w-full max-w-7xl mx-auto px-4 sm:px-6 py-8">
      {/* Page Header */}
      <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4 pb-6 border-b border-outline-variant">
        <div>
          <div className="flex flex-wrap items-center gap-2 mb-1">
            <span className="text-label-sm text-on-secondary-container bg-secondary-container px-2 py-0.5 rounded-lg tabular-nums">
              {subject.code}
            </span>
            <span className="text-label-md text-on-surface-variant">
              MAKAUT B.Tech · {offeringSummary}
            </span>
          </div>
          <h1 className="text-headline-md text-on-surface">
            {subject.code} · {subject.name}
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

      {/* Strict Academic Offering Selector (only shown in Strict mode) */}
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
                  {strictFilteredQuestions.length}
                </span>
              </button>

              {modules.map((mod) => {
                const isActive = selectedModuleId === mod.id;
                const count = moduleQuestionCounts[mod.id] ?? 0;

                return (
                  <button
                    key={mod.id}
                    type="button"
                    onClick={() => setSelectedModuleId(mod.id)}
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
                      {count}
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
                No extracted questions available for this filter selection
              </p>
              <p className="text-body-sm text-on-surface-variant mt-1">
                Switch to Cross-Branch Topic View or choose another syllabus module.
              </p>
            </div>
          ) : (
            displayedQuestions.map((question) => {
              const isExpanded = Boolean(expandedAnswerIds[question.id]);
              const isAppearancesExpanded = Boolean(
                expandedAppearanceIds[question.id]
              );
              const appearedPapers = question.appearedPaperIds
                .map((id) => papersById.get(id))
                .filter((p): p is QuestionPaper => Boolean(p))
                .sort((a, b) => b.year - a.year);
              const paperCount = question.appearedPaperIds.length;
              const isVerified = question.verificationStatus === "verified";

              return (
                <article
                  key={question.id}
                  className="bg-surface-container-lowest border border-outline-variant rounded-xl p-6 transition-colors duration-150 hover:border-outline"
                >
                  {/* Top Metadata Row */}
                  <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-label-lg text-on-surface tabular-nums">
                        {question.questionNumber}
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
                      {appearedPapers.length > 0 ? (
                        <ul className="divide-y divide-outline-variant/60">
                          {appearedPapers.map((p) => (
                            <li
                              key={p.id}
                              className="py-2 first:pt-0 last:pb-0 flex flex-wrap items-center justify-between gap-2 text-body-sm"
                            >
                              <div className="flex flex-wrap items-center gap-2 text-on-surface tabular-nums">
                                <span className="px-2 py-0.5 rounded bg-primary-fixed text-on-primary-fixed-variant text-label-sm">
                                  {p.year}
                                </span>
                                <span className="font-medium">{p.examType}</span>
                                <span className="text-on-surface-variant">
                                  · {formatOrdinalSemester(p.semester)} {p.branch} ({p.subjectCode})
                                </span>
                              </div>
                              <Link
                                href={`/papers/${p.id}`}
                                className="text-label-md text-primary hover:underline focus:outline-none focus:ring-2 focus:ring-primary rounded px-1"
                              >
                                View Paper →
                              </Link>
                            </li>
                          ))}
                        </ul>
                      ) : (
                        <p className="text-body-sm text-on-surface-variant">
                          {formatOrdinalSemester(question.sourceSemester)}{" "}
                          {question.sourceBranch} · {question.sourceExamType}{" "}
                          {question.sourceYear}
                        </p>
                      )}
                    </div>
                  )}

                  {/* Question Text */}
                  <p className="text-body-lg text-on-surface mb-4">
                    {question.text}
                  </p>

                  {/* Source Provenance & Actions */}
                  <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-outline-variant/60">
                    <div className="inline-flex items-center gap-1.5 text-label-md text-on-secondary-fixed-variant bg-secondary-container/60 px-2.5 py-1 rounded-lg">
                      <FileText className="w-3.5 h-3.5" aria-hidden="true" />
                      <span>
                        Source: {formatOrdinalSemester(question.sourceSemester)}{" "}
                        {question.sourceBranch} · {question.sourceExamType}{" "}
                        {question.sourceYear}
                      </span>
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      {question.aiAnswer && (
                        <button
                          type="button"
                          aria-expanded={isExpanded}
                          onClick={() => toggleAnswer(question.id)}
                          className={
                            isExpanded
                              ? "inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-primary-container text-on-primary text-label-md hover:bg-primary transition-colors duration-150 focus:outline-none focus:ring-2 focus:ring-primary focus:ring-offset-2"
                              : "inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-surface-container-low text-primary border border-primary/20 text-label-md hover:bg-primary-fixed/50 transition-colors duration-150 focus:outline-none focus:ring-2 focus:ring-primary focus:ring-offset-2"
                          }
                        >
                          <Sparkles className="w-4 h-4" aria-hidden="true" />
                          <span>
                            {isExpanded
                              ? "Hide AI Answer & Explanation"
                              : "View AI Answer & Explanation"}
                          </span>
                        </button>
                      )}

                      <Link
                        href={`/papers/${question.paperId}`}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-surface-container-lowest text-on-surface-variant border border-outline-variant text-label-md hover:border-outline hover:text-on-surface transition-colors duration-150 focus:outline-none focus:ring-2 focus:ring-primary focus:ring-offset-2"
                      >
                        <FileText className="w-4 h-4" aria-hidden="true" />
                        <span>View Original PDF</span>
                      </Link>
                    </div>
                  </div>

                  {/* Expanded AI Answer & Explanation Block */}
                  {question.aiAnswer && isExpanded && (
                    <div className="mt-4 pt-4 border-t border-outline-variant bg-surface-container-low/60 rounded-xl p-5">
                      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
                        <span className="inline-flex items-center gap-1.5 text-label-sm text-primary bg-primary-fixed px-2.5 py-0.5 rounded-lg">
                          <Sparkles className="w-3.5 h-3.5" aria-hidden="true" />
                          AI-Generated Answer &amp; Explanation
                        </span>
                        <span className="text-body-sm text-on-surface-variant tabular-nums">
                          Structured for {question.aiAnswer.structuredForMarks}{" "}
                          {question.aiAnswer.structuredForMarks === 1
                            ? "Mark"
                            : "Marks"}
                        </span>
                      </div>

                      <div className="space-y-2.5 text-body-md text-on-surface">
                        {question.aiAnswer.sections.map((section, idx) => (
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
                      </div>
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
