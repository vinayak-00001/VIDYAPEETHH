"use client";

import { useMemo, useState } from "react";
import {
  ChevronLeft,
  ChevronRight,
  Download,
  FileText,
  GraduationCap,
  Minus,
  Plus,
  Search,
  SearchX,
} from "lucide-react";
import type { ExtractedQuestion, QuestionPaper } from "@/types/academic";
import { formatOrdinalSemester } from "@/data/mockAcademicData";

interface PaperViewerClientProps {
  paper: QuestionPaper;
  questions: ExtractedQuestion[];
}

export function PaperViewerClient({
  paper,
  questions,
}: PaperViewerClientProps) {
  const totalPages = paper.pages.length;
  const [currentPage, setCurrentPage] = useState(1);
  const [zoomLevel, setZoomLevel] = useState(100);
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedQuestionId, setSelectedQuestionId] = useState<string | null>(
    null
  );
  const [downloadNotice, setDownloadNotice] = useState(false);

  const activePageContent = useMemo(() => {
    return (
      paper.pages.find((p) => p.pageNumber === currentPage) ?? paper.pages[0]
    );
  }, [paper.pages, currentPage]);

  const filteredQuestions = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    if (!query) return questions;
    return questions.filter(
      (q) =>
        q.questionNumber.toLowerCase().includes(query) ||
        q.moduleTitle.toLowerCase().includes(query) ||
        q.text.toLowerCase().includes(query)
    );
  }, [questions, searchQuery]);

  function handleDownloadPdf() {
    setDownloadNotice(true);
    if (typeof window !== "undefined") {
      window.print();
    }
  }

  function handleQuestionClick(q: ExtractedQuestion) {
    setSelectedQuestionId(q.id);
    if (q.pageNumber >= 1 && q.pageNumber <= totalPages) {
      setCurrentPage(q.pageNumber);
    }
  }

  return (
    <div className="flex-1 flex flex-col">
      {/* Metadata Bar */}
      <section className="bg-surface-container-lowest border-b border-outline-variant">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-4 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
          <div className="flex flex-col gap-2">
            <div className="flex flex-wrap items-center gap-2.5">
              <span className="px-2.5 py-1 rounded-lg bg-primary-fixed text-on-primary-fixed-variant text-label-sm tabular-nums">
                {paper.subjectCode}
              </span>
              <h1 className="text-headline-md text-on-surface">
                {paper.subjectName}
              </h1>
            </div>

            <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-body-sm text-on-surface-variant">
              <span className="inline-flex items-center gap-1.5">
                <GraduationCap
                  className="w-4 h-4 text-secondary"
                  aria-hidden="true"
                />
                <span>
                  Branch:{" "}
                  <strong className="font-medium text-on-surface">
                    {paper.branch}
                  </strong>
                </span>
              </span>
              <span aria-hidden="true" className="text-outline-variant">
                •
              </span>
              <span>
                Semester:{" "}
                <strong className="font-medium text-on-surface tabular-nums">
                  {formatOrdinalSemester(paper.semester)}
                </strong>
              </span>
              <span aria-hidden="true" className="text-outline-variant">
                •
              </span>
              <span>
                Exam Type:{" "}
                <strong className="font-medium text-on-surface">
                  {paper.examType}
                </strong>
              </span>
              <span aria-hidden="true" className="text-outline-variant">
                •
              </span>
              <span>
                Year/Session:{" "}
                <strong className="font-medium text-on-surface tabular-nums">
                  {paper.year}
                </strong>
              </span>
            </div>
          </div>

          <div className="flex flex-col sm:flex-row sm:items-center gap-2 shrink-0">
            {downloadNotice && (
              <span className="text-label-md text-on-surface-variant bg-surface-container-low border border-outline-variant px-3 py-1.5 rounded-lg">
                Print / Save as PDF ({paper.pdfFileName})
              </span>
            )}
            <button
              type="button"
              onClick={handleDownloadPdf}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-primary-container text-on-primary text-label-lg hover:bg-primary transition-colors duration-150 focus:outline-none focus:ring-2 focus:ring-primary focus:ring-offset-2"
            >
              <Download className="w-[18px] h-[18px]" aria-hidden="true" />
              <span>Download Original PDF</span>
            </button>
          </div>
        </div>
      </section>

      {/* Split-Pane Workspace */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 py-6">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Left Pane (50% -> 6 cols): Original Scanned Question-Paper PDF Viewer */}
          <section
            aria-label="Original Question Paper PDF Viewer"
            className="lg:col-span-6 bg-surface-container-lowest border border-outline-variant rounded-xl flex flex-col overflow-hidden lg:h-[calc(100vh-13.5rem)]"
          >
            {/* PDF Viewer Toolbar */}
            <div className="px-4 py-3 border-b border-outline-variant bg-surface-container-low flex items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                <FileText
                  className="w-[18px] h-[18px] text-primary"
                  aria-hidden="true"
                />
                <span className="text-label-md text-on-surface">
                  Original Scanned Paper
                </span>
              </div>

              <div className="flex items-center gap-3">
                {/* Page Controls */}
                <div className="flex items-center gap-1 bg-surface-container-lowest border border-outline-variant rounded-lg px-1.5 py-0.5">
                  <button
                    type="button"
                    aria-label="Previous Page"
                    disabled={currentPage <= 1}
                    onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
                    className="p-1 text-on-surface-variant hover:text-primary disabled:opacity-40 focus:outline-none focus:ring-2 focus:ring-primary rounded"
                  >
                    <ChevronLeft className="w-4 h-4" aria-hidden="true" />
                  </button>
                  <span className="text-label-sm text-on-surface tabular-nums px-1.5">
                    Page {currentPage} of {totalPages}
                  </span>
                  <button
                    type="button"
                    aria-label="Next Page"
                    disabled={currentPage >= totalPages}
                    onClick={() =>
                      setCurrentPage((p) => Math.min(totalPages, p + 1))
                    }
                    className="p-1 text-on-surface-variant hover:text-primary disabled:opacity-40 focus:outline-none focus:ring-2 focus:ring-primary rounded"
                  >
                    <ChevronRight className="w-4 h-4" aria-hidden="true" />
                  </button>
                </div>

                {/* Zoom Controls */}
                <div className="flex items-center gap-1 bg-surface-container-lowest border border-outline-variant rounded-lg px-1.5 py-0.5">
                  <button
                    type="button"
                    aria-label="Zoom Out"
                    disabled={zoomLevel <= 70}
                    onClick={() => setZoomLevel((z) => Math.max(70, z - 10))}
                    className="p-1 text-on-surface-variant hover:text-primary disabled:opacity-40 focus:outline-none focus:ring-2 focus:ring-primary rounded"
                  >
                    <Minus className="w-4 h-4" aria-hidden="true" />
                  </button>
                  <span className="text-label-sm text-on-surface tabular-nums px-1">
                    {zoomLevel}%
                  </span>
                  <button
                    type="button"
                    aria-label="Zoom In"
                    disabled={zoomLevel >= 140}
                    onClick={() => setZoomLevel((z) => Math.min(140, z + 10))}
                    className="p-1 text-on-surface-variant hover:text-primary disabled:opacity-40 focus:outline-none focus:ring-2 focus:ring-primary rounded"
                  >
                    <Plus className="w-4 h-4" aria-hidden="true" />
                  </button>
                </div>
              </div>
            </div>

            {/* PDF Canvas Area */}
            <div className="flex-1 overflow-auto pane-scroll bg-surface-container p-4 sm:p-6 flex justify-center">
              {activePageContent && (
                <div
                  style={{ transform: `scale(${zoomLevel / 100})` }}
                  className="bg-surface-container-lowest border border-outline-variant w-full max-w-[600px] p-6 sm:p-8 text-on-surface transition-transform duration-150 origin-top self-start"
                >
                  <div className="space-y-5">
                    {activePageContent.universityHeader && (
                      <>
                        <div className="text-center border-b border-outline-variant pb-4 space-y-1">
                          <p className="text-label-sm text-on-surface-variant tracking-wider">
                            {activePageContent.universityHeader.university}
                          </p>
                          <p className="text-label-md text-on-surface tabular-nums">
                            Paper Code:{" "}
                            {activePageContent.universityHeader.paperCode}
                          </p>
                          <p className="text-headline-sm text-on-surface">
                            {activePageContent.universityHeader.subjectTitle}
                          </p>
                          <div className="flex justify-between items-center pt-2 text-body-sm text-on-surface-variant tabular-nums">
                            <span>
                              Time Allotted:{" "}
                              {activePageContent.universityHeader.timeAllotted}
                            </span>
                            <span>
                              Full Marks:{" "}
                              {activePageContent.universityHeader.fullMarks}
                            </span>
                          </div>
                        </div>
                        <p className="text-body-sm text-on-surface-variant italic">
                          {activePageContent.universityHeader.generalInstruction}
                        </p>
                      </>
                    )}

                    {activePageContent.headerNote && (
                      <div className="flex justify-between items-center border-b border-outline-variant pb-2 text-label-sm text-on-surface-variant tabular-nums">
                        <span>{activePageContent.headerNote}</span>
                        <span>Page {activePageContent.pageNumber}</span>
                      </div>
                    )}

                    {activePageContent.sections.map((section, sIdx) => (
                      <div key={sIdx} className="space-y-3 pt-1">
                        <div className="text-center text-label-lg text-on-surface border-b border-outline-variant pb-1">
                          {section.title}
                        </div>
                        {section.instruction && (
                          <p className="text-body-sm text-on-surface-variant">
                            {section.instruction}
                          </p>
                        )}
                        <div className="space-y-2.5 text-body-sm text-on-surface tabular-nums">
                          {section.items.map((item, iIdx) => (
                            <div
                              key={iIdx}
                              className="flex justify-between gap-4"
                            >
                              <span>
                                {item.numberLabel} {item.text}
                              </span>
                              {item.marks !== undefined && (
                                <span className="shrink-0 font-medium">
                                  [{item.marks}]
                                </span>
                              )}
                            </div>
                          ))}
                        </div>
                      </div>
                    ))}

                    {activePageContent.isEndOfPaper && (
                      <div className="pt-12 text-center text-label-sm text-on-surface-variant border-t border-outline-variant">
                        — END OF PAPER —
                      </div>
                    )}
                  </div>
                </div>
              )}
            </div>
          </section>

          {/* Right Pane (50% -> 6 cols): Searchable Extracted Questions Panel */}
          <section
            aria-label="Extracted Questions Panel"
            className="lg:col-span-6 bg-surface-container-lowest border border-outline-variant rounded-xl flex flex-col overflow-hidden lg:h-[calc(100vh-13.5rem)]"
          >
            {/* Search Header */}
            <div className="p-4 border-b border-outline-variant bg-surface-container-lowest space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-headline-sm text-on-surface">
                  Extracted Questions
                </h2>
                <span className="px-2.5 py-0.5 rounded-lg bg-secondary-container text-on-secondary-fixed-variant text-label-sm tabular-nums">
                  {filteredQuestions.length}{" "}
                  {filteredQuestions.length === 1 ? "Question" : "Questions"}
                </span>
              </div>

              <div className="relative">
                <Search
                  className="w-[18px] h-[18px] text-on-surface-variant absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none"
                  aria-hidden="true"
                />
                <input
                  id="question-search"
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search within this paper..."
                  aria-label="Search within this paper"
                  className="w-full pl-9 pr-4 py-2 bg-surface-container-lowest border border-outline-variant rounded-xl text-body-md text-on-surface placeholder:text-on-surface-variant focus:outline-none focus:border-primary focus:ring-1 focus:ring-primary transition-colors"
                />
              </div>
            </div>

            {/* Structured Questions List */}
            {filteredQuestions.length > 0 ? (
              <div className="flex-1 overflow-y-auto pane-scroll divide-y divide-outline-variant">
                {filteredQuestions.map((q) => {
                  const isSelected = selectedQuestionId === q.id;
                  return (
                    <article
                      key={q.id}
                      onClick={() => handleQuestionClick(q)}
                      className={
                        isSelected
                          ? "p-4 bg-surface-container-low/80 cursor-pointer transition-colors duration-150"
                          : "p-4 hover:bg-surface-container-low cursor-pointer transition-colors duration-150"
                      }
                    >
                      <div className="space-y-1.5">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-label-lg text-primary tabular-nums">
                            {q.questionNumber}
                          </span>
                          <span className="px-2 py-0.5 rounded bg-surface-container text-on-surface-variant text-label-sm tabular-nums">
                            {q.marks} {q.marks === 1 ? "Mark" : "Marks"}
                          </span>
                          <span className="px-2 py-0.5 rounded bg-primary-fixed text-on-primary-fixed-variant text-label-sm">
                            {q.moduleTitle}
                          </span>
                        </div>
                        <p className="text-body-md text-on-surface">{q.text}</p>
                      </div>
                    </article>
                  );
                })}
              </div>
            ) : (
              <div className="flex-1 flex flex-col items-center justify-center p-8 text-center">
                <SearchX
                  className="w-8 h-8 text-on-surface-variant mb-2"
                  aria-hidden="true"
                />
                <p className="text-label-lg text-on-surface">
                  No matching questions found
                </p>
                <p className="text-body-sm text-on-surface-variant mt-1">
                  Try searching for a different keyword, module, or question number.
                </p>
              </div>
            )}
          </section>
        </div>
      </main>
    </div>
  );
}
