"use client";

import { useEffect, useMemo, useState, useSyncExternalStore } from "react";
import Link from "next/link";
import {
  Download,
  ExternalLink,
  FileText,
  GraduationCap,
  Maximize2,
  Minimize2,
  Search,
  SearchX,
} from "lucide-react";
import { formatOrdinalSemester } from "@/lib/format";
import {
  ApiRequestError,
  apiFetch,
  getApiBaseUrl,
  type ApiExtractedQuestion,
  type ApiPaper,
} from "@/lib/api";
import { PdfCanvasViewer } from "@/components/PdfCanvasViewer";

function subscribeNoop() {
  return () => {};
}

function getShouldUseCanvasPdfSnapshot(): boolean {
  if (typeof navigator === "undefined") return false;
  const ua = navigator.userAgent || "";
  const isMobile = /Android|iPhone|iPad|iPod|Mobile/i.test(ua);
  const noNativePdf = navigator.pdfViewerEnabled === false;
  return isMobile || noNativePdf;
}

interface PaperViewerClientProps {
  paperId: string;
}

export function PaperViewerClient({ paperId }: PaperViewerClientProps) {
  const prefersCanvasPdfViewer = useSyncExternalStore(
    subscribeNoop,
    getShouldUseCanvasPdfSnapshot,
    () => false
  );
  const [loading, setLoading] = useState(true);
  const [apiError, setApiError] = useState<string | null>(null);
  const [notFoundError, setNotFoundError] = useState(false);

  const [paper, setPaper] = useState<ApiPaper | null>(null);
  const [questions, setQuestions] = useState<ApiExtractedQuestion[]>([]);
  const [draftPdfBlobUrl, setDraftPdfBlobUrl] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedQuestionId, setSelectedQuestionId] = useState<string | null>(
    null
  );
  const [expandedPane, setExpandedPane] = useState<"split" | "pdf" | "questions">(
    "split"
  );

  useEffect(() => {
    let active = true;
    let createdBlobUrl: string | null = null;

    async function fetchAdminDraftToken(): Promise<string | null> {
      try {
        const res = await fetch("/api/admin-session/me", {
          method: "GET",
          credentials: "same-origin",
          cache: "no-store",
        });
        if (!res.ok) return null;
        const data = (await res.json()) as { access_token?: string };
        return data.access_token || null;
      } catch {
        return null;
      }
    }

    async function loadPaper() {
      setLoading(true);
      setApiError(null);
      try {
        let adminToken: string | null = null;
        let apiPaper: ApiPaper;
        let apiQuestions: ApiExtractedQuestion[];

        try {
          [apiPaper, apiQuestions] = await Promise.all([
            apiFetch<ApiPaper>(`/api/papers/${encodeURIComponent(paperId)}`),
            apiFetch<ApiExtractedQuestion[]>(
              `/api/papers/${encodeURIComponent(paperId)}/questions`
            ),
          ]);
        } catch (firstErr) {
          if (!(firstErr instanceof ApiRequestError) || firstErr.status !== 404) {
            throw firstErr;
          }
          adminToken = await fetchAdminDraftToken();
          if (!adminToken) {
            throw firstErr;
          }
          [apiPaper, apiQuestions] = await Promise.all([
            apiFetch<ApiPaper>(`/api/papers/${encodeURIComponent(paperId)}`, {
              token: adminToken,
            }),
            apiFetch<ApiExtractedQuestion[]>(
              `/api/papers/${encodeURIComponent(paperId)}/questions`,
              { token: adminToken }
            ),
          ]);
        }

        if (!apiPaper.is_published) {
          if (!adminToken) {
            adminToken = await fetchAdminDraftToken();
          }
          if (adminToken) {
            const pdfRes = await fetch(
              `${getApiBaseUrl()}/api/papers/${encodeURIComponent(apiPaper.id)}/pdf`,
              {
                method: "GET",
                headers: { Authorization: `Bearer ${adminToken}` },
                credentials: "include",
                cache: "no-store",
              }
            );
            if (pdfRes.ok) {
              const rawBlob = await pdfRes.blob();
              createdBlobUrl = URL.createObjectURL(
                new Blob([rawBlob], { type: "application/pdf" })
              );
            }
          }
        }

        if (!active) {
          if (createdBlobUrl) URL.revokeObjectURL(createdBlobUrl);
          return;
        }
        setPaper(apiPaper);
        setQuestions(apiQuestions);
        setDraftPdfBlobUrl(createdBlobUrl);
        setNotFoundError(false);
      } catch (err) {
        if (createdBlobUrl) URL.revokeObjectURL(createdBlobUrl);
        if (!active) return;
        setDraftPdfBlobUrl(null);
        if (err instanceof ApiRequestError && err.status === 404) {
          setNotFoundError(true);
        } else {
          setApiError(
            err instanceof Error
              ? err.message
              : "Unable to load question paper."
          );
        }
      } finally {
        if (active) setLoading(false);
      }
    }
    void loadPaper();
    return () => {
      active = false;
      if (createdBlobUrl) URL.revokeObjectURL(createdBlobUrl);
    };
  }, [paperId]);

  const filteredQuestions = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    if (!query) return questions;
    return questions.filter(
      (q) =>
        q.question_number.toLowerCase().includes(query) ||
        q.review_status.toLowerCase().includes(query) ||
        q.question_text.toLowerCase().includes(query)
    );
  }, [questions, searchQuery]);

  if (loading && !paper) {
    return (
      <div className="flex-1 flex flex-col">
        <div className="bg-surface-container-lowest border-b border-outline-variant">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 py-4 space-y-2">
            <div className="h-7 w-64 bg-surface-container-low rounded-lg animate-pulse" />
            <div className="h-5 w-96 bg-surface-container-low rounded-lg animate-pulse" />
          </div>
        </div>
        <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 py-6">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            <div className="lg:col-span-6 h-[520px] bg-surface-container-lowest border border-outline-variant rounded-xl animate-pulse" />
            <div className="lg:col-span-6 h-[520px] bg-surface-container-lowest border border-outline-variant rounded-xl animate-pulse" />
          </div>
        </main>
      </div>
    );
  }

  if (apiError) {
    return (
      <main className="flex-1 w-full max-w-[1200px] mx-auto px-4 sm:px-6 py-16 flex items-center justify-center">
        <div className="bg-surface-container-lowest border border-outline-variant rounded-xl p-8 max-w-md w-full text-center space-y-3">
          <h1 className="text-headline-md text-on-surface">
            Unable to load paper
          </h1>
          <p className="text-body-md text-on-surface-variant">{apiError}</p>
          <Link
            href="/papers"
            className="inline-flex items-center justify-center px-4 py-2 rounded-xl bg-primary-container text-on-primary text-label-lg hover:bg-primary transition-colors"
          >
            Back to Question Papers
          </Link>
        </div>
      </main>
    );
  }

  if (notFoundError || !paper) {
    return (
      <main className="flex-1 w-full max-w-[1200px] mx-auto px-4 sm:px-6 py-16 flex items-center justify-center">
        <div className="bg-surface-container-lowest border border-outline-variant rounded-xl p-8 max-w-md w-full text-center space-y-3">
          <h1 className="text-headline-md text-on-surface">Paper not found</h1>
          <p className="text-body-md text-on-surface-variant">
            This question paper is unavailable or not yet published.
          </p>
          <Link
            href="/papers"
            className="inline-flex items-center justify-center px-4 py-2 rounded-xl bg-primary-container text-on-primary text-label-lg hover:bg-primary transition-colors"
          >
            Back to Question Papers
          </Link>
        </div>
      </main>
    );
  }

  const livePdfUrl = `${getApiBaseUrl()}/api/papers/${encodeURIComponent(paper.id)}/pdf`;
  const effectivePdfUrl = !paper.is_published && draftPdfBlobUrl ? draftPdfBlobUrl : livePdfUrl;
  const effectiveDownloadUrl =
    !paper.is_published && draftPdfBlobUrl ? draftPdfBlobUrl : `${livePdfUrl}?download=true`;

  return (
    <div className="flex-1 flex flex-col">
      {/* Metadata Bar */}
      <section className="bg-surface-container-lowest border-b border-outline-variant">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-4 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
          <div className="flex flex-col gap-2">
            <div className="flex flex-wrap items-center gap-2.5">
              <span className="px-2.5 py-1 rounded-lg bg-primary-fixed text-on-primary-fixed-variant text-label-sm tabular-nums">
                {paper.subject_code}
              </span>
              <h1 className="text-headline-md text-on-surface">
                {paper.subject_name}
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
                    {paper.branch_code}
                  </strong>
                </span>
              </span>
              <span aria-hidden="true" className="text-outline-variant">
                •
              </span>
              <span>
                Semester:{" "}
                <strong className="font-medium text-on-surface tabular-nums">
                  {formatOrdinalSemester(paper.semester_number)}
                </strong>
              </span>
              <span aria-hidden="true" className="text-outline-variant">
                •
              </span>
              <span>
                Exam Type:{" "}
                <strong className="font-medium text-on-surface">
                  {paper.exam_type}
                </strong>
              </span>
              <span aria-hidden="true" className="text-outline-variant">
                •
              </span>
              <span>
                Year/Session:{" "}
                <strong className="font-medium text-on-surface tabular-nums">
                  {paper.exam_year}
                </strong>
              </span>
            </div>
          </div>

          <div className="flex items-center shrink-0">
            <a
              href={effectiveDownloadUrl}
              download={paper.original_filename}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-primary-container text-on-primary text-label-lg hover:bg-primary transition-colors duration-150 focus:outline-none focus:ring-2 focus:ring-primary focus:ring-offset-2"
            >
              <Download className="w-[18px] h-[18px]" aria-hidden="true" />
              <span>Download Original PDF</span>
            </a>
          </div>
        </div>
      </section>

      {/* Split-Pane Workspace */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 py-6">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Left Pane: Original Uploaded PDF Viewer */}
          {expandedPane !== "questions" && (
            <section
              aria-label="Original Question Paper PDF Viewer"
              className={
                expandedPane === "pdf"
                  ? "lg:col-span-12 bg-surface-container-lowest border border-outline-variant rounded-xl flex flex-col overflow-hidden h-[640px] lg:h-[calc(100vh-13.5rem)]"
                  : "lg:col-span-6 bg-surface-container-lowest border border-outline-variant rounded-xl flex flex-col overflow-hidden h-[560px] lg:h-[calc(100vh-13.5rem)]"
              }
            >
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
                  <a
                    href={effectivePdfUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1.5 text-label-md text-primary hover:underline"
                  >
                    <span>Open in New Tab</span>
                    <ExternalLink className="w-3.5 h-3.5" aria-hidden="true" />
                  </a>
                  <button
                    type="button"
                    onClick={() =>
                      setExpandedPane((prev) => (prev === "pdf" ? "split" : "pdf"))
                    }
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-surface-container-lowest border border-outline-variant text-label-sm text-on-surface-variant hover:text-primary"
                  >
                    {expandedPane === "pdf" ? (
                      <>
                        <Minimize2 className="w-3.5 h-3.5" aria-hidden="true" />
                        <span>Minimize</span>
                      </>
                    ) : (
                      <>
                        <Maximize2 className="w-3.5 h-3.5" aria-hidden="true" />
                        <span>Maximize</span>
                      </>
                    )}
                  </button>
                </div>
              </div>

              {prefersCanvasPdfViewer ? (
                <PdfCanvasViewer
                  url={effectivePdfUrl}
                  title={paper.original_filename}
                />
              ) : (
                <iframe
                  src={effectivePdfUrl}
                  title={paper.original_filename}
                  className="flex-1 w-full bg-surface-container border-0"
                />
              )}
            </section>
          )}

          {/* Right Pane: Searchable Extracted Questions Panel */}
          {expandedPane !== "pdf" && (
            <section
              aria-label="Extracted Questions Panel"
              className={
                expandedPane === "questions"
                  ? "lg:col-span-12 bg-surface-container-lowest border border-outline-variant rounded-xl flex flex-col overflow-hidden lg:h-[calc(100vh-13.5rem)]"
                  : "lg:col-span-6 bg-surface-container-lowest border border-outline-variant rounded-xl flex flex-col overflow-hidden lg:h-[calc(100vh-13.5rem)]"
              }
            >
              <div className="p-4 border-b border-outline-variant bg-surface-container-lowest space-y-3">
                <div className="flex items-center justify-between gap-2">
                  <h2 className="text-headline-sm text-on-surface">
                    Extracted Questions
                  </h2>
                  <div className="flex items-center gap-2">
                    <span className="px-2.5 py-0.5 rounded-lg bg-secondary-container text-on-secondary-fixed-variant text-label-sm tabular-nums">
                      {filteredQuestions.length}{" "}
                      {filteredQuestions.length === 1 ? "Question" : "Questions"}
                    </span>
                    <button
                      type="button"
                      onClick={() =>
                        setExpandedPane((prev) =>
                          prev === "questions" ? "split" : "questions"
                        )
                      }
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-surface-container-low border border-outline-variant text-label-sm text-on-surface-variant hover:text-primary"
                    >
                      {expandedPane === "questions" ? (
                        <>
                          <Minimize2 className="w-3.5 h-3.5" aria-hidden="true" />
                          <span>Minimize</span>
                        </>
                      ) : (
                        <>
                          <Maximize2 className="w-3.5 h-3.5" aria-hidden="true" />
                          <span>Maximize</span>
                        </>
                      )}
                    </button>
                  </div>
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

            {filteredQuestions.length > 0 ? (
              <div className="flex-1 overflow-y-auto pane-scroll divide-y divide-outline-variant">
                {filteredQuestions.map((q) => {
                  const isSelected = selectedQuestionId === q.id;
                  return (
                    <article
                      key={q.id}
                      onClick={() => setSelectedQuestionId(q.id)}
                      className={
                        isSelected
                          ? "p-4 bg-surface-container-low/80 cursor-pointer transition-colors duration-150"
                          : "p-4 hover:bg-surface-container-low cursor-pointer transition-colors duration-150"
                      }
                    >
                      <div className="space-y-1.5">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-label-lg text-primary tabular-nums">
                            {q.question_number}
                          </span>
                          <span className="px-2 py-0.5 rounded bg-surface-container text-on-surface-variant text-label-sm tabular-nums">
                            {q.marks} {q.marks === 1 ? "Mark" : "Marks"}
                          </span>
                          <span className="px-2 py-0.5 rounded bg-primary-fixed text-on-primary-fixed-variant text-label-sm tabular-nums">
                            Page {q.page_number}
                          </span>
                        </div>
                        <p className="text-body-md text-on-surface">
                          {q.question_text}
                        </p>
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
                  {questions.length === 0
                    ? "No published questions extracted for this paper yet"
                    : "No matching questions found"}
                </p>
                <p className="text-body-sm text-on-surface-variant mt-1">
                  {questions.length === 0
                    ? "Extracted questions for this paper are not published yet. You can still view or download the original PDF."
                    : "Try searching for a different keyword or question number."}
                </p>
              </div>
            )}
          </section>
          )}
        </div>
      </main>
    </div>
  );
}
